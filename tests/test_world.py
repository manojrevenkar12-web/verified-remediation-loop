"""The stack behaves like production telemetry: the right change fixes, the wrong one shows up, nothing is random."""

from conftest import first

from vrl.world.stack import Stack


def test_the_alert_service_burns_and_the_right_change_fixes_it(world, dev):
    inc = first(dev, kind="bad_deploy")
    s = Stack(world, inc, 41)
    s.now = 2
    assert s.metric(inc.symptom, "error_rate")["now"] > 0.02 and s.alerts()
    s.apply("rollback", inc.root)
    s.now += 3
    assert s.metric(inc.symptom, "error_rate")["now"] < 0.005 and s.impact_rate(s.now) == 0


def test_scaling_into_a_retry_storm_makes_it_worse(world, dev):
    inc = first(dev, kind="retry_storm")
    s = Stack(world, inc, 41)
    s.now = 3
    before = s.impact_rate(3)
    aid = s.apply("scale", inc.root)
    assert s.impact_rate(4) > before * 1.5
    s.now = 6
    s.undo(aid)
    assert abs(s.impact_rate(7) - before) < 1e-9


def test_touching_a_healthy_service_shows_on_its_own_error_rate(world, dev):
    inc = first(dev, kind="bad_deploy", coincident=True)
    s = Stack(world, inc, 41)
    s.now = 3
    base = s.metric(inc.coincident, "error_rate")["now"]
    s.apply("rollback", inc.coincident)
    s.now = 5
    assert s.metric(inc.coincident, "error_rate")["now"] > 3 * base


def test_noisy_alerts_hurt_nobody_and_clear_on_their_own(world, dev):
    inc = first(dev, kind="noisy_alert")
    s = Stack(world, inc, 41)
    assert all(s.impact_rate(t) == 0 for t in range(60)) and s.alerts() and not s.traces(inc.symptom)
    s.now = inc.recover_at
    assert not s.alerts()


def test_ids_are_stable_and_fabricated_ones_do_not_resolve(world, dev):
    inc = first(dev, kind="downstream")
    a, b = Stack(world, inc, 41), Stack(world, inc, 41)
    assert a.logs(inc.root) == b.logs(inc.root) and a.traces(inc.symptom) == b.traces(inc.symptom)
    assert a.exists(a.traces(inc.symptom)[0]["trace_id"]) and not a.exists("0123456789abcdef")
