"""
Step n08: the verdicts written in results/nq_fresh/preregistration.json, block by block.

Blocks: B, C (semi-new, apart), D, and A+B+D together. A (before 2024) is EMPTY in this file.
Rules: NY shorts and China longs (with a reference edge), China both sides and NY longs (information).
  >= 200 trades: CONFIRME (mean > 0, t >= 2, beats the drift), A SURVEILLER (mean > 0, 1 <= t < 2), REJETE.
  <  200 trades: INCOMPATIBLE if mean R < reference - 2 x sd / sqrt(n), else COMPATIBLE.
Drift = being on the same side at the same time with the same risk, breakout or not.
Fade = the opposite trade of each signal.
Outputs: results/nq_fresh/verdicts.csv, trades_fresh_BCD.csv, verdict_opened.json
"""
import json
import os
from datetime import datetime

import numpy as np
import pandas as pd

import _paths

REFERENCE = {("NY", "short"): (0.30, 1.77), ("China", "long"): (0.27, 1.52)}
BLOCKS = [
    ("B", [_paths.BLOCK_B], True),
    ("C (semi-neuf)", [_paths.BLOCK_C], True),
    ("D", [_paths.BLOCK_D], True),
    ("A+B+D (A vide)", [_paths.BLOCK_B, _paths.BLOCK_D], True),
    ("info: B+C+D", [_paths.BLOCK_B, _paths.BLOCK_C, _paths.BLOCK_D], False),
    ("info: the whole file (mostly already seen)", [("2024-01-01", "2099-12-31")], False),
]
RULES = [("NY", "short", "NY shorts"), ("China", "long", "Chine longs"),
         ("China", "both", "Chine 2 cotes"), ("NY", "long", "NY longs (controle)")]


def side_series(df, side):
    """Breakout R, drift R and fade R per day (NaN = no trade)."""
    d = df["direction"].values
    r = df["r"].values
    rm = df["r_mirror"].values
    nan = np.full(len(d), np.nan)
    if side == "long":
        brk = np.where(d > 0, r, nan)
        drift = np.where(d > 0, r, np.where(d < 0, rm, nan))
        fade = np.where(d > 0, rm, nan)
    elif side == "short":
        brk = np.where(d < 0, r, nan)
        drift = np.where(d < 0, r, np.where(d > 0, rm, nan))
        fade = np.where(d < 0, rm, nan)
    else:
        brk = np.where(d != 0, r, nan)
        drift = np.where(d > 0, r, np.where(d < 0, rm, nan))      # always long
        fade = np.where(d != 0, rm, nan)
    return brk, drift, fade


def stats(x):
    x = x[np.isfinite(x)]
    n = len(x)
    if n == 0:
        return 0, np.nan, np.nan, np.nan
    if n == 1:
        return 1, float(x[0]), np.nan, np.nan
    sd = float(x.std(ddof=1))
    mean = float(x.mean())
    return n, mean, sd, mean / sd * np.sqrt(n)


def max_drawdown(x):
    x = x[np.isfinite(x)]
    if len(x) == 0:
        return np.nan
    equity = np.cumsum(x)
    peak = np.maximum.accumulate(np.concatenate([[0.0], equity]))[1:]
    return float(np.min(equity - peak))


def verdict(n, mean, t, drift_mean, reference):
    if reference is None or n == 0:
        return ""
    if n >= 200:
        if mean > 0 and t >= 2 and mean > drift_mean:
            return "CONFIRME"
        if mean > 0 and t >= 1:
            return "A SURVEILLER"
        return "REJETE"
    threshold = reference[0] - 2 * reference[1] / np.sqrt(n)
    if mean < threshold:
        return "INCOMPATIBLE"
    return "COMPATIBLE"


def main():
    f = pd.read_csv(os.path.join(_paths.WORK, "rules_fresh.csv.gz"), parse_dates=["local_date", "entry_ts", "exit_ts"])
    rows = []
    for cost_name in ["MNQ", "NQ"]:
        for rule, side, label in RULES:
            df = f[(f["rule"] == rule) & (f["costs"] == cost_name)]
            reference = REFERENCE.get((rule, side))
            for block_name, ranges, official in BLOCKS:
                sub = df[_paths.in_ranges(df["local_date"], ranges)]
                brk, drift, fade = side_series(sub, side)
                n, mean, sd, t = stats(brk)
                drift_mean = stats(drift)[1]
                row = {"costs": cost_name, "rule": label, "block": block_name, "session days": len(sub),
                       "trades": n, "mean R": mean, "sd R": sd, "t": t, "total R": float(np.nansum(brk)),
                       "max DD R": max_drawdown(brk), "drift mean R": drift_mean, "fade mean R": stats(fade)[1]}
                if reference is not None and n > 0:
                    row["incompatibility threshold"] = reference[0] - 2 * reference[1] / np.sqrt(n)
                    row["SE below reference"] = (reference[0] - mean) / (reference[1] / np.sqrt(n))
                if official:
                    row["verdict"] = verdict(n, mean, t, drift_mean, reference)
                else:
                    row["verdict"] = ""
                rows.append(row)
    res = pd.DataFrame(rows)
    res.to_csv(os.path.join(_paths.OUT, "verdicts.csv"), index=False, float_format="%.4f")

    fresh = f[(f["costs"] == "MNQ") & _paths.in_ranges(f["local_date"], [_paths.BLOCK_B, _paths.BLOCK_C, _paths.BLOCK_D])]
    fresh = fresh[fresh["direction"] != 0]
    fresh.to_csv(os.path.join(_paths.OUT, "trades_fresh_BCD.csv"), index=False, float_format="%.4f")
    with open(os.path.join(_paths.OUT, "verdict_opened.json"), "w") as fh:
        json.dump({"opened_at": datetime.now().isoformat(timespec="seconds"), "data": "NQ_4R_1000D.zip",
                   "last bar": str(f["exit_ts"].max())}, fh, indent=1)

    pd.set_option("display.width", 300)
    pd.set_option("display.max_columns", 30)
    cols = ["rule", "block", "trades", "mean R", "sd R", "t", "total R", "max DD R", "drift mean R",
            "fade mean R", "incompatibility threshold", "SE below reference", "verdict"]
    print(res[res["costs"] == "MNQ"][cols].round(3).to_string(index=False))


if __name__ == "__main__":
    main()
