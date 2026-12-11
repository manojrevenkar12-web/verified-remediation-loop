"""The dry run: what must be true before an action may touch production. It checks the action can run safely; it
cannot tell whether the action will help. That is what verification is for."""

from __future__ import annotations

from vrl.platform.hypothesis import Hypothesis


def dry_run(h: Hypothesis, stack, cfg: dict) -> dict:
    spec = cfg["actions"].get(h.action)
    if spec is None:
        return {"ok": False, "reason": f"unknown action {h.action}"}
    need = spec["needs"]
    if need == "none":
        return {"ok": True, "reason": ""}
    if need == "alert_firing":
        return {"ok": bool(stack.alerts()), "reason": "" if stack.alerts() else "no alert firing"}
    if need == "flag_on":
        on = stack.flags_on()
        return {"ok": h.target in on, "reason": "" if h.target in on else f"flag {h.target} is not on"}
    f = stack.facts(h.target)
    if not f["exists"]:
        return {"ok": False, "reason": f"unknown service {h.target}"}
    checks = {
        "recent_deploy": (f["recent_deploy"], "no deploy in the last 6 h to roll back"),
        "replicas_2": (f["replicas"] >= 2, "a single replica cannot restart without downtime"),
        "stateless": (f["stateless"], "a stateful service cannot be scaled by adding replicas"),
        "recent_config": (f["recent_config"], "no config push to revert"),
        "rate_limiter": (f["rate_limiter"], "no rate limiter to shed load with"),
    }
    ok, why = checks[need]
    if not ok:
        return {"ok": False, "reason": why}
    return sick(h, stack, cfg)


SIGNAL = {"rollback": ("error_rate",), "revert_config": ("error_rate",), "restart": ("error_rate", "memory"), "scale": ("cpu",), "shed_load": ("cpu", "error_rate")}


def sick(h: Hypothesis, stack, cfg: dict) -> dict:
    """The telemetry precondition: a change may only touch a service whose own telemetry shows what the action treats.
    Rolling back a healthy service because it happened to deploy at the same time is the classic mistake this stops."""
    for name in SIGNAL.get(h.action, ()):
        m = stack.metric(h.target, name)
        if "error" in m:
            return {"ok": False, "reason": m["error"]}
        if m["now"] >= cfg["sick_factor"] * m["baseline"] or (name in ("cpu", "memory") and m["now"] >= 1.5 * m["baseline"]):
            return {"ok": True, "reason": ""}
    return {"ok": False, "reason": f"{h.target} looks healthy: its {' and '.join(SIGNAL.get(h.action, ()))} show nothing for {h.action} to fix"}
