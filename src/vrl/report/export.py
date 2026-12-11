"""Write the dashboard's data file from results/. The dashboard never computes a number itself."""

from __future__ import annotations

import json
from pathlib import Path

from vrl.report.readme import KIND, LABEL, LEAD, NOTE, ORDER


def export(root: Path) -> None:
    res = root / "results"
    split = "heldout" if (res / "heldout.json").exists() else "dev"
    r = json.loads((res / f"{split}.json").read_text())
    cl = json.loads((res / f"claims-{split}.json").read_text()) if (res / f"claims-{split}.json").exists() else {"claims": [], "held": 0, "total": 0}
    W = r["weeks_by_design"]
    data = {
        "split": split, "weeks": r["weeks"], "lead": LEAD,
        "designs": [{"id": k, "label": LABEL[k], "note": NOTE.get(k, "The platform with this one part changed."), **r["designs"][k]} for k in ORDER],
        "weekly": [{"week": int(wk), "autoPools": r["auto_pairs"][LEAD].get(wk, 0),
                    **{k: W[k][wk] for k in (LEAD, "people_only", "platform_static_auto", "platform_static_approval")}} for wk in sorted(W[LEAD], key=int)],
        "kinds": [{"kind": k, "label": KIND[k], **v, "people_mttr": r["kinds"]["people_only"][k]["mttr_median"]} for k, v in r["kinds"][LEAD].items()],
        "bench": [{"id": k, "label": LABEL[k], **v} for k, v in r["bench"].items()],
        "examples": r["examples"], "autoPairs": r["auto_pair_names"][LEAD],
        "claims": cl["claims"], "held": cl["held"], "total": cl["total"], "derived": r["derived"],
    }
    out = root / "dashboard/public/data/results.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(data, ensure_ascii=False, indent=1, default=str) + "\n")
