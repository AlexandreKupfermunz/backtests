"""
Test 4 (validation part). Validation days: 2025-08-26 -> 2026-06-23. The hold-out stays closed.

- Retained cells (all 5 rules on discovery): official check of the frozen setting.
    mean R > 0 and t > 1 = confirmed; t > 2 = strong; else abandoned.
    Another stop replaces the box stop only if its smoothed discovery t was higher AND it does better
    trade by trade on validation (paired mean difference > 0).
- Cells that fail ONLY rule 3 (luck after Benjamini-Hochberg): same numbers, labelled INFORMATION.
  They stay abandoned (amendment written before this script was run).

Output: results/multi/cells_validation.csv
"""
import os

import numpy as np
import pandas as pd

import _paths  # noqa: F401
from pre_open.multi import design
from pre_open.multi.data import MarketArrays
from pre_open.multi.markets import MARKETS
from pre_open.multi.sessions import SESSIONS
from pre_open.multi.study import AtrTables, run_one, side_series, t_stat, max_drawdown

OUT = os.path.join(_paths.PROJECT_DIR, "results", "multi")


def parse(name):
    parts = name.split("|")
    tf = int(parts[0].replace("min", ""))
    stop = parts[1]
    target = parts[2].replace("tp", "")
    flat = parts[3].replace("flat_", "")
    return tf, stop, target, flat


def main():
    cells = pd.read_csv(os.path.join(OUT, "cells_discovery.csv"))
    rule_cols = ["rule1 trades", "rule2 share box", "rule4 drift fade", "rule5 blocks"]
    others_ok = cells[rule_cols].all(axis=1)
    official = cells["retained (discovery)"].astype(bool)
    info = others_ok & (~cells["rule3 luck BH"].astype(bool)) & (~official)
    todo = cells[official | info].copy()
    todo["status"] = np.where(official[official | info], "officiel", "INFORMATION (rate la regle 3)")
    rows = []
    for key in todo["market"].unique():
        m = MARKETS[key]
        arr = MarketArrays(key)
        atr = AtrTables(arr, design.TIMEFRAMES)
        for _, c in todo[todo["market"] == key].iterrows():
            tf, stop, target, flat = parse(c["chosen"])
            box = run_one(arr, m, SESSIONS[c["session"]], design.VALIDATION[0], design.VALIDATION[1], tf, stop,
                          flat, target, atr)
            brk, drift, fade = side_series(box, c["side"])
            n, mean, t = t_stat(brk)
            _, md, _ = t_stat(drift)
            row = {"cell": c["cell"], "status": c["status"], "setting (frozen on discovery)": c["chosen"],
                   "discovery mean R": c["check mean R"], "discovery t": c["check t"],
                   "validation trades": n, "validation mean R": mean, "validation t": t,
                   "validation total R": float(np.nansum(brk)), "validation max DD R": max_drawdown(brk),
                   "validation drift mean R": md}
            if mean > 0 and t > 2:
                row["verdict"] = "fort"
            elif mean > 0 and t > 1:
                row["verdict"] = "confirme"
            else:
                row["verdict"] = "abandonne"
            if c["status"] != "officiel":
                row["verdict"] = row["verdict"] + " (information)"
            alt = c.get("best other stop")
            if isinstance(alt, str) and len(alt) > 0:
                a_tf, a_stop, a_target, a_flat = parse(alt)
                other = run_one(arr, m, SESSIONS[c["session"]], design.VALIDATION[0], design.VALIDATION[1], a_tf,
                                a_stop, a_flat, a_target, atr)
                b2, _, _ = side_series(other, c["side"])
                n2, m2, t2 = t_stat(b2)
                both = np.isfinite(brk) & np.isfinite(b2)
                diff = b2[both] - brk[both]
                _, md2, td2 = t_stat(diff)
                row.update({"other stop setting": alt, "other stop better on discovery map":
                            bool(c["other stop better on discovery"]), "other stop validation mean R": m2,
                            "other stop validation t": t2, "paired difference (other - box) mean R": md2,
                            "paired difference t": td2,
                            "other stop replaces box": bool(c["other stop better on discovery"]) and (md2 > 0)})
            rows.append(row)
            print(c["cell"], "done", flush=True)
        del arr, atr
    res = pd.DataFrame(rows)
    res.to_csv(os.path.join(OUT, "cells_validation.csv"), index=False, float_format="%.4f")
    pd.set_option("display.width", 260)
    pd.set_option("display.max_columns", 40)
    print(res.round(3).T.to_string())


if __name__ == "__main__":
    main()
