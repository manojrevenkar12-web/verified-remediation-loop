"""Generate README.md and docs/charts/*.svg from results/. Edit docs/README.template.md, never README.md."""

from __future__ import annotations

import json
from pathlib import Path

import yaml

ORDER = ["people_only", "assist_only", "naive_autonomous", "autonomous_dry_run", "platform_no_grounding", "platform_no_verify",
         "platform_static_approval", "platform_static_auto", "platform"]
LABEL = {
    "people_only": "On-call people only",
    "assist_only": "Agent investigates, people act",
    "naive_autonomous": "Agent acts on its first idea",
    "autonomous_dry_run": "Agent acts after a dry run",
    "platform_no_grounding": "Platform without grounding",
    "platform_no_verify": "Platform without verification",
    "platform_static_approval": "Platform, approval for everything",
    "platform_static_auto": "Platform, autonomy from day one",
    "platform": "Platform (all of it)",
}
NOTE = {
    "people_only": "the page goes to a person, who investigates and acts (86% right first time).",
    "assist_only": "the agent investigates and posts its finding; a person reads it and acts. Assistant Investigations today.",
    "naive_autonomous": "the agent executes its first hypothesis with no checks.",
    "autonomous_dry_run": "the same, but the action's preconditions and the target's own telemetry are checked first.",
    "platform": "grounded evidence, dry run with a telemetry precondition, approval until each action has earned autonomy, "
                "verification against the telemetry after every change with undo, a watch window after restarts.",
}
LEAD = "platform"
INK, HI, BASE, PEOPLE = "#1b1f27", "#0b7285", "#d5d9df", "#4253b8"
KIND = {"bad_deploy": "Bad deploy", "downstream": "Failing dependency", "flag_regression": "Feature flag", "capacity": "Capacity",
        "retry_storm": "Retry storm", "memory_leak": "Memory leak", "bad_config": "Bad config push", "noisy_alert": "Noisy alert",
        "provider_outage": "Provider outage"}


def _esc(s: str) -> str:
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def bars(rows, title: str, fmt, w=780, x0=290) -> str:
    h = 46 + 30 * len(rows)
    maxv = max(abs(v) for _, v, _ in rows) * 1.18 or 1
    body = f'<text x="16" y="26" font-size="15" font-weight="600" fill="{INK}">{_esc(title)}</text>'
    for k, (label, v, tone) in enumerate(rows):
        y = 44 + 30 * k
        bw = (w - x0 - 110) * max(v, 0) / maxv
        col = HI if tone == "lead" else PEOPLE if tone == "people" else BASE
        body += f'<text x="{x0 - 10}" y="{y + 15}" font-size="13" text-anchor="end" fill="{INK}" font-weight="{600 if tone == "lead" else 400}">{_esc(label)}</text>'
        body += f'<rect x="{x0}" y="{y + 3}" width="{max(bw, 1):.1f}" height="18" rx="3" fill="{col}"/>'
        body += f'<text x="{x0 + bw + 8:.1f}" y="{y + 16}" font-size="13" fill="{INK}">{fmt(v)}</text>'
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="{w}" height="{h}" role="img" aria-label="{_esc(title)}" '
            f'font-family="Inter, Helvetica, Arial, sans-serif"><rect width="{w}" height="{h}" fill="#ffffff"/>{body}</svg>\n')


def pct(v: float) -> str:
    return f"{100 * v:.0f}%"


def render(root: Path) -> None:
    res = root / "results"
    split = "heldout" if (res / "heldout.json").exists() else "dev"
    r = json.loads((res / f"{split}.json").read_text())
    cl = json.loads((res / f"claims-{split}.json").read_text()) if (res / f"claims-{split}.json").exists() else None
    world = yaml.safe_load((root / "configs/world.yml").read_text())
    D, X, B = r["designs"], r["derived"], r["bench"]
    L, P = D[LEAD], D["people_only"]
    tone = lambda k: "lead" if k == LEAD else "people" if k == "people_only" else "other"
    charts = root / "docs/charts"
    charts.mkdir(parents=True, exist_ok=True)
    (charts / "impact.svg").write_text(bars([(LABEL[k], D[k]["impact_min"], tone(k)) for k in ORDER], "User-impact minutes (full-outage equivalent)", lambda v: f"{v:,.0f}"))
    (charts / "mttr.svg").write_text(bars([(LABEL[k], D[k]["mttr_median"], tone(k)) for k in ORDER], "Median minutes to recovery", lambda v: f"{v:.0f}"))
    (charts / "harm.svg").write_text(bars([(LABEL[k], D[k]["harmful_agent"], tone(k)) for k in ORDER[2:]], "Harmful changes made by the agent", lambda v: f"{v:.0f}"))

    def row(k: str) -> str:
        x = D[k]
        name = f"**{LABEL[k]}**" if k == LEAD else LABEL[k]
        return (f"| {name} | {x['mttr_median']:.0f} | {x['mttr_p90']:.0f} | {x['impact_min']:,.0f} | {x['harmful_agent']} | {x['harmful_left']} | "
                f"{x['paged']} | {x['night_pages']} | {x['staff_hours']:.0f} | {pct(x['agent_alone'])} |")

    kinds = r["kinds"][LEAD]
    kp = r["kinds"]["people_only"]
    kind_rows = "\n".join(f"| {KIND[k]} | {v['n']} | {v['mttr_median']:.0f} | {kp[k]['mttr_median']:.0f} | {pct(v['agent_alone'])} | {v['harmful_agent']} |" for k, v in kinds.items())
    bench_rows = "\n".join(f"| {LABEL[k]} | {pct(B[k]['pass_at_1'])} | {pct(B[k]['pass_at_k'])} | **{pct(B[k]['pass_hat_k'])}** |" for k in
                           ("naive_autonomous", "autonomous_dry_run", "platform_no_verify", "platform_no_grounding", "platform"))
    findings = ("\n".join(f"- ❌ **{x['id']}**: " + "; ".join(f"`{c['path']}` was {c['lhs']} against {c['op']} {c['rhs']}" for c in x["checks"] if not c["ok"])
                          for x in cl["claims"] if not x["holds"]) or "- Every claim held.") if cl else "- Not evaluated yet."
    vals = {
        "split": "held-out" if split == "heldout" else "dev",
        "run_note": ("The held-out weeks were run once, after the claims and the dev results were locked." if split == "heldout"
                     else "These are dev weeks, used to build and tune; the held-out weeks have not been run yet."),
        "weeks": r["weeks"], "incidents": L["incidents"], "per_week": world["incidents_per_week"], "night": pct(world["night_share"]),
        "table": "\n".join(row(k) for k in ORDER),
        "claims": "\n".join(f"- {'✅' if x['holds'] else '❌'} **{x['id']}**: {x['text']}" for x in cl["claims"]) if cl else "Not evaluated yet.",
        "held": f"{cl['held']} of {cl['total']}" if cl else "–", "findings": findings,
        "designs": "\n".join(f"- **{LABEL[k]}**: {NOTE.get(k, 'the platform with this one part changed.')}" for k in ORDER),
        "m_l": f"{L['mttr_median']:.0f}", "m_p": f"{P['mttr_median']:.0f}", "i_l": f"{L['impact_min']:,.0f}", "i_p": f"{P['impact_min']:,.0f}",
        "i_cut": pct(X["impact_cut_vs_people"]), "m_cut": pct(X["mttr_cut_vs_people"]), "np_l": L["night_pages"], "np_p": P["night_pages"],
        "np_cut": pct(X["night_page_cut_vs_people"]), "pg_l": L["paged"], "pg_p": P["paged"], "sh_l": f"{L['staff_hours']:.0f}", "sh_p": f"{P['staff_hours']:.0f}",
        "h_naive": D["naive_autonomous"]["harmful_agent"], "h_dry": D["autonomous_dry_run"]["harmful_agent"], "h_l": L["harmful_agent"],
        "hl_nv": D["platform_no_verify"]["harmful_left"], "hl_l": L["harmful_left"], "undone": L["undone_by_agent"],
        "ug": D["platform_no_grounding"]["acted_ungrounded"], "regrounded": "", "blocked": L["blocked_dry_run"],
        "a_first": pct(X["alone_first_weeks"]), "a_last": pct(X["alone_last_weeks"]), "m_first": f"{X['mttr_first_half']:.0f}", "m_second": f"{X['mttr_second_half']:.0f}",
        "m_sa": f"{D['platform_static_approval']['mttr_median']:.0f}", "pg_sa": D["platform_static_approval"]["paged"],
        "i_auto": f"{D['platform_static_auto']['impact_min']:,.0f}", "h_auto": D["platform_static_auto"]["harmful_agent"], "m_auto": f"{D['platform_static_auto']['mttr_median']:.0f}",
        "b_l": pct(B["platform"]["pass_hat_k"]), "b_n": pct(B["naive_autonomous"]["pass_hat_k"]), "b_n_at": pct(B["naive_autonomous"]["pass_at_k"]), "k": B["platform"]["k"],
        "b_n_inc": B["platform"]["n"], "pairs": ", ".join(f"`{p}`" for p in r["auto_pair_names"][LEAD]) or "none",
        "cap_alone": pct(kinds["capacity"]["agent_alone"]), "storm_harm": kinds["retry_storm"]["harmful_agent"],
        "kind_table": kind_rows, "bench_table": bench_rows, "seconds": r["seconds"],
        "i_ng": f"{D['platform_no_grounding']['impact_min']:,.0f}",
    }
    text = (root / "docs/README.template.md").read_text()
    for k, v in vals.items():
        text = text.replace("{{" + k + "}}", str(v))
    (root / "README.md").write_text(text)
