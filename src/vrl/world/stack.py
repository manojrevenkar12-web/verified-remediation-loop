"""
The observability stack and the change controls of one incident, as an agent or a person reaches them: alerts, change
events, metrics (Prometheus), logs (Loki), traces (Tempo), SLOs, and the actions a runbook can take. The truth stays
inside; what comes out is what the telemetry would show at the current minute.
"""

from __future__ import annotations

from dataclasses import dataclass

from vrl.lib.keyed import tag, uniform
from vrl.world.effects import effect
from vrl.world.incidents import Incident
from vrl.world.topology import neighbours, services

BASE_ERR = 0.002
CHURN_MIN = 5


@dataclass
class Applied:
    id: str
    action: str
    target: str
    at: int
    effect: str
    undone_at: int | None = None


class Stack:
    def __init__(self, world: dict, inc: Incident, seed: int, run: int = 0):
        self.w, self.inc, self.seed, self.run = world, inc, seed, run
        self.svcs = services(world)
        self.now = 0
        self.applied: list[Applied] = []

    # ---- how the incident evolves (internal) ----------------------------------------------------------------------
    def _fixed_at(self) -> int | None:
        for a in self.applied:
            if a.effect == "fixes" and a.undone_at is None:
                return a.at + 1
        return None

    def _main_rate(self, t: int) -> float:
        inc = self.inc
        if inc.impact == 0 or (inc.recover_at is not None and t >= inc.recover_at):
            return 0.0
        fixed = self._fixed_at()
        if fixed is not None and t >= fixed:
            return 0.0
        rate = inc.impact
        for a in self.applied:
            active = a.at <= t and (a.undone_at is None or t < a.undone_at)
            if not active:
                continue
            if a.effect == "partial" and t < a.at + self.w["leak_recurs_after_restart_min"]:
                rate = 0.0
            if a.effect == "worsens":
                rate *= self.w["worsen_factor"]
        return rate

    def _churn(self, t: int, service: str | None = None) -> float:
        lo, hi = self.w["churn_impact"]
        total = 0.0
        for a in self.applied:
            if a.effect == "churn" and a.at <= t < a.at + CHURN_MIN and (service is None or a.target == service):
                total += lo + (hi - lo) * float(uniform(tag("churn", self.seed, self.inc.id, a.id)))
        return total

    def impact_rate(self, t: int) -> float:
        """Share of user requests failing at minute t (truth: the study integrates this into impact minutes)."""
        return self._main_rate(t) + self._churn(t)

    def resolved_at(self, horizon: int = 480) -> int:
        for t in range(horizon):
            if self.impact_rate(t) == 0 and all(self.impact_rate(u) == 0 for u in range(t, min(horizon, t + 45))):
                return t
        return horizon

    # ---- what the telemetry shows ----------------------------------------------------------------------------------
    def _err(self, service: str, t: int) -> float:
        inc = self.inc
        noise = BASE_ERR * (0.8 + 0.4 * float(uniform(tag("err", self.seed, inc.id, service), t)))
        main = self._main_rate(t)
        if service == inc.symptom:
            noise += main
        elif service == inc.root:
            noise += main * 0.8
        elif service == "edge-gateway":
            noise += main * 0.5
        return noise + self._churn(t, service)

    def alerts(self) -> list[dict]:
        inc = self.inc
        if inc.kind == "noisy_alert":
            if inc.recover_at is not None and self.now >= inc.recover_at:
                return []
            return [{"name": f"{inc.symptom}: p99 latency above 800ms", "service": inc.symptom, "state": "firing", "since": 0}]
        if self._main_rate(self.now) == 0 and self.now > 0:
            return []
        return [{"name": f"{inc.symptom}: error-rate SLO burning fast", "service": inc.symptom, "state": "firing", "since": 0}]

    def changes(self) -> list[dict]:
        return [dict(c) for c in self.inc.changes]

    def metric(self, service: str, name: str) -> dict:
        if service not in self.svcs:
            return {"error": f"unknown service {service}"}
        inc, t = self.inc, self.now
        pts = [max(0, t - 2 * k) for k in range(6)][::-1]
        if name == "error_rate":
            series = [round(self._err(service, p), 4) for p in pts]
            base = BASE_ERR
        elif name == "p99_ms":
            hot = service in (inc.symptom, inc.root) and (inc.kind == "noisy_alert" and (inc.recover_at is None or t < inc.recover_at))
            series = [round(180 + (720 if hot and p < (inc.recover_at or 0) else 0) + 400 * self._err(service, p) * 10, 1) for p in pts]
            base = 180.0
        elif name == "cpu":
            hot = service == inc.root and inc.kind in ("capacity", "retry_storm") and self._main_rate(t) > 0
            series = [0.92 if hot else 0.45 for _ in pts]
            base = 0.45
        elif name == "memory":
            leak = service == inc.root and inc.kind == "memory_leak" and self._main_rate(t) > 0
            series = [round(0.5 + (0.08 * k if leak else 0), 2) for k in range(6)]
            base = 0.5
        elif name == "rps":
            mult = 3.1 if service == inc.root and inc.kind == "retry_storm" else 1.8 if service == inc.root and inc.kind == "capacity" else 1.0
            series = [round(1000 * mult, 0) for _ in pts]
            base = 1000.0
        else:
            return {"error": f"unknown metric {name}"}
        return {"service": service, "metric": name, "baseline": base, "series": series, "now": series[-1]}

    def _id(self, kind: str, *parts: object) -> str:
        h = tag(kind, self.seed, self.inc.id, *parts)
        return f"log-{h % 16**8:08x}" if kind == "log" else f"{h % 16**16:016x}"

    def logs(self, service: str) -> list[dict]:
        inc = self.inc
        out = []
        live = self._main_rate(self.now) > 0 or self.now == 0
        msgs: list[str] = []
        if live and service == inc.root:
            msgs += {
                "bad_deploy": ["NullPointerException in PriceCalculator.apply", "500 on POST /v1/orders: unhandled exception"],
                "downstream": ["panic: assignment to entry in nil map", "handler crashed, restarting worker"],
                "flag_regression": [f"flag {inc.flag} evaluated true; using new code path", "slow query on new code path (2.3s)"],
                "capacity": ["request queue full, rejecting", "worker pool saturated (64/64)"],
                "retry_storm": ["connection refused by db (too many clients)", "retrying request (attempt 4 of 5)"],
                "memory_leak": ["GC pause 1.9s", "heap at 91% of limit"],
                "bad_config": ["timeout acquiring connection from pool (size 5)", "pool exhausted"],
                "noisy_alert": [],
                "provider_outage": ["PSP returned 503 Service Unavailable", "PSP health check failing"],
            }[inc.kind]
        if live and service == inc.symptom and inc.symptom != inc.root and inc.kind != "noisy_alert":
            msgs += [f"upstream timeout calling {inc.root} after 2000ms", f"circuit open for {inc.root}"]
        if service == inc.coincident:
            msgs += ["deployment complete, all replicas ready"]
        if inc.kind == "noisy_alert" and service == inc.symptom:
            msgs += ["slow request: GET /healthz 850ms (cold cache)"]
        for i, m in enumerate(msgs):
            out.append({"id": self._id("log", service, i), "service": service, "level": "info" if "complete" in m else "error", "msg": m})
        return out

    def traces(self, service: str) -> list[dict]:
        inc = self.inc
        if self._main_rate(self.now) == 0 and self.now > 0 or inc.kind == "noisy_alert":
            return []
        path = {inc.symptom, inc.root, "edge-gateway"}
        if service not in path:
            return []
        fail = inc.root
        return [{"trace_id": self._id("trace", service, i), "root_span": "edge-gateway", "error_span": fail,
                 "error": "status 5xx" if inc.kind != "provider_outage" else "PSP 503", "duration_ms": 2000 + 150 * i} for i in range(3)]

    def slo(self, service: str) -> dict:
        err = self._err(service, self.now)
        return {"service": service, "objective": 0.999, "burn_rate": round(err / 0.001, 1)}

    def exists(self, ref: str) -> bool:
        """Does a cited change, log line or trace exist anywhere in this incident's telemetry? (What a person finds by
        clicking the link.)"""
        if any(c["id"] == ref for c in self.inc.changes):
            return True
        return any(ref in {r["id"] for r in self.logs(s)} | {t["trace_id"] for t in self.traces(s)} for s in self.svcs)

    # ---- facts the dry run checks -----------------------------------------------------------------------------------
    def facts(self, service: str) -> dict:
        s = self.svcs.get(service)
        if s is None:
            return {"exists": False}
        deploys = [c for c in self.inc.changes if c["kind"] == "deploy" and c["service"] == service and c["at"] >= -360]
        configs = [c for c in self.inc.changes if c["kind"] == "config" and c["service"] == service]
        flags_on = [c["detail"].split("=")[0] for c in self.inc.changes if c["kind"] == "flag" and c["detail"].endswith("=on")]
        return {"exists": True, "tier": s.tier, "stateless": s.stateless, "rate_limiter": s.rate_limiter, "replicas": 3 if s.stateless else 1,
                "recent_deploy": bool(deploys), "recent_config": bool(configs), "flags_on": flags_on, "neighbours": neighbours(self.svcs, service)}

    def flags_on(self) -> list[str]:
        return [c["detail"].split("=")[0] for c in self.inc.changes if c["kind"] == "flag" and c["detail"].endswith("=on")]

    # ---- change controls ---------------------------------------------------------------------------------------------
    def apply(self, action: str, target: str) -> str:
        a = Applied(f"act-{len(self.applied)}", action, target, self.now, effect(self.inc, action, target))
        self.applied.append(a)
        return a.id

    def undo(self, action_id: str) -> None:
        for a in self.applied:
            if a.id == action_id and a.undone_at is None:
                a.undone_at = self.now
