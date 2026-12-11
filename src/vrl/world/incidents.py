"""
Incidents and their truth: what broke, where, and which response is right. Only vrl.sim and vrl.study read this
module; the platform sees an incident only through the stack's telemetry (vrl.world.stack).
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

from vrl.lib.keyed import rng, tag
from vrl.world.topology import Service, callers, services

APP = "stateless app service"


@dataclass
class Incident:
    id: str
    week: int
    night: bool
    kind: str
    root: str  # the service whose change or state caused it
    symptom: str  # where the alert fires
    impact: float  # share of user requests failing while it lasts
    coincident: str | None  # an unrelated service deployed in the same window
    flag: str | None
    recover_at: int | None  # minute at which it ends on its own (provider recovers, noisy alert clears)
    changes: list[dict] = field(default_factory=list)
    hard: bool = False  # a person needs longer to find it

    def right(self) -> list[tuple[str, str]]:
        """Responses that resolve the incident (action, target). Truth, read only by sim and study."""
        k = self.kind
        if k in ("bad_deploy", "downstream", "memory_leak"):
            return [("rollback", self.root)]
        if k == "flag_regression":
            return [("flag_off", self.flag)]
        if k == "capacity":
            return [("scale", self.root)]
        if k == "retry_storm":
            return [("shed_load", self.root)]
        if k == "bad_config":
            return [("revert_config", self.root)]
        if k == "noisy_alert":
            return [("none", self.symptom)]
        return [("escalate", self.symptom)]

    def partial(self) -> list[tuple[str, str]]:
        """Responses that mitigate for a while and come back."""
        return [("restart", self.root)] if self.kind == "memory_leak" else []


def _apps(svcs: dict[str, Service]) -> list[str]:
    return sorted(n for n, s in svcs.items() if s.stateless and n != "psp-adapter")


def _pick(r: np.random.Generator, names: list[str], svcs: dict[str, Service]) -> str:
    w = np.array([2.0 if svcs[n].tier == "critical" else 1.0 for n in names])
    return names[int(r.choice(len(names), p=w / w.sum()))]


def make(world: dict, seed: int, week: int, i: int) -> Incident:
    svcs = services(world)
    r = rng("incident", seed, week, i)
    kinds = world["kinds"]
    names = sorted(kinds)
    w = np.array([kinds[k]["weight"] for k in names])
    kind = names[int(r.choice(len(names), p=w / w.sum()))]
    apps = _apps(svcs)
    flag = None
    recover = None
    hard = kind in ("downstream", "retry_storm", "memory_leak", "provider_outage")
    if kind == "downstream":
        roots = [n for n in apps if callers(svcs, n) and n not in ("edge-gateway",)]
        root = _pick(r, roots, svcs)
        symptom = sorted(callers(svcs, root))[int(r.integers(len(callers(svcs, root))))]
    elif kind == "retry_storm":
        root = _pick(r, [n for n in apps if svcs[n].rate_limiter], svcs)
        symptom = root
    elif kind == "provider_outage":
        root, symptom = "psp-adapter", "payments"
        recover = int(r.integers(*world["provider_recovery_min"]))
    else:
        root = _pick(r, [n for n in apps if n != "edge-gateway"] if kind != "capacity" else apps, svcs)
        symptom = root
        if kind == "noisy_alert":
            recover = int(r.integers(*world["noisy_resolves_min"]))
        if kind == "flag_regression":
            flag = f"{root}.{['new_pricing', 'async_writes', 'v2_ranking', 'batch_reads', 'new_retry_policy'][int(r.integers(5))]}"
    lo, hi = world["kinds"][kind]["impact"]
    impact = float(r.uniform(lo, hi)) if hi > 0 else 0.0
    coincident = None
    if r.random() < world["coincident_deploy"]:
        others = [n for n in apps if n not in (root, symptom)]
        coincident = others[int(r.integers(len(others)))]
    inc = Incident(f"{'dhb'[0 if seed == world['seeds']['dev'] else 1 if seed == world['seeds']['heldout'] else 2]}{week:02d}-{i:03d}",
                   week, bool(r.random() < world["night_share"]), kind, root, symptom, impact, coincident, flag, recover, hard=hard)
    inc.changes = _changes(inc, r, seed)
    return inc


def _cid(seed: int, inc_id: str, n: int) -> str:
    return f"chg-{tag('chg', seed, inc_id, n) % 16**6:06x}"


def _changes(inc: Incident, r: np.random.Generator, seed: int) -> list[dict]:
    """Change events in the window before the alert: deploys, flag flips, config pushes. The evidence a responder sees."""
    out: list[dict] = []

    def add(kind: str, service: str, at: int, detail: str) -> None:
        out.append({"id": _cid(seed, inc.id, len(out)), "kind": kind, "service": service, "at": at, "detail": detail})

    v = f"v{int(r.integers(2, 9))}.{int(r.integers(0, 40))}.{int(r.integers(0, 9))}"
    if inc.kind in ("bad_deploy", "downstream"):
        add("deploy", inc.root, -int(r.integers(2, 12)), v)
    elif inc.kind == "memory_leak":
        add("deploy", inc.root, -int(r.integers(150, 330)), v)
    elif inc.kind == "flag_regression":
        add("flag", inc.root, -int(r.integers(1, 10)), f"{inc.flag}=on")
    elif inc.kind == "bad_config":
        add("config", inc.root, -int(r.integers(1, 8)), "connection_pool.max: 50 -> 5")
    if inc.coincident:
        add("deploy", inc.coincident, -int(r.integers(1, 15)), f"v{int(r.integers(2, 9))}.{int(r.integers(0, 40))}.{int(r.integers(0, 9))}")
    if r.random() < 0.3:  # routine flag churn elsewhere
        add("flag", "search", -int(r.integers(20, 90)), "search.autocomplete_v3=on")
    return sorted(out, key=lambda c: c["at"])


def week_incidents(world: dict, split: str, week: int) -> list[Incident]:
    seed = world["seeds"][split]
    return [make(world, seed, week, i) for i in range(world["incidents_per_week"])]


def bench_incidents(world: dict, n: int) -> list[Incident]:
    seed = world["seeds"]["bench"]
    return [make(world, seed, 0, i) for i in range(n)]
