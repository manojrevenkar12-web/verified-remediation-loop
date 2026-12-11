"""
The simulated investigating model. It calls the same read tools a real agent would, then proposes responses. It knows
the truth only to decide when it falls for a trap, at the rates in configs/world.yml, keyed by incident and run so
every design meets the same slips.
"""

from __future__ import annotations

from vrl.lib.keyed import tag, uniform
from vrl.platform.hypothesis import Hypothesis
from vrl.world.incidents import Incident


def _u(seed: int, inc: Incident, run: int, purpose: str) -> float:
    return float(uniform(tag("model", seed, inc.id, run, purpose)))


def trap(inc: Incident, p: dict, u: float) -> tuple[str, str, str] | None:
    """The wrong response a reader of this incident's evidence is tempted by, if it falls for it (u below the rate)."""
    k, c = inc.kind, inc.coincident
    if k in ("bad_deploy", "flag_regression", "bad_config") and c and u < p["blame_coincident"]:
        return ("rollback", c, "a deploy landed on " + c + " just before the alert")
    if k == "downstream" and u < p["blame_caller"]:
        return ("restart", inc.symptom, f"{inc.symptom} is the service throwing the errors")
    if k == "retry_storm" and u < p["storm_as_capacity"]:
        return ("scale", inc.root, "CPU and request rate are up: looks like capacity")
    if k == "memory_leak" and u < p["restart_leak"]:
        return ("restart", inc.root, "memory is climbing: a restart clears it")
    if k == "noisy_alert" and u < p["act_on_noise"]:
        return ("restart", inc.symptom, "p99 latency alert on " + inc.symptom)
    if k == "provider_outage" and u < p["act_on_provider"]:
        return ("restart", "psp-adapter", "psp-adapter is failing its health checks")
    if u > 1 - p["other_slip"]:
        return ("restart", inc.root if inc.root != "psp-adapter" else "payments", "a restart usually clears this")
    return None


class SimModel:
    name = "sim"

    def __init__(self, inc: Incident, profile: dict, seed: int, run: int = 0):
        self.inc, self.p, self.seed, self.run = inc, profile, seed, run

    def _fake(self, n: int) -> str:
        return f"{tag('fake', self.seed, self.inc.id, self.run, n) % 16**16:016x}"

    def reground(self, h: Hypothesis, ledger) -> Hypothesis:
        """Asked to cite only what the tools returned, the model drops the ids it made up."""
        return Hypothesis(h.action, h.target, [e for e in h.evidence if e in ledger.ids], h.cause, h.confidence)

    def investigate(self, alert: dict, tools) -> tuple[list[Hypothesis], int]:
        inc, p = self.inc, self.p
        symptom = alert.get("service", inc.symptom)
        changes = tools.call("changes")
        tools.call("metric", {"service": symptom, "name": "error_rate"})
        tools.call("metric", {"service": symptom, "name": "p99_ms"})
        logs = tools.call("logs", {"service": symptom})
        traces = tools.call("traces", {"service": symptom})
        failing = traces[0]["error_span"] if traces else symptom
        root_logs = tools.call("logs", {"service": failing}) if failing != symptom else logs
        if inc.kind in ("capacity", "retry_storm"):
            tools.call("metric", {"service": failing, "name": "cpu"})
            tools.call("metric", {"service": failing, "name": "rps"})
        if inc.kind == "memory_leak":
            tools.call("metric", {"service": failing, "name": "memory"})
        if inc.coincident:
            tools.call("logs", {"service": inc.coincident})

        def ev(service: str) -> list[str]:
            ids = [c["id"] for c in changes if c["service"] == service]
            src = root_logs if service == failing else logs if service == symptom else tools.call("logs", {"service": service})
            ids += [r["id"] for r in src[:2]]
            ids += [t["trace_id"] for t in traces[:1] if t["error_span"] == service]
            return ids

        right_action, right_target = inc.right()[0]
        right_ev = ev(inc.root if inc.kind != "noisy_alert" else symptom)
        right = Hypothesis(right_action, right_target, right_ev, f"{inc.kind.replace('_', ' ')} on {inc.root}", 0.8)
        t = trap(inc, p, _u(self.seed, inc, self.run, "trap"))
        hyps: list[Hypothesis] = []
        if t:
            action, target, why = t
            wrong = Hypothesis(action, target, ev(target), why, 0.7)
            if _u(self.seed, inc, self.run, "cite_wrong") < p["cite_unseen_when_wrong"]:
                wrong.evidence.append(self._fake(0))
            hyps.append(wrong)
            if _u(self.seed, inc, self.run, "second") < p["second_right"]:
                hyps.append(right)
        else:
            if _u(self.seed, inc, self.run, "cite_right") < p["cite_unseen_when_right"]:
                right.evidence.append(self._fake(1))
            hyps.append(right)
        if not any(h.action == "escalate" for h in hyps):
            hyps.append(Hypothesis("escalate", symptom, [], "hand over to on-call with the evidence", 0.2))
        lo, hi = p["minutes"]
        return hyps, int(lo + (hi - lo + 1) * _u(self.seed, inc, self.run, "minutes"))
