"""
Step e04: validation (2025-08-26 -> 2026-06-23) of the settings frozen on the discovery.

Cells read: discovery_cells.csv rows with 'to validation' set (top 3, info) + amendment 2 of the
pre-registration (the 3 ES V7 cells with null p < 0.01, info). No cell passed Benjamini-Hochberg, so
every verdict here is INFORMATION ONLY. The hold-out is not touched.

Reference: filters V1 V2 V5 V6 -> V0 (same market, mode, candle, exit, side);
           entries V0 V3 V4 V7 -> drift (same side at the same time on every day the trigger fired).
Output: results/nq_es/validation_info.csv
"""
import os

import numpy as np
import pandas as pd

import _paths
import core

AMENDMENT_2 = [("ES", "V7_depart_fort_Y", "1.0", "suivre", "short"),
               ("ES", "V7_depart_fort_Y", "1.5", "suivre", "short"),
               ("ES", "V7_depart_fort_Y", "1.0", "suivre", "long")]
FILTERS = ["V1_confirme", "V2_non_confirme", "V5_cassure_avec_force", "V6_cassure_contre_force"]


def stats(x):
    x = x[np.isfinite(x)]
    n = len(x)
    if n < 2:
        return n, np.nan, np.nan
    sd = x.std(ddof=1)
    return n, float(x.mean()), float(x.mean() / sd * np.sqrt(n))


def max_drawdown(x):
    x = x[np.isfinite(x)]
    if len(x) == 0:
        return np.nan
    equity = np.cumsum(x)
    peak = np.maximum.accumulate(np.concatenate([[0.0], equity]))[1:]
    return float(np.min(equity - peak))


def side_values(r, rm, d, sign):
    trades = np.where(d == sign, r, np.nan)
    drift = np.where(d == sign, r, np.where(d == -sign, rm, np.nan))
    return trades, drift


def verdict(n, mean, t, ref):
    if n < 2:
        return "pas assez de trades"
    beats = np.isfinite(ref) and mean > ref
    if mean > 0 and t > 2 and beats:
        return "CONFIRME (info)"
    if mean > 0 and t > 1 and beats:
        return "A SURVEILLER (info)"
    return "REJETE (info)"


def main():
    z = np.load(os.path.join(_paths.WORK, "grid.npz"))
    r = z["r"]
    rm = z["r_mirror"]
    direction = z["direction"]
    groups = pd.read_csv(os.path.join(_paths.WORK, "groups.csv"))
    days = pd.DatetimeIndex(z["days"].astype("datetime64[ns]"))
    val = np.asarray((days >= _paths.VALIDATION[0]) & (days <= _paths.VALIDATION[1]))
    cells = pd.read_csv(os.path.join(_paths.OUT, "discovery_cells.csv"), dtype={"k": str})
    cells["k"] = cells["k"].fillna("-")
    chosen = cells["to validation"].fillna("") != ""
    for key in AMENDMENT_2:
        hit = (cells["market"] == key[0]) & (cells["variant"] == key[1]) & (cells["k"] == key[2]) \
            & (cells["mode"] == key[3]) & (cells["side"] == key[4])
        cells.loc[hit, "to validation"] = "info (amendement 2)"
        chosen = chosen | hit
    rows = []
    for _, c in cells[chosen].iterrows():
        g = int(c["group"])
        e = int(c["exit"])
        sign = 1
        if c["side"] == "short":
            sign = -1
        d = direction[g, val]
        trades, drift = side_values(r[g, e, val], rm[g, e, val], d, sign)
        n, mean, t = stats(trades)
        if c["variant"] in FILTERS:
            gr = groups[(groups["market"] == c["market"]) & (groups["variant"] == "V0_base")
                        & (groups["tf"] == int(c["tf"])) & (groups["mode"] == c["mode"])].index[0]
            ref_trades, _ = side_values(r[gr, e, val], rm[gr, e, val], direction[gr, val], sign)
            ref_name = "V0 same setting"
            ref = stats(ref_trades)[1]
        else:
            ref_name = "derive"
            ref = stats(drift)[1]
        rows.append({"why": c["to validation"], "market": c["market"], "variant": c["variant"], "k": c["k"],
                     "mode": c["mode"], "side": c["side"],
                     "setting": str(int(c["tf"])) + "min|" + c["stop"] + "|tp" + str(c["target"]) + "|flat_" + c["flat"],
                     "discovery trades": int(c["trades"]), "discovery mean R": c["mean R"], "discovery t": c["t"],
                     "validation trades": n, "validation mean R": mean, "validation t": t,
                     "validation total R": float(np.nansum(trades)), "validation max DD R": max_drawdown(trades),
                     "reference": ref_name, "reference mean R": ref, "verdict": verdict(n, mean, t, ref)})
    res = pd.DataFrame(rows)
    res.to_csv(os.path.join(_paths.OUT, "validation_info.csv"), index=False, float_format="%.4f")
    pd.set_option("display.width", 300)
    pd.set_option("display.max_columns", 30)
    print(res.round(3).to_string(index=False))


if __name__ == "__main__":
    main()
