"""
Step n07: code check on the days already seen (no strategy result is used to decide anything).

1. Run of n06 on the old bars == results/multi/transfer_trades.csv (published multi chain)?
2. New file vs old bars, per old source file, on the seen days. Expected:
   identical on the NQ_4R and NQ_4R_test days (same range bars), close but not identical on the
   NQ_1min days (1 min bars give other entry prices than range bars).
Needs: n06 fresh and n06 old.
Output: results/nq_fresh/code_check.csv
"""
import os

import numpy as np
import pandas as pd

import _paths

OLD_FILES = {0: "NQ_4R", 1: "NQ_4R_test", 2: "NQ_1min"}


def main():
    f = pd.read_csv(os.path.join(_paths.WORK, "rules_fresh.csv.gz"), parse_dates=["local_date", "entry_ts"])
    o = pd.read_csv(os.path.join(_paths.WORK, "rules_old.csv.gz"), parse_dates=["local_date", "entry_ts"])
    f = f[f["costs"] == "MNQ"]
    o = o[o["costs"] == "MNQ"]

    # 1. my run on the old bars vs the published trades
    published = pd.read_csv(os.path.join(_paths.PROJECT_DIR, "results", "multi", "transfer_trades.csv"),
                            parse_dates=["local_date"])
    published = published[published["market"] == "NQ"]
    for rule, prefix in [("NY", "A."), ("China", "B.")]:
        pub = published[published["rule"].str.startswith(prefix)].drop_duplicates("local_date")
        pub = pub.set_index("local_date")
        mine = o[(o["rule"] == rule) & (o["direction"] != 0)].set_index("local_date")
        mine = mine[mine.index <= "2026-06-23"]
        common = pub.index.intersection(mine.index)
        same_dir = np.mean(pub.loc[common, "direction"].values == mine.loc[common, "direction"].values)
        same_r = np.mean(np.abs(pub.loc[common, "r"].values - mine.loc[common, "r"].values) < 1e-3)
        print(rule, "| published", len(pub), "| this run on old bars", len(mine), "| common", len(common),
              "| same direction", same_dir, "| same R", same_r)

    # 2. new file vs old bars on the seen days
    src = pd.read_csv(os.path.join(_paths.OUT, "compare_old_days.csv"))[["trade_date", "old_file"]]
    src["trade_date"] = pd.to_datetime(src["trade_date"])
    src = src.set_index("trade_date")["old_file"]
    rows = []
    for rule in ["NY", "China"]:
        a = f[f["rule"] == rule].set_index("local_date")
        b = o[o["rule"] == rule].set_index("local_date")
        common = a.index.intersection(b.index)
        common = common[_paths.in_ranges(common, _paths.SEEN)]
        old_file = src.reindex(common).fillna("?").values
        for name in sorted(set(old_file)):
            days = common[old_file == name]
            A = a.loc[days]
            B = b.loc[days]
            traded = (A["direction"].values != 0) & (B["direction"].values != 0)
            rows.append({"rule": rule, "old file": name, "common days": len(days),
                         "same direction": np.mean(A["direction"].values == B["direction"].values),
                         "same entry time": np.mean(A["entry_ts"].values == B["entry_ts"].values),
                         "same risk": np.mean(np.abs(A["risk_ticks"].values - B["risk_ticks"].values) < 1e-6),
                         "same R (+-0.01)": np.mean(np.abs(A["r"].values - B["r"].values) < 0.01),
                         "mean R new (both sides)": np.mean(A["r"].values[traded]),
                         "mean R old (both sides)": np.mean(B["r"].values[traded])})
        only_new = a.index.difference(b.index)
        only_new = only_new[_paths.in_ranges(only_new, _paths.SEEN)]
        only_old = b.index.difference(a.index)
        only_old = only_old[_paths.in_ranges(only_old, _paths.SEEN)]
        print(rule, "| seen days only in the new file:", [str(d.date()) for d in only_new])
        print(rule, "| seen days only in the old bars:", len(only_old), "(the new file starts 2024-02-23)")
    res = pd.DataFrame(rows)
    res.to_csv(os.path.join(_paths.OUT, "code_check.csv"), index=False, float_format="%.4f")
    pd.set_option("display.width", 250)
    print(res.round(3).to_string(index=False))


if __name__ == "__main__":
    main()
