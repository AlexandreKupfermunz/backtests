"""
Step 4: the purest test of the idea.
Only the FIRST touch of each level (first fill, no missed touch
before, zone never crossed). No costs: does price make +k ticks
before -k ticks more often on a real level than on a placebo?

    python scripts/s04_first_touch.py
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import config as cfg                                     # noqa: E402

KS = [8, 16, 30, 60, 120]


def first_hit_share(ff, fa, th, k):
    """Share of trades where price makes +k before -k (no costs, no slippage)."""
    i = int(np.nonzero(th == k)[0][0])
    f = ff[:, i]
    a = fa[:, i]
    decided = (f < a) | (a < f)
    up = (f < a)
    return up[decided].mean(), int(decided.sum())


def main():
    out = cfg.RESULTS_DIR
    ev = pd.read_parquet(out / "events.parquet")
    pz = np.load(out / "paths.npz")
    th = pz["thresholds"]
    ff = pz["first_fav"]
    fa = pz["first_adv"]

    first = ((ev["fill_no"] == 0) & (ev["miss_no"] == 0) & (ev["traversed"] == 0)).to_numpy()
    keep = (ev["split"] != "holdout").to_numpy()
    rows = []
    groups = [("all", np.ones(len(ev), dtype=bool))]
    for lvl in ["HIGH", "LOW", "MID", "POC", "IMB"]:
        groups.append((lvl, (ev["level"] == lvl).to_numpy()))
    groups.append(("age 1 session", (ev["age"] == 1).to_numpy()))
    groups.append(("age 2-7", ((ev["age"] >= 2) & (ev["age"] <= 7)).to_numpy()))
    groups.append(("age 8+", (ev["age"] >= 8).to_numpy()))
    for sel_name, sel in [("first touch", first), ("all touches", np.ones(len(ev), dtype=bool))]:
        for gname, g in groups:
            for plac in [False, True]:
                m = keep & sel & g & (ev["is_placebo"].to_numpy() == plac)
                row = {"selection": sel_name, "group": gname, "placebo": plac, "n": int(m.sum())}
                for k in KS:
                    share, n_dec = first_hit_share(ff[m], fa[m], th, k)
                    row["+%d before -%d" % (k, k)] = round(100 * share, 1)
                rows.append(row)
    res = pd.DataFrame(rows)
    res.to_csv(out / "G_first_touch.csv", index=False)
    print(res.to_string(index=False))


if __name__ == "__main__":
    main()
