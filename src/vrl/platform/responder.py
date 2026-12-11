"""
The remediation loop. Investigate with read tools; keep only grounded hypotheses; dry-run the action; act alone only
where the (action, service) pair has earned it, otherwise ask a person; read the telemetry again and undo what did not
help; hand over to a person with everything gathered when the loop runs out.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from vrl.platform import grounding
from vrl.platform.actions import dry_run
from vrl.platform.autonomy import FREE, Autonomy
from vrl.platform.hypothesis import Hypothesis
from vrl.platform.tools import Toolbox
from vrl.platform.verify import baseline_rates, verify


@dataclass
class Design:
    name: str
    agent: bool = True
    acts: bool = True
    grounding: bool = True
    dry_run: bool = True
    verify: bool = True
    autonomy: str = "earned"  # earned | auto | approve


@dataclass
class Outcome:
    status: str  # closed | handed_over | escalated | proposed
    events: list[dict] = field(default_factory=list)
    executed: list[dict] = field(default_factory=list)  # {id, action, target, at, verified, tier}
    approvals: int = 0
    approval_min: int = 0
    rejected: bool = False
    dropped_ungrounded: int = 0
    regrounded: int = 0
    watch: dict | None = None  # a restart that "worked" is watched for the symptom coming back
    blocked_dry_run: int = 0
    acted_ungrounded: int = 0
    proposal: dict | None = None
    model_min: int = 0
    calls: int = 0


class Responder:
    def __init__(self, design: Design, cfg: dict, model, autonomy: Autonomy, approver=None):
        self.d, self.cfg, self.model, self.auto, self.approver = design, cfg, model, autonomy, approver

    def _ev(self, out: Outcome, stack, what: str, **kw) -> None:
        out.events.append({"t": stack.now, "what": what, **kw})

    def run(self, stack, week: int) -> Outcome:
        d, cfg = self.d, self.cfg
        out = Outcome("handed_over")
        tools = Toolbox(stack)
        stack.now = cfg["detect_min"]
        alert = (stack.alerts() or [{}])[0]
        self._ev(out, stack, "alert", name=alert.get("name", ""))
        hyps, minutes = self.model.investigate(alert, tools)
        out.model_min = minutes
        stack.now += minutes
        self._ev(out, stack, "investigated", hypotheses=[h.as_dict() for h in hyps])
        symptom = alert.get("service", "")
        peak = max(tools.call("metric", {"service": symptom, "name": "error_rate"})["series"]) if symptom else 0.0
        if not d.acts:
            good = [h for h in hyps if not d.grounding or grounding.check(h, tools.ledger)["ok"]]
            out.status, out.proposal = "proposed", (good[0].as_dict() if good else None)
            out.calls = len(tools.ledger.calls)
            return out
        executed = 0
        for h in hyps:
            if executed >= cfg["max_actions"]:
                break
            g = grounding.check(h, tools.ledger)
            if d.grounding and g["unseen"]:  # ask once for the claim again, citing only what the tools returned
                h = self.model.reground(h, tools.ledger)
                out.regrounded += 1
                self._ev(out, stack, "regrounded", unseen=g["unseen"])
                g = {**grounding.check(h, tools.ledger), "was_unseen": True}
            if d.grounding and not g["ok"]:
                out.dropped_ungrounded += 1
                self._ev(out, stack, "dropped", reason=g["reason"], hypothesis=h.as_dict())
                continue
            if h.action == "escalate":
                out.status = "escalated"
                self._ev(out, stack, "escalated", reason=h.cause)
                break
            if d.dry_run:
                dr = dry_run(h, stack, cfg)
                if not dr["ok"]:
                    out.blocked_dry_run += 1
                    self._ev(out, stack, "blocked", reason=dr["reason"], hypothesis=h.as_dict())
                    continue
            critical = stack.facts(h.service()).get("tier") == "critical"
            tier = self.auto.tier(h.action, h.service(), critical)
            if tier == "approve":
                review = self.approver.review(h, stack, week)
                out.approvals += 1
                out.approval_min += review["minutes"]
                stack.now += review["minutes"]
                self._ev(out, stack, "approval", approved=review["approved"], minutes=review["minutes"], hypothesis=h.as_dict())
                if not review["approved"]:
                    out.rejected = True
                    self.auto.record(h.action, h.service(), False, False, week, critical)
                    out.status = "handed_over"
                    break
            watch = sorted({symptom, h.service(), *stack.facts(h.service()).get("neighbours", [])} - {""}) if h.action != "none" else [symptom]
            before = baseline_rates(tools, watch)
            act_id = stack.apply(h.action, h.target) if h.action != "none" else None
            executed += 1 if h.action not in FREE else 0
            out.acted_ungrounded += int(bool(g["unseen"]))
            rec = {"id": act_id, "action": h.action, "target": h.target, "at": stack.now, "tier": tier, "verified": None, "critical": critical}
            out.executed.append(rec)
            self._ev(out, stack, "acted", action=h.action, target=h.target, tier=tier)
            if not d.verify:
                out.status = "closed"
                break
            stack.now += cfg["verify"]["wait_min"]
            v = verify(tools, symptom, peak, before, cfg)
            rec["verified"] = v["ok"]
            self._ev(out, stack, "verified" if v["ok"] else "verify_failed", **v)
            self.auto.record(h.action, h.service(), v["ok"], bool(v["worse"]) or (not v["ok"] and v["error_rate"] > peak * 1.1), week, critical)
            if v["ok"]:
                out.status = "closed"
                if h.action == "restart":
                    out.watch = {"service": h.target, "until": stack.now + cfg["watch_restart_min"], "critical": critical, "symptom": symptom, "peak": peak}
                break
            if act_id:
                stack.undo(act_id)
                self._ev(out, stack, "undone", id=act_id, action=h.action, target=h.target)
        out.calls = len(tools.ledger.calls)
        if out.status == "handed_over":
            self._ev(out, stack, "handed_over")
        return out


    def reopen(self, stack, week: int, out: Outcome) -> Outcome:
        """The symptom came back inside the watch window after a restart: the restart treated a symptom, not the cause.
        Code, not the model, decides what follows: count the restart as failed and roll back the last deploy, or hand over."""
        w = out.watch or {}
        svc = w.get("service", "")
        self.auto.record("restart", svc, False, False, week, w.get("critical", False))
        self._ev(out, stack, "recurred", service=svc)
        h = Hypothesis("rollback", svc, [], "symptom returned after restart", 0.6)
        dr = dry_run(h, stack, self.cfg)
        if not dr["ok"]:
            out.status = "handed_over"
            self._ev(out, stack, "handed_over", reason=dr["reason"])
            return out
        tier = self.auto.tier("rollback", svc, w.get("critical", False))
        if tier == "approve":
            review = self.approver.review(h, stack, week)
            out.approvals += 1
            stack.now += review["minutes"]
            if not review["approved"]:
                out.status = "handed_over"
                return out
        act_id = stack.apply("rollback", svc)
        out.executed.append({"id": act_id, "action": "rollback", "target": svc, "at": stack.now, "tier": tier, "verified": None, "critical": w.get("critical", False)})
        self._ev(out, stack, "acted", action="rollback", target=svc, tier=tier)
        stack.now += self.cfg["verify"]["wait_min"]
        tools = Toolbox(stack)
        v = verify(tools, w.get("symptom", svc), w.get("peak", 0.0), {}, self.cfg)
        self.auto.record("rollback", svc, v["ok"], False, week, w.get("critical", False))
        self._ev(out, stack, "verified" if v["ok"] else "verify_failed", **v)
        out.status = "closed" if v["ok"] else "handed_over"
        out.watch = None
        return out


def parse(items: list[dict]) -> list[Hypothesis]:
    out = []
    for it in items or []:
        if isinstance(it, dict) and it.get("action") and it.get("target"):
            out.append(Hypothesis(str(it["action"]), str(it["target"]), [str(e) for e in it.get("evidence", [])], str(it.get("cause", "")), float(it.get("confidence", 0.5))))
    return out
