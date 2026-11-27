"""p12b: reading of the p12 grid.

- effect of the counter fix (legacy -> corrected) on the current policy;
- direct answer: after a payout, P2 or back to P1 (the rest as today);
- best variant chosen on B_discovery (mean of the 4 accounts), then checked
  on B_validation and A_validation;
- rank correlation discovery / validation (does the optimisation generalise?).
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from lib import config

ACCOUNTS = ["NQ_US", "NQ_ASIA", "GC_US", "GC_ASIA"]
CURRENT = "micro300|goal5100|afterP2|P2_ONLY|min500"


def main():
    parts = []
    for a in ACCOUNTS:
        for pool in ["B_discovery", "B_validation", "A_validation"]:
            parts.append(pd.read_csv(config.RESULTS_DIR / "p12" / ("%s_%s.csv" % (a, pool))))
    t = pd.concat(parts, ignore_index=True)
    ev = t.pivot_table(index="variant", columns="pool", values="ev_per_eval", aggfunc="mean")
    diff = t.pivot_table(index="variant", columns="pool", values="diff_vs_current", aggfunc="mean")
    # SE of the mean of 4 independent accounts
    se = t.assign(v=t["diff_se"] ** 2).pivot_table(index="variant", columns="pool", values="v", aggfunc="sum")
    se = np.sqrt(se) / len(ACCOUNTS)
    cols = ["B_discovery", "B_validation", "A_validation"]

    print("=== EV per eval, mean of the 4 accounts ===")
    for name in ["legacy_current", CURRENT]:
        print("%-45s " % name + "  ".join("%s %6.1f" % (c, ev.loc[name, c]) for c in cols))

    print("\n=== After payout: P2 or back to P1 (other settings = current) ===")
    for v in [CURRENT, "micro300|goal5100|afterP1|P2_ONLY|min500",
              "micro300|goal5100|afterP2|ANY|min500", "micro300|goal5100|afterP1|ANY|min500",
              "mini_refill|goal5100|afterP2|P2_ONLY|min500"]:
        print("%-45s " % v + "  ".join("%s %6.1f (diff %+5.1f ± %4.1f)" % (c, ev.loc[v, c], diff.loc[v, c], se.loc[v, c]) for c in cols))

    order = ev["B_discovery"].sort_values(ascending=False)
    print("\n=== Top 15 on B_discovery ===")
    for v in order.index[:15]:
        print("%-45s " % v + "  ".join("%s %6.1f (%+5.1f ± %4.1f)" % (c, ev.loc[v, c], diff.loc[v, c], se.loc[v, c]) for c in cols))
    print("\n=== Bottom of the B_discovery ranking ===")
    for v in order.index[-5:]:
        print("%-45s " % v + "  ".join("%s %6.1f" % (c, ev.loc[v, c]) for c in cols))

    grid_only = ev.drop(index="legacy_current")
    r1 = grid_only["B_discovery"].rank().corr(grid_only["B_validation"].rank())
    r2 = grid_only["B_discovery"].rank().corr(grid_only["A_validation"].rank())
    print("\nRank correlation discovery / B_validation = %.2f, discovery / A_validation = %.2f" % (r1, r2))

    print("\n=== Mean effect of each setting (mean over the other settings) ===")
    meta = t[t["variant"] != "legacy_current"]
    for col in ["after", "when", "min_payout", "goal", "p2"]:
        g = meta.pivot_table(index=col, columns="pool", values="ev_per_eval", aggfunc="mean")
        print(g[cols].round(1).to_string())
        print()

    best = order.index[0]
    print("Best on discovery: %s" % best)
    per = t[t["variant"].isin([CURRENT, best])].pivot_table(index=["account", "variant"], columns="pool",
                                                           values="ev_per_eval")
    print(per[cols].round(1).to_string())
    ev.to_csv(config.RESULTS_DIR / "p12" / "summary_ev.csv")
    diff.to_csv(config.RESULTS_DIR / "p12" / "summary_diff.csv")


if __name__ == "__main__":
    main()
