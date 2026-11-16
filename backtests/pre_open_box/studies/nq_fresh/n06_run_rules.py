"""
Step n06: the frozen rules, with the SAME functions as multi/m04_test1_transfer.py (run_rule).

  NY:    New York 09:30, 5 min candles, stop = other side of the box, target 3R, flat 15:55 NY
  China: Beijing 09:30, 2 min candles, stop = other side of the box, target 5R, flat 14:55 Beijing
Both sides are kept here; the side is chosen in n08. Costs: MNQ (main) and NQ (old study, info).

Usage: python n06_run_rules.py fresh   (new file)
       python n06_run_rules.py old     (bars of the old chain, for the code check of n07)
Output: WORK/rules_fresh.csv.gz or WORK/rules_old.csv.gz (one row per session day)
"""
import os
import sys

import pandas as pd

import _paths
from m04_test1_transfer import run_rule
from pre_open.multi.markets import MARKETS

RULES = [("NY", "newyork", 5, 3.0), ("China", "china", 2, 5.0)]


def load(which):
    if which == "fresh":
        from fresh_arrays import FreshArrays
        return FreshArrays()
    from pre_open.multi.data import MarketArrays
    return MarketArrays("NQ")


def main():
    which = sys.argv[1]
    arr = load(which)
    m = MARKETS["NQ"]
    costs = {"MNQ": (m.slip_ticks, m.commission_ticks()), "NQ": (1, 4.5 / 20.0 / 0.25)}
    parts = []
    for rule, session_key, tf, target in RULES:
        for cost_name in costs:
            slip, comm = costs[cost_name]
            df = run_rule(arr, m, session_key, tf, target, "2024-01-01", "2026-12-31", slip=slip, comm=comm)
            df["rule"] = rule
            df["costs"] = cost_name
            has_exit = df["exit_bar"].values >= 0
            df["exit_ts"] = pd.NaT
            exit_times = arr.ts[df["exit_bar"].values[has_exit]].astype("datetime64[ns]")
            df.loc[has_exit, "exit_ts"] = pd.DatetimeIndex(exit_times)
            parts.append(df)
            print(rule, cost_name, len(df), "session days", int((df["direction"] != 0).sum()), "signals", flush=True)
    out = os.path.join(_paths.WORK, "rules_" + which + ".csv.gz")
    pd.concat(parts).to_csv(out, index=False, float_format="%.6f")


if __name__ == "__main__":
    main()
