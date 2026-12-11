"""What an investigation hands to the decision layer: a proposed response and the evidence it rests on."""

from __future__ import annotations

from dataclasses import dataclass, field

ACTIONS = ("rollback", "restart", "scale", "flag_off", "revert_config", "shed_load", "silence", "escalate", "none")


@dataclass
class Hypothesis:
    action: str
    target: str  # a service, or a flag name for flag_off
    evidence: list[str] = field(default_factory=list)  # ids of change events, log lines and traces
    cause: str = ""
    confidence: float = 0.5

    def service(self) -> str:
        return self.target.split(".")[0] if self.action == "flag_off" else self.target

    def as_dict(self) -> dict:
        return {"action": self.action, "target": self.target, "evidence": list(self.evidence), "cause": self.cause, "confidence": self.confidence}
