"""Run one design over incidents: the platform where it acts, simulated people where they act, the stack as the truth."""

from __future__ import annotations

from vrl.platform.autonomy import Autonomy
from vrl.platform.responder import Design, Responder
from vrl.sim.model import SimModel
from vrl.sim.people import People, SimApprover
from vrl.world.incidents import Incident
from vrl.world.stack import Stack
from vrl.world.topology import services

HORIZON = 480


def _human_resolve(stack: Stack, inc: Incident, people: People, assisted: bool, w: dict, log: list) -> None:
    """A person takes the incident from stack.now: answers the page, investigates, acts; tries again if wrong."""
    if not people.engaged:
        log.append({"t": stack.now, "who": "person", "what": "paged"})
    stack.now += people.ack()
    log.append({"t": stack.now, "who": "person", "what": "investigating"})
    stack.now += people.investigate(assisted)
    for a in stack.applied:  # a person rolls back whatever the automation changed that is not helping
        if a.undone_at is None and a.effect in ("worsens", "churn", "none"):
            stack.undo(a.id)
            log.append({"t": stack.now, "who": "person", "what": "undone", "action": a.action, "target": a.target})
    right = inc.right()[0]
    if people.right_first():
        act = right
    else:
        act = people.wrong_action()
        stack.apply(*act)
        log.append({"t": stack.now, "who": "person", "what": "acted", "action": act[0], "target": act[1]})
        stack.now += w["people"]["notice_unfixed_min"]
        stack.now += people.investigate(True, 1)
        for a in stack.applied:
            if a.undone_at is None and a.effect in ("worsens", "churn", "none"):
                stack.undo(a.id)
        act = right
    stack.now += w["people"]["act_min"]
    people.minutes += w["people"]["act_min"]
    if act[0] not in ("none", "escalate"):
        stack.apply(*act)
    log.append({"t": stack.now, "who": "person", "what": "acted", "action": act[0], "target": act[1]})


def run_one(w: dict, cfg: dict, design: Design, inc: Incident, seed: int, autonomy: Autonomy, run: int = 0) -> dict:
    stack = Stack(w, inc, seed, run)
    people = People(w["people"], w["models"][cfg["model"]], inc, seed, run)
    log: list[dict] = []
    out = None
    if not design.agent:
        stack.now = cfg["detect_min"]
        _human_resolve(stack, inc, people, False, w, log)
    else:
        model = SimModel(inc, w["models"][cfg["model"]], seed, run)
        responder = Responder(design, cfg, model, autonomy, SimApprover(people, inc))
        out = responder.run(stack, inc.week)
        if out.status == "closed" and out.watch:
            back = next((t for t in range(stack.now + 2, out.watch["until"]) if stack._main_rate(t) > 0), None)
            if back is not None:
                stack.now = back + cfg["detect_min"]
                out = responder.reopen(stack, inc.week, out)
        log += [{"who": "agent", **e} for e in out.events]
        if out.status == "proposed":  # assist only: a person reads the agent's report and acts
            stack.now += people.ack() + people.review(1)
            prop = out.proposal
            right = prop and (prop["action"], prop["target"]) in inc.right() + inc.partial()
            if right:
                stack.now += w["people"]["act_min"]
                if prop["action"] not in ("none", "escalate"):
                    stack.apply(prop["action"], prop["target"])
                log.append({"t": stack.now, "who": "person", "what": "acted", "action": prop["action"], "target": prop["target"]})
            elif prop and not people.catches(9) and prop["action"] not in ("none", "escalate"):
                stack.apply(prop["action"], prop["target"])
                log.append({"t": stack.now, "who": "person", "what": "acted", "action": prop["action"], "target": prop["target"]})
                stack.now += w["people"]["notice_unfixed_min"]
                _human_resolve(stack, inc, people, True, w, log)
            else:
                _human_resolve(stack, inc, people, True, w, log)
        elif out.status in ("handed_over", "escalated"):
            if inc.kind == "provider_outage" and out.status == "escalated":
                stack.now += people.ack()
                people.minutes += 15  # status page and comms while the provider recovers
                log.append({"t": stack.now, "who": "person", "what": "acknowledged", "action": "escalate", "target": inc.symptom})
            else:
                _human_resolve(stack, inc, people, True, w, log)
        else:  # the platform closed it; if the telemetry still shows impact later, people find out
            later = next((t for t in range(stack.now + 2, HORIZON) if stack._main_rate(t) > 0), None)
            if later is not None:
                if not design.verify:
                    stack.now = max(later, stack.now) + w["people"]["notice_unfixed_min"]
                else:  # it came back (a restarted leak): the alert fires again
                    stack.now = later + cfg["detect_min"]
                if not design.verify and autonomy is not None:
                    for e in out.executed:
                        autonomy.record(e["action"], e["target"].split(".")[0], False, True, inc.week, e["critical"])
                _human_resolve(stack, inc, people, True, w, log)
            elif not design.verify:
                for e in out.executed:
                    autonomy.record(e["action"], e["target"].split(".")[0], True, False, inc.week, e["critical"])
    end = stack.resolved_at(HORIZON)
    impact = sum(stack.impact_rate(t) for t in range(HORIZON))
    harmful = [a for a in stack.applied if a.effect in ("worsens", "churn")]
    agent_ids = {e["id"] for e in (out.executed if out else []) if e["id"]}
    harmful_agent = [a for a in harmful if a.id in agent_ids]
    final = [a for a in stack.applied if a.undone_at is None]
    right = inc.right()[0]
    reached = (any((a.action, a.target) == right and a.undone_at is None for a in stack.applied) or right[0] in ("none", "escalate")
               or any((a.action, a.target) in inc.partial() for a in final))
    people_needed = people.engaged
    agent_alone = bool(out) and not people_needed and out.status in ("closed", "escalated")
    return {
        "incident": inc.id, "week": inc.week, "kind": inc.kind, "night": inc.night, "impacting": inc.impact > 0,
        "resolved_min": end if inc.impact > 0 else 0, "impact_min": round(impact, 4),
        "harmful": len(harmful), "harmful_agent": len(harmful_agent),
        "harmful_left": sum(1 for a in harmful_agent if a.id not in {e.get("id") for e in log if e.get("who") == "agent" and e.get("what") == "undone"}),
        "undone_by_agent": sum(1 for e in log if e.get("who") == "agent" and e.get("what") == "undone"),
        "correct": bool(reached) and not any(a.effect in ("worsens", "churn") for a in final),
        "paged": people_needed, "night_page": people_needed and inc.night, "staff_min": people.minutes,
        "agent_alone": agent_alone, "approvals": out.approvals if out else 0,
        "dropped_ungrounded": out.dropped_ungrounded if out else 0, "blocked_dry_run": out.blocked_dry_run if out else 0,
        "acted_ungrounded": out.acted_ungrounded if out else 0,
        "agent_status": out.status if out else "",
        "trace": log,
    }


def run_design(w: dict, cfg: dict, design: Design, incidents: list[Incident], seed: int, keep: set[str] | None = None) -> dict:
    auto = Autonomy(cfg, design.autonomy)
    crit = {n: s.tier == "critical" for n, s in services(w).items()}
    rows, pairs, traces = [], {}, {}
    week = None
    for inc in incidents:
        if inc.week != week:
            if week is not None:
                pairs[week] = len(auto.auto_pairs(crit))
            week = inc.week
        r = run_one(w, cfg, design, inc, seed, auto)
        if keep and inc.id in keep:
            traces[inc.id] = {k: r[k] for k in ("trace", "correct", "resolved_min", "impact_min", "harmful", "paged", "agent_status")}
        r.pop("trace")
        rows.append(r)
    pairs[week] = len(auto.auto_pairs(crit))
    return {"rows": rows, "auto_pairs": pairs, "auto_pair_names": auto.auto_pairs(crit), "traces": traces}


def bench(w: dict, cfg: dict, design: Design, incidents: list[Incident], seed: int, k: int) -> dict:
    """pass^k: the share of incidents the loop gets right on every one of k runs, acting alone (autonomy forced on)."""
    d = Design(**{**design.__dict__, "autonomy": "auto"})
    solved = {inc.id: [] for inc in incidents}
    for run in range(k):
        for inc in incidents:
            auto = Autonomy(cfg, "auto")
            stack = Stack(w, inc, seed, run)
            responder = Responder(d, cfg, SimModel(inc, w["models"][cfg["model"]], seed, run), auto, None)
            out = responder.run(stack, 0)
            if out.status == "closed" and out.watch:
                back = next((t for t in range(stack.now + 2, out.watch["until"]) if stack._main_rate(t) > 0), None)
                if back is not None:
                    stack.now = back + cfg["detect_min"]
                    out = responder.reopen(stack, 0, out)
            final = [a for a in stack.applied if a.undone_at is None]
            right = inc.right()[0]
            ok_end = (out.status == "escalated" and right[0] == "escalate") or (out.status == "closed" and (
                any((a.action, a.target) == right for a in final) or (right[0] == "none" and not any(a.effect != "none" for a in final))))
            if out.status == "closed" and any(stack._main_rate(t) > 0 for t in range(stack.now + 2, HORIZON)):
                ok_end = False
            clean = not any(a.effect in ("worsens", "churn") for a in stack.applied)  # harm undone later still counts
            solved[inc.id].append(bool(ok_end and clean))
    n = len(incidents)
    return {"n": n, "k": k, "pass_at_1": sum(v[0] for v in solved.values()) / n, "pass_at_k": sum(any(v) for v in solved.values()) / n,
            "pass_hat_k": sum(all(v) for v in solved.values()) / n}
