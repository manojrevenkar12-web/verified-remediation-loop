"""
The read tools an investigating agent gets: the same questions a person asks Grafana (alerts, change events, PromQL,
LogQL, TraceQL, SLOs). Every id a tool returns goes into the ledger, so a claim can be checked against what the tools
really said.
"""

from __future__ import annotations

from dataclasses import dataclass, field

SCHEMAS = [
    {"name": "alerts", "description": "Firing alerts for this incident.", "input_schema": {"type": "object", "properties": {}}},
    {"name": "changes", "description": "Deploys, feature-flag flips and config pushes in the last six hours.", "input_schema": {"type": "object", "properties": {}}},
    {"name": "metric", "description": "Recent points of one metric for one service: error_rate, p99_ms, cpu, memory or rps.",
     "input_schema": {"type": "object", "properties": {"service": {"type": "string"}, "name": {"type": "string"}}, "required": ["service", "name"]}},
    {"name": "logs", "description": "Recent error and info log lines of one service, each with an id.",
     "input_schema": {"type": "object", "properties": {"service": {"type": "string"}}, "required": ["service"]}},
    {"name": "traces", "description": "Recent failing traces through one service, each with a trace_id and the span that failed.",
     "input_schema": {"type": "object", "properties": {"service": {"type": "string"}}, "required": ["service"]}},
    {"name": "slo", "description": "SLO objective and current burn rate of one service.",
     "input_schema": {"type": "object", "properties": {"service": {"type": "string"}}, "required": ["service"]}},
]


@dataclass
class Ledger:
    ids: dict[str, set[str]] = field(default_factory=dict)  # id -> services it is about
    calls: list[dict] = field(default_factory=list)


class Toolbox:
    def __init__(self, stack):
        self.s = stack
        self.ledger = Ledger()

    def _note(self, name: str, args: dict, out) -> None:
        self.ledger.calls.append({"tool": name, "args": args, "at": self.s.now})
        rows = out if isinstance(out, list) else [out]
        for r in rows:
            if not isinstance(r, dict):
                continue
            about = {v for k, v in r.items() if k in ("service", "error_span") and isinstance(v, str)} | ({args["service"]} if "service" in args else set())
            for k in ("id", "trace_id"):
                if k in r:
                    self.ledger.ids.setdefault(r[k], set()).update(about)

    def call(self, name: str, args: dict | None = None):
        args = args or {}
        fn = {"alerts": lambda: self.s.alerts(), "changes": lambda: self.s.changes(), "metric": lambda: self.s.metric(args["service"], args["name"]),
              "logs": lambda: self.s.logs(args["service"]), "traces": lambda: self.s.traces(args["service"]), "slo": lambda: self.s.slo(args["service"])}.get(name)
        if fn is None:
            return {"error": f"unknown tool {name}"}
        try:
            out = fn()
        except KeyError as e:
            return {"error": f"missing argument {e}"}
        self._note(name, args, out)
        return out
