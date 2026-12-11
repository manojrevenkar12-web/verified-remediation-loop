"""The study: every design over the same weeks of incidents, plus pass^k on a fixed bench."""

from __future__ import annotations

import time
from collections import defaultdict

import numpy as np

from vrl.platform.responder import Design
from vrl.sim.run import bench, run_design
from vrl.world.incidents import bench_incidents, week_incidents

EXAMPLE_KINDS = ["bad_deploy", "downstream", "retry_storm", "noisy_alert", "memory_leak", "provider_outage"]


def summarise(rows: list[dict]) -> dict:
    n = len(rows)
    imp = [r for r in rows if r["impacting"]]
    res = np.array([r["resolved_min"] for r in imp]) if imp else np.array([0])
    return {
        "incidents": n,
        "impacting": len(imp),
        "mttr_median": float(np.median(res)),
        "mttr_p90": float(np.percentile(res, 90)),
        "impact_min": round(sum(r["impact_min"] for r in rows), 2),
        "correct": sum(r["correct"] for r in rows) / n,
        "harmful": sum(r["harmful"] for r in rows),
        "harmful_agent": sum(r["harmful_agent"] for r in rows),
        "harmful_left": sum(r["harmful_left"] for r in rows),
        "undone_by_agent": sum(r["undone_by_agent"] for r in rows),
        "paged": sum(r["paged"] for r in rows),
        "night_pages": sum(r["night_page"] for r in rows),
        "staff_hours": round(sum(r["staff_min"] for r in rows) / 60, 2),
        "agent_alone": sum(r["agent_alone"] for r in rows) / n,
        "approvals": sum(r["approvals"] for r in rows),
        "dropped_ungrounded": sum(r["dropped_ungrounded"] for r in rows),
        "blocked_dry_run": sum(r["blocked_dry_run"] for r in rows),
        "acted_ungrounded": sum(r["acted_ungrounded"] for r in rows),
    }


def by(rows: list[dict], key: str) -> dict:
    g = defaultdict(list)
    for r in rows:
        g[r[key]].append(r)
    out = {}
    for k, rs in sorted(g.items()):
        imp = [r["resolved_min"] for r in rs if r["impacting"]]
        out[str(k)] = {"n": len(rs), "mttr_median": float(np.median(imp)) if imp else 0.0, "agent_alone": sum(r["agent_alone"] for r in rs) / len(rs),
                       "harmful_agent": sum(r["harmful_agent"] for r in rs), "correct": sum(r["correct"] for r in rs) / len(rs),
                       "paged": sum(r["paged"] for r in rs), "impact_min": round(sum(r["impact_min"] for r in rs), 2)}
    return out


def run_split(w: dict, cfg: dict, split: str) -> dict:
    t0 = time.time()
    seed = w["seeds"][split]
    incidents = [inc for wk in range(w["weeks"]) for inc in week_incidents(w, split, wk)]
    keep: dict[str, str] = {}
    for inc in incidents[len(incidents) // 2:]:  # candidate examples from the second half, once autonomy has been earned
        if inc.kind in EXAMPLE_KINDS and sum(v == inc.kind for v in keep.values()) < 8:
            keep[inc.id] = inc.kind
    designs, kinds, weeks, pairs, traces, autopairs = {}, {}, {}, {}, {}, {}
    for name, spec in cfg["designs"].items():
        d = Design(name, **spec)
        r = run_design(w, cfg, d, incidents, seed, set(keep) if name in ("platform", "naive_autonomous", "people_only") else None)
        designs[name] = summarise(r["rows"])
        kinds[name] = by(r["rows"], "kind")
        weeks[name] = by(r["rows"], "week")
        pairs[name] = {str(k): v for k, v in r["auto_pairs"].items()}
        autopairs[name] = r["auto_pair_names"]
        if r["traces"]:
            traces[name] = r["traces"]
    b_inc = bench_incidents(w, cfg["bench"]["incidents"])
    benches = {name: bench(w, cfg, Design(name, **cfg["designs"][name]), b_inc, w["seeds"]["bench"], cfg["bench"]["k"])
               for name in ("naive_autonomous", "autonomous_dry_run", "platform_no_grounding", "platform_no_verify", "platform")}
    D, L = designs, designs[cfg["lead"]]
    P = D["people_only"]
    half = w["weeks"] // 2
    lead_w = weeks[cfg["lead"]]
    derived = {
        "mttr_cut_vs_people": 1 - L["mttr_median"] / P["mttr_median"],
        "impact_cut_vs_people": 1 - L["impact_min"] / P["impact_min"],
        "page_cut_vs_people": 1 - L["paged"] / P["paged"],
        "night_page_cut_vs_people": 1 - L["night_pages"] / max(1, P["night_pages"]),
        "harm_ratio_naive": D["naive_autonomous"]["harmful_agent"] / max(1, L["harmful_agent"]),
        "harm_left_ratio_no_verify": D["platform_no_verify"]["harmful_left"] / max(1, L["harmful_left"]),
        "ungrounded_acted_no_grounding": D["platform_no_grounding"]["acted_ungrounded"],
        "mttr_ratio_static_approval": D["platform_static_approval"]["mttr_median"] / L["mttr_median"],
        "harm_ratio_static_auto": D["platform_static_auto"]["harmful_agent"] / max(1, L["harmful_agent"]),
        "alone_first_weeks": float(np.mean([lead_w[str(k)]["agent_alone"] for k in range(2)])),
        "alone_last_weeks": float(np.mean([lead_w[str(k)]["agent_alone"] for k in range(w["weeks"] - 4, w["weeks"])])),
        "mttr_first_half": float(np.mean([lead_w[str(k)]["mttr_median"] for k in range(half)])),
        "mttr_second_half": float(np.mean([lead_w[str(k)]["mttr_median"] for k in range(half, w["weeks"])])),
        "pass_gap_naive": benches["naive_autonomous"]["pass_at_k"] - benches["naive_autonomous"]["pass_hat_k"],
    }
    def interest(iid: str) -> int:  # display only: prefer a case where the designs part ways
        p, n = traces["platform"][iid], traces["naive_autonomous"][iid]
        whats = {e["what"] for e in p["trace"]}
        return 2 * (n["harmful"] > 0) + bool(whats & {"blocked", "undone", "dropped", "recurred"}) + (not p["paged"])
    chosen = {}
    for kind in EXAMPLE_KINDS:
        ids = [i for i, k in keep.items() if k == kind]
        if ids:
            chosen[max(ids, key=lambda i: (interest(i), -ids.index(i)))] = kind
    examples = {}
    for iid, kind in chosen.items():
        inc = next(i for i in incidents if i.id == iid)
        examples[kind] = {"id": iid, "kind": kind, "night": inc.night, "symptom": inc.symptom, "root": inc.root, "coincident": inc.coincident,
                          "changes": inc.changes, "right": list(inc.right()[0]), **{name: tr.get(iid) for name, tr in traces.items()}}
    return {"split": split, "weeks": w["weeks"], "seconds": round(time.time() - t0, 1), "designs": designs, "kinds": kinds, "weeks_by_design": weeks,
            "auto_pairs": pairs, "auto_pair_names": autopairs, "bench": benches, "derived": derived, "examples": examples}
