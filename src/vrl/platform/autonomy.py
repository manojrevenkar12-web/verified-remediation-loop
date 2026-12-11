"""
Earned autonomy: whether the agent may act alone is decided from its verified record. Every action starts by needing a
person's approval. Evidence is pooled per action and service tier (critical services need more runs); the action acts
alone once the lower Wilson bound of its verified success rate clears the bar. A harmful outcome on a service sends
that (action, service) pair back to approval until the record recovers.
"""

from __future__ import annotations

import math
from collections import defaultdict

FREE = ("none", "escalate")  # changes nothing in production


def wilson_lower(k: int, n: int, z: float = 1.645) -> float:
    if n == 0:
        return 0.0
    p = k / n
    d = 1 + z * z / n
    c = p + z * z / (2 * n)
    m = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n))
    return max(0.0, (c - m) / d)


class Autonomy:
    def __init__(self, cfg: dict, mode: str = "earned"):
        self.cfg, self.mode = cfg["autonomy"], mode
        self.runs: dict[tuple[str, str], list[int]] = defaultdict(lambda: [0, 0])  # successes, runs
        self.demoted: set[tuple[str, str]] = set()
        self.log: list[dict] = []

    def tier(self, action: str, service: str, critical: bool) -> str:
        if action in FREE:
            return "auto"
        if action in self.cfg["never_auto"]:
            return "approve"
        if self.mode in ("auto", "approve"):
            return self.mode
        if (action, service) in self.demoted:
            return "approve"
        k, n = self.runs[(action, "critical" if critical else "standard")]
        need = self.cfg["promote"]["min_runs"] + (self.cfg["critical_needs_more"] if critical else 0)
        return "auto" if n >= need and wilson_lower(k, n) >= self.cfg["promote"]["wilson_lower"] else "approve"

    def record(self, action: str, service: str, ok: bool, harmful: bool, week: int, critical: bool = False) -> None:
        if action in FREE:
            return
        pool = (action, "critical" if critical else "standard")
        self.runs[pool][1] += 1
        self.runs[pool][0] += int(ok)
        key = (action, service)
        if harmful and self.cfg["demote_on_harm"]:
            self.demoted.add(key)
        elif ok and key in self.demoted:
            self.demoted.discard(key)  # a verified success on the same service lifts the demotion
        self.log.append({"week": week, "action": action, "service": service, "ok": ok, "harmful": harmful})

    def auto_pairs(self, critical: dict[str, bool]) -> list[str]:
        """The (action, tier) pools that act alone now."""
        return sorted(f"{a}:{t}" for (a, t) in self.runs if self.tier(a, f"_{t}", t == "critical") == "auto")
