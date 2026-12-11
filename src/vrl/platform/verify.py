"""
Verification: after an action, read the telemetry again. The action stands only if the symptom's error rate fell well
below its peak and no neighbour got worse. Otherwise the platform undoes it. The telemetry is the test oracle.
"""

from __future__ import annotations


def baseline_rates(tools, services: list[str]) -> dict[str, float]:
    return {s: tools.call("metric", {"service": s, "name": "error_rate"})["now"] for s in services}


def verify(tools, symptom: str, peak: float, before: dict[str, float], cfg: dict) -> dict:
    v = cfg["verify"]
    now = tools.call("metric", {"service": symptom, "name": "error_rate"})["now"]
    recovered = now <= max(0.004, v["recovered_ratio"] * peak)
    worse = []
    for s, b in before.items():
        if s == symptom:
            continue
        r = tools.call("metric", {"service": s, "name": "error_rate"})["now"]
        if r > max(0.004, v["neighbour_worse"] * b):
            worse.append(s)
    ok = recovered and not worse
    reason = "" if ok else ("symptom did not recover" if not recovered else f"collateral damage on {', '.join(worse)}")
    return {"ok": ok, "recovered": recovered, "worse": worse, "error_rate": now, "peak": peak, "reason": reason}
