"""
Test 9: the hold-out (2026-06-24 -> 2026-11-17). Run it ONCE, at the very end
(after CL, 6E and RTY have gone through tests 0-8 with their full history).

What it tests (frozen before opening):
  1. the NQ rules of test 1, unchanged, on every market that is ready;
  2. every cell retained by test 4 (official status, verdict 'confirme' or 'fort') with its frozen setting;
  3. nothing else, unless an amendment of results/multi/preregistration.json written BEFORE opening
     names an exact setting.

After a real run, results/multi/holdout_opened.json is written and a second run is refused.
Run:  python multi/m09_test9_holdout.py --dry-run   (same code on VALIDATION days, opens nothing)
      python multi/m09_test9_holdout.py             (the real, one-time test)
"""
import json
import os
import sys
from datetime import datetime

import numpy as np
import pandas as pd

import _paths  # noqa: F401
from pre_open.multi import design
from pre_open.multi.data import MarketArrays
from pre_open.multi.markets import MARKETS
from pre_open.multi.sessions import SESSIONS
from pre_open.multi.study import AtrTables, run_one, side_series, t_stat, max_drawdown

OUT = os.path.join(_paths.PROJECT_DIR, "results", "multi")
GUARD = os.path.join(OUT, "holdout_opened.json")
TRANSFER = [("A. NY shorts 5 min 3R", "newyork", 5, "3", "short"),
            ("B. Chine 2 min 5R", "china", 2, "5", "long"),
            ("B. Chine 2 min 5R", "china", 2, "5", "short")]


def frozen_list():
    items = []
    for key in design.MARKETS_READY:
        for name, skey, tf, target, side in TRANSFER:
            items.append({"market": key, "what": "test 1: " + name, "session": skey, "tf": tf, "stop": "box",
                          "flat": "session", "target": target, "side": side, "min_risk": False})
    path = os.path.join(OUT, "cells_validation.csv")
    if os.path.exists(path):
        val = pd.read_csv(path)
        keep = (val["status"] == "officiel") & val["verdict"].isin(["confirme", "fort"])
        for _, c in val[keep].iterrows():
            parts = c["setting (frozen on discovery)"].split("|")
            stop = parts[1]
            if bool(c.get("other stop replaces box", False)):
                parts = c["other stop setting"].split("|")
                stop = parts[1]
            key, skey, side = c["cell"].split("|")
            items.append({"market": key, "what": "case retenue", "session": skey,
                          "tf": int(parts[0].replace("min", "")), "stop": stop,
                          "flat": parts[3].replace("flat_", ""), "target": parts[2].replace("tp", ""),
                          "side": side, "min_risk": True})
    return items


def main():
    dry = "--dry-run" in sys.argv
    if (not dry) and os.path.exists(GUARD):
        print("The multi-market hold-out was already opened (" + GUARD + "). Refusing to run again.")
        return
    if dry:
        first, last = design.VALIDATION
    else:
        first, last = design.HOLDOUT
    items = frozen_list()
    rows = []
    for key in sorted(set(i["market"] for i in items)):
        m = MARKETS[key]
        arr = MarketArrays(key)
        atr = AtrTables(arr, design.TIMEFRAMES)
        for it in [i for i in items if i["market"] == key]:
            df = run_one(arr, m, SESSIONS[it["session"]], first, last, it["tf"], it["stop"], it["flat"],
                         it["target"], atr, min_risk=it["min_risk"])
            brk, _, _ = side_series(df, it["side"])
            n, mean, t = t_stat(brk)
            rows.append({**it, "trades": n, "mean R": mean, "t": t, "total R": float(np.nansum(brk)),
                         "max DD R": max_drawdown(brk)})
        del arr, atr
    res = pd.DataFrame(rows)
    name = "holdout_dry_run.csv" if dry else "holdout_results.csv"
    res.to_csv(os.path.join(OUT, name), index=False, float_format="%.4f")
    if not dry:
        with open(GUARD, "w") as fh:
            json.dump({"opened_at": datetime.now().isoformat(timespec="seconds"), "items": items}, fh, indent=1)
    pd.set_option("display.width", 250)
    print(res.round(3).to_string(index=False))


if __name__ == "__main__":
    main()
