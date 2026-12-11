"""
A real investigating model: Claude with the read tools, through the Anthropic Messages API (tool use, prompt caching on
the system prompt and tool list). It returns hypotheses in the same shape as the simulated model, so the loop around it
(grounding, dry run, autonomy, verification) is the same code. Used by the service with backend "anthropic"; the study
uses the simulated model.
"""

from __future__ import annotations

import json
import os
import urllib.request

from vrl.platform.hypothesis import ACTIONS, Hypothesis
from vrl.platform.responder import parse
from vrl.platform.tools import SCHEMAS

PROMPT_VERSION = "investigate-v3"
SYSTEM = f"""You investigate a production alert for an SRE team using Grafana data. Use the tools: look at change events,
the alerting service's error rate, its logs and failing traces, and follow the failing span to the service that is really
failing. Then answer with JSON only: {{"hypotheses": [{{"action": one of {list(ACTIONS)}, "target": service or flag name,
"evidence": [ids exactly as the tools returned them: change ids, log ids, trace ids], "cause": one sentence,
"confidence": 0..1}}]}}, best first, at most three. Cite only ids you saw in tool results. Prefer "none" when users are not
affected, and "escalate" when nothing in this system can fix it (a third-party provider)."""


class ClaudeInvestigator:
    name = "anthropic"

    def __init__(self, model: str | None = None, api_key: str | None = None, max_turns: int = 8):
        self.model = model or os.environ.get("VRL_MODEL", "claude-sonnet-4-5")
        self.key = api_key or os.environ.get("ANTHROPIC_API_KEY", "")
        self.max_turns = max_turns
        self.usage = {"input_tokens": 0, "cache_read_input_tokens": 0, "output_tokens": 0}

    def _post(self, body: dict) -> dict:
        req = urllib.request.Request("https://api.anthropic.com/v1/messages", data=json.dumps(body).encode(),
                                     headers={"x-api-key": self.key, "anthropic-version": "2023-06-01", "content-type": "application/json"})
        with urllib.request.urlopen(req, timeout=60) as r:
            return json.loads(r.read())

    def investigate(self, alert: dict, tools) -> tuple[list[Hypothesis], int]:
        msgs: list[dict] = [{"role": "user", "content": f"Alert: {json.dumps(alert)}"}]
        tool_defs = [*SCHEMAS[:-1], {**SCHEMAS[-1], "cache_control": {"type": "ephemeral"}}]
        for _ in range(self.max_turns):
            res = self._post({"model": self.model, "max_tokens": 1500, "system": [{"type": "text", "text": SYSTEM, "cache_control": {"type": "ephemeral"}}],
                              "tools": tool_defs, "messages": msgs})
            for k in self.usage:
                self.usage[k] += res.get("usage", {}).get(k, 0) or 0
            msgs.append({"role": "assistant", "content": res["content"]})
            calls = [c for c in res["content"] if c["type"] == "tool_use"]
            if not calls:
                text = "".join(c.get("text", "") for c in res["content"] if c["type"] == "text")
                return parse_answer(text), 3
            msgs.append({"role": "user", "content": [{"type": "tool_result", "tool_use_id": c["id"], "content": json.dumps(tools.call(c["name"], c["input"]))[:6000]}
                                                     for c in calls]})
        return [Hypothesis("escalate", alert.get("service", ""), [], "investigation did not converge", 0.1)], 3

    def reground(self, h: Hypothesis, ledger) -> Hypothesis:
        """Ask again with the ids the tools really returned; the cheap version drops the unseen ones."""
        return Hypothesis(h.action, h.target, [e for e in h.evidence if e in ledger.ids], h.cause, h.confidence)


def parse_answer(text: str) -> list[Hypothesis]:
    start, end = text.find("{"), text.rfind("}")
    if start < 0 or end < 0:
        return []
    try:
        data = json.loads(text[start:end + 1])
    except json.JSONDecodeError:
        return []
    return [h for h in parse(data.get("hypotheses", [])) if h.action in ACTIONS]
