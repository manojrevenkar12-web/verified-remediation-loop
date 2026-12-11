"""The on-call people: how long they take to answer a page, investigate and review, and how often they are right."""

from __future__ import annotations

from vrl.lib.keyed import tag, uniform
from vrl.sim.model import trap
from vrl.world.incidents import Incident


class People:
    def __init__(self, cfg: dict, profile: dict, inc: Incident, seed: int, run: int = 0):
        self.c, self.p, self.inc, self.seed, self.run = cfg, profile, inc, seed, run
        self.engaged = False
        self.minutes = 0

    def _u(self, purpose: str, n: int = 0) -> float:
        return float(uniform(tag("people", self.seed, self.inc.id, self.run, purpose, n)))

    def _span(self, lo_hi, purpose: str, n: int = 0) -> int:
        lo, hi = lo_hi
        return int(lo + (hi - lo + 1) * self._u(purpose, n))

    def ack(self) -> int:
        if self.engaged:
            return 0
        self.engaged = True
        m = self._span(self.c["ack_min"]["night" if self.inc.night else "day"], "ack")
        self.minutes += 0  # waiting to be woken is not working time
        return m

    def investigate(self, assisted: bool, n: int = 0) -> int:
        if self.inc.kind == "noisy_alert":
            m = self._span([4, 10], "inv", n)
        else:
            m = self._span(self.c["investigate_min"]["hard" if self.inc.hard else "easy"], "inv", n)
        m = int(m * (0.5 if assisted else 1.0))
        self.minutes += m
        return m

    def right_first(self) -> bool:
        return self._u("right") < self.c["first_action_right"]

    def wrong_action(self) -> tuple[str, str]:
        t = trap(self.inc, {**self.p, "other_slip": 1.0}, 0.0)
        return (t[0], t[1]) if t else ("restart", self.inc.root)

    def review(self, n: int) -> int:
        m = self._span(self.c["review_min"]["night" if self.inc.night else "day"], "review", n)
        self.minutes += m
        return m

    def catches(self, n: int) -> bool:
        return self._u("catch", n) < self.c["catch_wrong_proposal"]


class SimApprover:
    """A person paged to approve an agent's proposed action. They know the system, not the answer, so they catch some
    wrong proposals and wave the rest through."""

    def __init__(self, people: People, inc: Incident):
        self.p, self.inc, self.n = people, inc, 0

    def review(self, h, stack, week: int) -> dict:
        self.n += 1
        m = self.p.ack() + self.p.review(self.n)
        missing = sum(1 for e in h.evidence if not stack.exists(e))
        m += 5 * missing  # the reviewer clicks a cited trace or log line that does not exist and goes looking for it
        self.p.minutes += 5 * missing
        right = (h.action, h.target) in self.inc.right() + self.inc.partial()
        approved = right or not self.p.catches(self.n)
        return {"approved": approved, "minutes": m}
