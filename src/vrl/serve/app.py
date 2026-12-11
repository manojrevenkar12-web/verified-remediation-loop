"""
The remediation service.

  POST /v1/incidents            run the loop on an incident: {"demo": {"split", "week", "index"}} replays one from the
                                study world; "backend": "anthropic" investigates with Claude (ANTHROPIC_API_KEY, VRL_MODEL)
  GET  /v1/incidents/{id}       timeline: investigation, grounding, dry run, actions, verification, undo, hand-over
  GET  /v1/approvals            changes waiting for a person, with the evidence they rest on
  POST /v1/approvals/{id}       {"approve": true|false, "actor": "..."}: a person's decision; the loop continues
  GET  /v1/autonomy             per action and service tier: verified runs, success, whether it acts alone
  GET  /healthz /readyz /metrics (Prometheus; scraped by the Grafana stack in deploy/)
"""

from __future__ import annotations

import os
import time
import uuid
from pathlib import Path
from typing import Literal

import yaml
from fastapi import FastAPI, HTTPException
from fastapi.responses import PlainTextResponse
from prometheus_client import CONTENT_TYPE_LATEST, Counter, Gauge, Histogram, generate_latest
from pydantic import BaseModel, Field

from vrl.platform.autonomy import Autonomy, wilson_lower
from vrl.platform.responder import Design, Responder
from vrl.sim.model import SimModel
from vrl.world.incidents import make
from vrl.world.stack import Stack

ROOT = Path(__file__).resolve().parents[3]
CONF = Path(os.environ.get("VRL_CONFIG", ROOT / "configs"))
WORLD = yaml.safe_load((CONF / "world.yml").read_text())
CFG = yaml.safe_load((CONF / "platform.yml").read_text())
DESIGN = Design(CFG["lead"], **CFG["designs"][CFG["lead"]])

INCIDENTS = Counter("vrl_incidents_total", "Incidents the loop finished", ["status"])
ACTIONS = Counter("vrl_actions_total", "Changes the loop made", ["action", "tier", "verified"])
UNDONE = Counter("vrl_undone_total", "Changes undone after verification failed")
DROPPED = Counter("vrl_hypotheses_dropped_total", "Hypotheses dropped before acting", ["stage"])
CLOSE = Histogram("vrl_time_to_close_minutes", "Minutes from alert to the loop closing or handing over", buckets=(2, 5, 10, 15, 20, 30, 45, 60, 90))
PENDING = Gauge("vrl_approvals_pending", "Changes waiting for a person")
AUTO_POOLS = Gauge("vrl_autonomy_auto_pools", "Action and tier pools that act alone")

app = FastAPI(title="verified-remediation-loop", version="1.0.0")
autonomy = Autonomy(CFG, DESIGN.autonomy)
incidents: dict[str, dict] = {}
approvals: dict[str, dict] = {}


class NeedsApproval(Exception):
    def __init__(self, h):
        self.h = h


class ServiceApprover:
    """A person decides through the API. With no decision yet the loop stops and the change waits in the queue."""

    def __init__(self, decision: bool | None):
        self.decision = decision

    def review(self, h, stack, week: int) -> dict:
        if self.decision is None:
            raise NeedsApproval(h)
        d, self.decision = self.decision, None  # one decision covers one change
        return {"approved": d, "minutes": 0}


class Demo(BaseModel):
    split: Literal["dev", "heldout"] = "dev"
    week: int = Field(6, ge=0, le=11)
    index: int = Field(0, ge=0, le=29)


class IncidentIn(BaseModel):
    demo: Demo = Field(default_factory=Demo)
    backend: Literal["simulated", "anthropic"] = "simulated"


class Decision(BaseModel):
    approve: bool
    actor: str = Field(..., min_length=1, max_length=80)


def _crit() -> dict[str, bool]:
    return {n: v[0] == "critical" for n, v in WORLD["services"].items()}


def _run(iid: str, decision: bool | None = None) -> dict:
    rec = incidents[iid]
    d = rec["demo"]
    inc = make(WORLD, WORLD["seeds"][d["split"]], d["week"], d["index"])
    stack = Stack(WORLD, inc, WORLD["seeds"][d["split"]])
    if rec["backend"] == "anthropic":
        from vrl.platform.llm import ClaudeInvestigator

        model = ClaudeInvestigator()
    else:
        model = SimModel(inc, WORLD["models"][CFG["model"]], WORLD["seeds"][d["split"]])
    t0 = time.perf_counter()
    try:
        out = Responder(DESIGN, CFG, model, autonomy, ServiceApprover(decision)).run(stack, d["week"])
    except NeedsApproval as e:
        aid = uuid.uuid4().hex[:10]
        approvals[aid] = {"id": aid, "incident": iid, "proposal": e.h.as_dict(), "evidence_checked": True, "decided": None}
        rec.update(status="awaiting_approval", approval=aid)
        PENDING.set(sum(1 for a in approvals.values() if a["decided"] is None))
        return rec
    for e in out.executed:
        ACTIONS.labels(e["action"], e["tier"], str(e["verified"]).lower()).inc()
    UNDONE.inc(sum(1 for e in out.events if e["what"] == "undone"))
    DROPPED.labels("grounding").inc(out.dropped_ungrounded)
    DROPPED.labels("dry_run").inc(out.blocked_dry_run)
    INCIDENTS.labels(out.status).inc()
    CLOSE.observe(stack.now)
    AUTO_POOLS.set(len(autonomy.auto_pairs(_crit())))
    rec.update(status=out.status, events=out.events, executed=out.executed, approvals=out.approvals, minutes=stack.now,
               seconds=round(time.perf_counter() - t0, 3), prompt=getattr(model, "name", "sim"))
    return rec


@app.get("/healthz")
def healthz():
    return {"ok": True}


@app.get("/readyz")
def readyz():
    return {"ok": True, "design": DESIGN.name, "autonomy": DESIGN.autonomy}


@app.post("/v1/incidents", status_code=201)
def create(body: IncidentIn):
    if body.backend == "anthropic" and not os.environ.get("ANTHROPIC_API_KEY"):
        raise HTTPException(422, "set ANTHROPIC_API_KEY to investigate with Claude")
    iid = uuid.uuid4().hex[:12]
    incidents[iid] = {"id": iid, "demo": body.demo.model_dump(), "backend": body.backend, "status": "running"}
    return _run(iid)


@app.get("/v1/incidents/{iid}")
def get_incident(iid: str):
    if iid not in incidents:
        raise HTTPException(404, "no such incident")
    return incidents[iid]


@app.get("/v1/approvals")
def pending():
    return [a for a in approvals.values() if a["decided"] is None]


@app.post("/v1/approvals/{aid}")
def decide(aid: str, d: Decision):
    a = approvals.get(aid)
    if a is None:
        raise HTTPException(404, "no such approval")
    if a["decided"] is not None:
        raise HTTPException(409, "already decided")
    a["decided"] = {"approve": d.approve, "actor": d.actor}
    PENDING.set(sum(1 for x in approvals.values() if x["decided"] is None))
    return _run(a["incident"], d.approve)


@app.get("/v1/autonomy")
def autonomy_status():
    rows = []
    for (action, tier), (k, n) in sorted(autonomy.runs.items()):
        rows.append({"action": action, "tier": tier, "runs": n, "verified": k, "wilson_lower": round(wilson_lower(k, n), 3),
                     "acts_alone": autonomy.tier(action, f"_{tier}", tier == "critical") == "auto"})
    return {"pools": rows, "demoted": sorted(f"{a}:{s}" for a, s in autonomy.demoted)}


@app.get("/metrics")
def metrics():
    return PlainTextResponse(generate_latest(), media_type=CONTENT_TYPE_LATEST)
