"""
Step m01: can the exits be simulated on the SECOND grid instead of the range bars ?

The range bars are not available in this workspace, the second grid of the spread study is.
Second grid (08:00:00 -> 16:00:00, one point per second): next[j] = open of the first range bar starting at
second j or later. It is exactly the fill price of an order sent at second j.
"Pseudo bars": one per second, open = high = low = next[j]. The exit engine of the footprint study (lib/exits.py)
runs on them unchanged. Entries, time exits and the flat are exact. Stops and targets are approximate: the price
inside a range bar (up to 4 ticks) and the bars opening in the same second are not seen.

Check: the 42 456 discovery candidates of the footprint study (POC in the wick), all 180 exits, both modes,
pseudo bars against the exact outcomes (outcomes_disc.npz, real bars).
Run: python m01_engine_check.py <variant 0|1|2> <delta 0|1>
Output: results/engine_check_v<variant>_d<delta>.csv (one line per exit slot) and a summary on screen.
"""
import os
import time

import sys

import numpy as np
import pandas as pd
from numba import njit

import _mpaths
import _paths
import exits as ex
import footprint as fp
from f05_outcomes import day_outcomes, load_candles

SEC = 1_000_000_000


def load_seconds():
    z = np.load(_mpaths.SECONDS_FILE)
    m = np.load(_mpaths.MINUTES_FILE)
    row_of_day = {int(d): i for i, d in enumerate(m["days"])}
    return z["next"], z["last"], row_of_day


@njit(cache=True)
def build_pseudo(nxt, lst, variant, delta):
    """Pseudo bars of one day from the second grid.
    variant 0: one bar per second, open = high = low = next[j].
    variant 1: two bars per second: the point bar (open = next[j]) and a transition bar (at j + 0.5 s) whose
               high / low cover next[j], the last bar open of the second and next[j + 1] (prices move tick by tick,
               so every price in between was traded).
    variant 2: variant 1 + the hidden part of a range bar of 4 ticks: an up move to an open p' means the bar closed
               at p' - delta with its low 4 ticks under ; a down move, its high 4 ticks above."""
    n = nxt.shape[0]
    if variant == 0:
        m = n
    else:
        m = 2 * n - 1
    t_half = np.empty(m, dtype=np.int64)
    o = np.empty(m, dtype=np.int64)
    h = np.empty(m, dtype=np.int64)
    l = np.empty(m, dtype=np.int64)
    for j in range(n):
        if variant == 0:
            i = j
        else:
            i = 2 * j
        t_half[i] = 2 * j
        o[i] = nxt[j]
        h[i] = nxt[j]
        l[i] = nxt[j]
        if variant == 0 or j == n - 1:
            continue
        i2 = i + 1
        t_half[i2] = 2 * j + 1
        a = nxt[j]
        b = nxt[j + 1]
        hi = max(a, b)
        lo = min(a, b)
        if lst[j + 1] != lst[j]:
            if lst[j + 1] > hi:
                hi = lst[j + 1]
            if lst[j + 1] < lo:
                lo = lst[j + 1]
        if variant == 2:
            if b > a:
                if b - delta - 4 < lo:
                    lo = b - delta - 4
            elif b < a:
                if b + delta + 4 > hi:
                    hi = b + delta + 4
        o[i2] = a
        h[i2] = hi
        l[i2] = lo
    return t_half, o, h, l


def pseudo_bars(nxt_row, lst_row, day0, variant=2, delta=1):
    t_half, o, h, l = build_pseudo(nxt_row.astype(np.int64), lst_row.astype(np.int64), variant, delta)
    ts = day0 + 8 * 3600 * SEC + t_half * (SEC // 2)
    return ts, o, h, l


def run_day(cd, d, cand_idx, cand, ts, o, h, l, ex_tab, slip=1, tt=1, delay=1):
    cols = fp.feature_columns()
    nf = fp.N_ROW_FEAT
    ff = int(cd["feat_first"])
    day0 = int(cd["days_ns"][d])
    close_ns = day0 - 6 * 3600 * SEC + (np.arange(cd["base"].shape[1]) + 1) * 120 * SEC
    base = cd["base"][d]
    c_lo = np.where(np.isfinite(base[:, 3]), base[:, 3], -1e9).astype(np.int64)
    c_hi = np.where(np.isfinite(base[:, 2]), base[:, 2], 1e9).astype(np.int64)
    ks = cand[cand_idx, 1]
    fi = ks - ff
    poc_lo = np.stack([cd["feat"][d, fi, ri * nf + cols.index("poc_lo")] for ri in range(2)], axis=1)
    poc_hi = np.stack([cd["feat"][d, fi, ri * nf + cols.index("poc_hi")] for ri in range(2)], axis=1)
    poc_lo = np.nan_to_num(poc_lo, nan=0).astype(np.int64)
    poc_hi = np.nan_to_num(poc_hi, nan=0).astype(np.int64)
    atr = cd["atr"][d, ks]
    atr = np.where(np.isfinite(atr), atr, 40.0)
    flat_ns = day0 + int(cd["flat_min"][d]) * 60 * SEC
    sub_p = np.full((len(cand_idx), 2, ex_tab.shape[0]), np.nan, dtype=np.float64)
    sub_t = np.zeros((len(cand_idx), 2, ex_tab.shape[0]), dtype=np.int64)
    day_outcomes(ks.astype(np.int64), cand[cand_idx, 2].astype(np.int64), atr.astype(np.float64), c_lo, c_hi, poc_lo,
                 poc_hi, close_ns.astype(np.int64), ts, o, h, l, day0, flat_ns, delay * SEC, slip, tt, ex_tab,
                 sub_p, sub_t)
    return sub_p, sub_t


def main():
    t0 = time.time()
    cd = load_candles()
    z = np.load(os.path.join(_paths.WORK, "outcomes_disc.npz"))
    cand = z["cand"]
    exact = z["pnl"].astype(np.float64)
    nxt, lst, row_of_day = load_seconds()
    variant = 2
    delta = 1
    if len(sys.argv) > 2:
        variant = int(sys.argv[1])
        delta = int(sys.argv[2])
    ex_rows = ex.exit_table()
    ex_tab = np.array([r[:5] for r in ex_rows], dtype=np.int64)
    approx = np.full(exact.shape, np.nan)
    unit_gap = []
    missing_days = 0
    for d in np.unique(cand[:, 0]):
        day0 = int(cd["days_ns"][d])
        if day0 not in row_of_day:
            missing_days += 1
            continue
        idx = np.flatnonzero(cand[:, 0] == d)
        ts, o, h, l = pseudo_bars(nxt[row_of_day[day0]], lst[row_of_day[day0]], day0, variant, delta)
        p, _ = run_day(cd, int(d), idx, cand, ts, o, h, l, ex_tab)
        approx[idx] = p
        # units: candle close against the next open 1 s after the close (same adjusted ticks ?)
        k = cand[idx, 1]
        j = ((day0 - 6 * 3600 * SEC + (k + 1) * 120 * SEC + SEC) - (day0 + 8 * 3600 * SEC)) // SEC
        unit_gap.append(nxt[row_of_day[day0], j] - cd["base"][d, k, 4])
    unit_gap = np.concatenate(unit_gap)
    print("days without second grid:", missing_days, "| next open - candle close (ticks): median",
          float(np.median(unit_gap)), "| share |gap| <= 2 ticks", round(float(np.mean(np.abs(unit_gap) <= 2)), 4),
          flush=True)
    rows = []
    for q, r in enumerate(ex_rows):
        for mode in range(2):
            a = exact[:, mode, q]
            b = approx[:, mode, q]
            ok = np.isfinite(a) & np.isfinite(b)
            rows.append({"slot": q, "label": r[5], "family": r[8], "mode": mode, "n": int(ok.sum()),
                         "identical": float(np.mean(np.abs(a[ok] - b[ok]) < 1e-6)),
                         "mean_exact": float(a[ok].mean()), "mean_seconds": float(b[ok].mean()),
                         "mean_diff": float((b[ok] - a[ok]).mean()),
                         "mean_abs_diff": float(np.abs(b[ok] - a[ok]).mean()),
                         "corr": float(np.corrcoef(a[ok], b[ok])[0, 1])})
    res = pd.DataFrame(rows)
    res.insert(0, "variant", "v%d_delta%d" % (variant, delta))
    res.to_csv(os.path.join(_mpaths.M_OUT, "engine_check_v%d_d%d.csv" % (variant, delta)), index=False, float_format="%.4f")
    fam = res[res["mode"] == 0].groupby("family").agg(identical=("identical", "mean"),
                                                       mean_diff=("mean_diff", "mean"),
                                                       mean_abs_diff=("mean_abs_diff", "mean"), corr=("corr", "mean"),
                                                       worst_mean_diff=("mean_diff", lambda x: x.abs().max()))
    pd.set_option("display.width", 200)
    print(fam.round(3).to_string())
    print("all slots, original side: identical %.3f | mean diff %.3f pts | mean |diff| %.3f pts | worst slot mean diff %.3f"
          % (res[res["mode"] == 0]["identical"].mean(), res[res["mode"] == 0]["mean_diff"].mean(),
             res[res["mode"] == 0]["mean_abs_diff"].mean(), res[res["mode"] == 0]["mean_diff"].abs().max()))
    print("seconds", round(time.time() - t0))


if __name__ == "__main__":
    main()
