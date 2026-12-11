"""
A claim stands only on evidence the tools returned in this investigation: every cited id must be in the ledger, and
the evidence must touch the service the action changes. The same rule o11y-bench applies to trace ids in answers.
"""

from __future__ import annotations

from vrl.platform.hypothesis import Hypothesis


def check(h: Hypothesis, ledger) -> dict:
    unseen = [e for e in h.evidence if e not in ledger.ids]
    if h.action in ("none", "escalate"):
        return {"ok": not unseen, "unseen": unseen, "reason": "cites ids no tool returned" if unseen else ""}
    if not h.evidence:
        return {"ok": False, "unseen": [], "reason": "no evidence cited"}
    touched = set().union(*(ledger.ids.get(e, set()) for e in h.evidence))
    implicated = h.service() in touched
    ok = not unseen and implicated
    reason = "cites ids no tool returned" if unseen else "" if implicated else f"no cited evidence touches {h.service()}"
    return {"ok": ok, "unseen": unseen, "reason": reason}
