"""Grounding, the dry run, verification and earned autonomy do what the README says."""

from conftest import first

from vrl.platform import grounding
from vrl.platform.actions import dry_run
from vrl.platform.autonomy import Autonomy, wilson_lower
from vrl.platform.hypothesis import Hypothesis
from vrl.platform.responder import Design, Responder
from vrl.platform.tools import Toolbox
from vrl.platform.verify import baseline_rates, verify
from vrl.sim.model import SimModel
from vrl.world.stack import Stack


def _stack(world, inc, t=3):
    s = Stack(world, inc, 41)
    s.now = t
    return s


def test_grounding_rejects_unseen_ids_and_evidence_about_another_service(world, dev):
    inc = first(dev, kind="downstream")
    tools = Toolbox(_stack(world, inc))
    tr = tools.call("traces", {"service": inc.symptom})
    logs = tools.call("logs", {"service": inc.root})
    ok = Hypothesis("rollback", inc.root, [logs[0]["id"], tr[0]["trace_id"]])
    assert grounding.check(ok, tools.ledger)["ok"]
    assert grounding.check(Hypothesis("rollback", inc.root, ["deadbeefdeadbeef"]), tools.ledger)["unseen"] == ["deadbeefdeadbeef"]
    other = next(n for n in ("search", "catalog", "account") if n not in (inc.root, inc.symptom))
    assert not grounding.check(Hypothesis("rollback", other, [logs[0]["id"]]), tools.ledger)["ok"]


def test_dry_run_refuses_impossible_and_unwarranted_changes(world, cfg, dev):
    inc = first(dev, kind="bad_deploy", coincident=True)
    s = _stack(world, inc)
    assert dry_run(Hypothesis("rollback", inc.root), s, cfg)["ok"]
    healthy = dry_run(Hypothesis("rollback", inc.coincident), s, cfg)
    assert not healthy["ok"] and "healthy" in healthy["reason"]
    assert not dry_run(Hypothesis("scale", "cart-db"), s, cfg)["ok"]
    assert not dry_run(Hypothesis("flag_off", "checkout.nope"), s, cfg)["ok"]


def test_verification_sees_collateral_damage(world, cfg, dev):
    inc = first(dev, kind="bad_deploy", coincident=True)
    s = _stack(world, inc)
    tools = Toolbox(s)
    before = baseline_rates(tools, [inc.symptom, inc.coincident])
    s.apply("rollback", inc.coincident)
    s.now += cfg["verify"]["wait_min"] - 2
    v = verify(tools, inc.symptom, 0.1, before, cfg)
    assert not v["ok"] and (inc.coincident in v["worse"] or not v["recovered"])


def test_autonomy_is_earned_pooled_and_lost_on_harm(cfg):
    a = Autonomy(cfg, "earned")
    assert a.tier("rollback", "cart", False) == "approve" and a.tier("none", "cart", False) == "auto"
    for _ in range(12):
        a.record("rollback", "cart", True, False, 0)
    assert a.tier("rollback", "search", False) == "auto" and a.tier("rollback", "checkout", True) == "approve"
    a.record("rollback", "search", False, True, 1)  # one harmful rollback: the pool falls below the bar for everyone
    assert a.tier("rollback", "search", False) == "approve" and a.tier("rollback", "cart", False) == "approve"
    for _ in range(10):
        a.record("rollback", "cart", True, False, 2)
    assert a.tier("rollback", "cart", False) == "auto" and a.tier("rollback", "search", False) == "approve"  # search stays demoted
    assert a.tier("silence", "cart", False) == "approve"
    assert wilson_lower(0, 0) == 0 and wilson_lower(12, 12) > 0.8 > wilson_lower(6, 6)


def test_the_loop_closes_a_bad_deploy_and_undoes_a_wrong_change(world, cfg, dev):
    d = Design("platform", **{**cfg["designs"]["platform"], "autonomy": "auto"})
    inc = first(dev, kind="bad_deploy")
    s = Stack(world, inc, 41)
    out = Responder(d, cfg, SimModel(inc, world["models"]["sonnet-sim"], 41), Autonomy(cfg, "auto")).run(s, 0)
    assert out.status in ("closed", "handed_over")
    storm = first(dev, kind="retry_storm")
    prof = {**world["models"]["sonnet-sim"], "storm_as_capacity": 1.0, "second_right": 1.0, "cite_unseen_when_wrong": 0, "cite_unseen_when_right": 0}
    s = Stack(world, storm, 41)
    out = Responder(d, cfg, SimModel(storm, prof, 41), Autonomy(cfg, "auto")).run(s, 0)
    whats = [e["what"] for e in out.events]
    assert "verify_failed" in whats and "undone" in whats and out.status == "closed" and out.executed[-1]["action"] == "shed_load"
