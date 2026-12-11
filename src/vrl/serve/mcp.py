"""
An MCP server (stdio, JSON-RPC 2.0) so another agent, such as Grafana Assistant through its MCP integrations or Claude
Code, can ask this loop for a checked remediation plan without being allowed to act:

  propose_remediation   investigate a demo incident and return the hypotheses that survive grounding and the dry run,
                        each with the autonomy tier it would need. Nothing is executed.
  autonomy_status       the verified record per action and service tier.

Run: python -m vrl.serve.mcp
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

import yaml

from vrl.platform import grounding
from vrl.platform.actions import dry_run
from vrl.platform.autonomy import Autonomy, wilson_lower
from vrl.platform.tools import Toolbox
from vrl.sim.model import SimModel
from vrl.world.incidents import make
from vrl.world.stack import Stack

ROOT = Path(__file__).resolve().parents[3]
CONF = Path(os.environ.get("VRL_CONFIG", ROOT / "configs"))
WORLD = yaml.safe_load((CONF / "world.yml").read_text())
CFG = yaml.safe_load((CONF / "platform.yml").read_text())
AUTONOMY = Autonomy(CFG, "earned")
PROTOCOL = "2025-06-18"

TOOLS = [
    {"name": "propose_remediation", "description": "Investigate an incident and return remediation hypotheses that cite only real evidence and pass the dry run. Executes nothing.",
     "inputSchema": {"type": "object", "properties": {"week": {"type": "integer", "minimum": 0, "maximum": 11}, "index": {"type": "integer", "minimum": 0, "maximum": 29}},
                     "required": ["week", "index"]}},
    {"name": "autonomy_status", "description": "Verified record per action and service tier, and whether each acts alone.", "inputSchema": {"type": "object", "properties": {}}},
]


def propose(week: int, index: int) -> dict:
    seed = WORLD["seeds"]["dev"]
    inc = make(WORLD, seed, week, index)
    stack = Stack(WORLD, inc, seed)
    stack.now = CFG["detect_min"]
    tools = Toolbox(stack)
    alert = (stack.alerts() or [{}])[0]
    hyps, _ = SimModel(inc, WORLD["models"][CFG["model"]], seed).investigate(alert, tools)
    out = []
    for h in hyps:
        g = grounding.check(h, tools.ledger)
        dr = dry_run(h, stack, CFG) if g["ok"] else {"ok": False, "reason": "not grounded"}
        crit = stack.facts(h.service()).get("tier") == "critical"
        out.append({**h.as_dict(), "grounded": g["ok"], "grounding_note": g["reason"], "dry_run": dr["ok"], "dry_run_note": dr["reason"],
                    "tier_needed": AUTONOMY.tier(h.action, h.service(), crit)})
    return {"alert": alert, "hypotheses": out, "tool_calls": len(tools.ledger.calls)}


def status() -> dict:
    return {"pools": [{"action": a, "tier": t, "runs": n, "verified": k, "wilson_lower": round(wilson_lower(k, n), 3)} for (a, t), (k, n) in sorted(AUTONOMY.runs.items())]}


def handle(msg: dict) -> dict | None:
    mid, method, params = msg.get("id"), msg.get("method", ""), msg.get("params") or {}
    if mid is None:  # a notification: no reply
        return None
    if method == "initialize":
        result = {"protocolVersion": PROTOCOL, "capabilities": {"tools": {}}, "serverInfo": {"name": "verified-remediation-loop", "version": "1.0.0"}}
    elif method == "tools/list":
        result = {"tools": TOOLS}
    elif method == "tools/call":
        name, args = params.get("name"), params.get("arguments") or {}
        try:
            data = propose(int(args["week"]), int(args["index"])) if name == "propose_remediation" else status() if name == "autonomy_status" else None
        except (KeyError, ValueError, TypeError) as e:
            return {"jsonrpc": "2.0", "id": mid, "result": {"content": [{"type": "text", "text": f"bad arguments: {e}"}], "isError": True}}
        if data is None:
            return {"jsonrpc": "2.0", "id": mid, "error": {"code": -32602, "message": f"unknown tool {name}"}}
        result = {"content": [{"type": "text", "text": json.dumps(data)}], "structuredContent": data, "isError": False}
    elif method == "ping":
        result = {}
    else:
        return {"jsonrpc": "2.0", "id": mid, "error": {"code": -32601, "message": f"method not found: {method}"}}
    return {"jsonrpc": "2.0", "id": mid, "result": result}


def main() -> None:
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            msg = json.loads(line)
        except json.JSONDecodeError:
            print(json.dumps({"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": "parse error"}}), flush=True)
            continue
        reply = handle(msg)
        if reply is not None:
            print(json.dumps(reply), flush=True)


if __name__ == "__main__":
    main()
