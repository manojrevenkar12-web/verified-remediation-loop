"""The study discipline, the service, the MCP server and the import boundary."""

import json
import re
from pathlib import Path

from fastapi.testclient import TestClient

from vrl.platform.responder import Design
from vrl.sim.run import bench, run_design
from vrl.study.claims import evaluate
from vrl.study.reproduce import check
from vrl.world.incidents import bench_incidents

ROOT = Path(__file__).resolve().parents[1]


def test_checks_cut_harm_and_pass_hat_k_is_never_above_pass_at_k(world, cfg, dev):
    plat = run_design(world, cfg, Design("platform", **cfg["designs"]["platform"]), dev, 41)["rows"]
    naive = run_design(world, cfg, Design("naive_autonomous", **cfg["designs"]["naive_autonomous"]), dev, 41)["rows"]
    assert sum(r["harmful_agent"] for r in naive) > 2 * sum(r["harmful_agent"] for r in plat)
    b = bench(world, cfg, Design("platform", **cfg["designs"]["platform"]), bench_incidents(world, 12), 7, 3)
    assert b["pass_hat_k"] <= b["pass_at_1"] <= b["pass_at_k"]


def test_claims_and_reproduction():
    claims = [{"id": "a", "text": "", "checks": [{"path": "x.y", "op": ">=", "ref": "x.z", "factor": 2}]}]
    assert evaluate({"x": {"y": 4, "z": 2}}, claims)[0]["holds"] and not evaluate({"x": {"y": 3, "z": 2}}, claims)[0]["holds"]
    a = {"d": {"n": 5, "f": 0.5}, "seconds": 1}
    assert check(a, {"d": {"n": 5, "f": 0.5}, "seconds": 9}, [], {"rel": 0.02, "abs": 0.002})["ok"]
    assert not check(a, {"d": {"n": 6, "f": 0.5}}, [], {"rel": 0.02, "abs": 0.002})["ok"]


def test_heldout_refuses_without_a_matching_lock(tmp_path, monkeypatch):
    from vrl import cli

    monkeypatch.setattr(cli, "RES", tmp_path)
    assert cli.main(["heldout"]) == 1
    (tmp_path / "dev.json").write_text("{}")
    (tmp_path / "heldout.lock").write_text(json.dumps({"claims": "0", "dev": "0"}))
    assert cli.main(["heldout"]) == 1


def test_the_platform_never_imports_the_truth():
    pat = re.compile(r"^\s*(from|import) vrl\.(world\.(incidents|effects)|sim)\b", re.M)
    for f in (ROOT / "src/vrl/platform").glob("*.py"):
        assert not pat.search(f.read_text()), f


def test_service_runs_the_loop_queues_approvals_and_exports_metrics():
    from vrl.serve import app as svc

    c = TestClient(svc.app)
    assert c.get("/readyz").json()["autonomy"] == "earned"
    statuses = []
    for i in range(6):
        r = c.post("/v1/incidents", json={"demo": {"week": 6, "index": i}})
        assert r.status_code == 201
        statuses.append(r.json()["status"])
    assert "awaiting_approval" in statuses
    q = c.get("/v1/approvals").json()
    a = q[0]
    assert a["proposal"]["evidence"]
    done = c.post(f"/v1/approvals/{a['id']}", json={"approve": True, "actor": "on-call"}).json()
    assert done["status"] in ("closed", "handed_over", "awaiting_approval", "escalated")
    assert c.post(f"/v1/approvals/{a['id']}", json={"approve": True, "actor": "x"}).status_code == 409
    assert "pools" in c.get("/v1/autonomy").json()
    m = c.get("/metrics").text
    assert "vrl_incidents_total" in m and "vrl_approvals_pending" in m
    assert c.post("/v1/incidents", json={"backend": "anthropic"}).status_code in (201, 422)
    assert c.get("/v1/incidents/nope").status_code == 404


def test_mcp_server_lists_and_calls_tools_without_acting():
    from vrl.serve import mcp

    assert mcp.handle({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}})["result"]["serverInfo"]["name"] == "verified-remediation-loop"
    names = [t["name"] for t in mcp.handle({"jsonrpc": "2.0", "id": 2, "method": "tools/list"})["result"]["tools"]]
    assert names == ["propose_remediation", "autonomy_status"]
    r = mcp.handle({"jsonrpc": "2.0", "id": 3, "method": "tools/call", "params": {"name": "propose_remediation", "arguments": {"week": 2, "index": 4}}})["result"]
    assert not r["isError"] and r["structuredContent"]["hypotheses"] and all("tier_needed" in h for h in r["structuredContent"]["hypotheses"])
    assert mcp.handle({"jsonrpc": "2.0", "id": 4, "method": "nope"})["error"]["code"] == -32601
    assert mcp.handle({"jsonrpc": "2.0", "method": "notifications/initialized"}) is None
