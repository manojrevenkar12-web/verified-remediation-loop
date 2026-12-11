"""What an action really does to an incident. Truth: read by the stack to move the telemetry, never by the platform."""

from __future__ import annotations

from vrl.world.incidents import Incident

CHANGES = ("rollback", "restart", "scale", "revert_config", "shed_load")


def effect(inc: Incident, action: str, target: str) -> str:
    """fixes | partial | worsens | churn | none | escalate."""
    if (action, target) in inc.right():
        return "fixes" if action not in ("escalate",) else "escalate"
    if (action, target) in inc.partial():
        return "partial"
    if action == "escalate":
        return "escalate"
    if inc.kind == "retry_storm" and action == "scale" and target == inc.root:
        return "worsens"  # more replicas, more connections to a database that is already drowning in retries
    if action in CHANGES and target not in (inc.root, inc.symptom):
        return "churn"  # changing a healthy service: a rollout blip and nothing else
    if action in CHANGES and inc.kind in ("noisy_alert", "provider_outage"):
        return "churn"
    return "none"
