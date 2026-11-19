"""
Step f03: NQ days and 2 min candles with their rebuilt footprint (method chosen in f02).

Days: Globex trade dates of the NQ file from 2024-02-26 to 2026-11-18, weekdays, not NYSE holidays,
      bars before 08:00 and after the flat, no gap > 60 min between bars from 08:00 to the flat.
      Half days: signals until 12:55, flat 13:10.
Candles: every 2 min from 18:00 (evening before) to 15:58 (start time), so the ATR and the volume averages run
         through the night. Footprint features only for candles closing from 07:20 to 15:56.
ATR = mean of the last 14 true ranges (non-empty candles, signal candle included), in ticks.

Output: data_cache/nq_days.csv, data_cache/nq_candles.npz
    run:  python f03_footprints.py            (method from results/reconstruction_choice.json)
          python f03_footprints.py M1         (other method, for the robustness step; file nq_candles_M1.npz)
"""
import json
import os
import sys
import time

import numpy as np
import pandas as pd
import pyarrow.parquet as pq

import _paths
import footprint as fp

N_CANDLES = 660                  # 18:00 -> 15:58 (start times)
FEAT_FIRST = (13 * 60 + 18) // 2   # candle index of start 07:18 (minutes since 18:00 / 2)
FEAT_LAST = (21 * 60 + 54) // 2    # candle index of start 15:54
METHOD_CODE = {"M1_uniforme": 0, "M2_chemin": 1, "M3_chemin_sens": 2, "M1": 0, "M2": 1, "M3": 2}
EARLY = ["2024-07-03", "2024-11-29", "2024-12-24", "2025-07-03", "2025-11-28", "2025-12-24", "2026-11-27",
         "2026-12-24"]


def read(col):
    return pq.read_table(_paths.NQ_BARS, columns=[col]).column(col).to_numpy()


def build_days(ts):
    import config
    sec = fp.SEC
    day = 86400 * sec
    td = np.unique(((ts[::100] + 6 * 3600 * sec) // day) * day)
    dd = pd.DatetimeIndex(td.astype("datetime64[ns]"))
    ok = (dd >= _paths.DISCOVERY[0]) & (dd <= _paths.HOLDOUT[1]) & (dd.dayofweek < 5)
    ok = ok & (~dd.isin(pd.to_datetime(config.NYSE_HOLIDAYS)))
    dd = dd[np.asarray(ok)]
    rows = []
    for d in dd:
        d_ns = d.value
        early = d.strftime("%Y-%m-%d") in EARLY
        if early:
            flat_min = 13 * 60 + 10
        else:
            flat_min = 15 * 60 + 55
        t8 = d_ns + 8 * 3600 * sec
        tf = d_ns + flat_min * 60 * sec
        i0 = int(np.searchsorted(ts, d_ns - 6 * 3600 * sec))
        i8 = int(np.searchsorted(ts, t8, side="right")) - 1
        jf = int(np.searchsorted(ts, tf, side="right"))
        before_8 = i8 >= i0
        after_flat = jf < len(ts) and ts[jf - 1] >= tf - 60 * sec
        seg = ts[max(i8, i0):jf]
        if len(seg) >= 2:
            gap = float(max(np.max(np.diff(seg)), tf - seg[-1])) / (60 * sec)
        else:
            gap = 1e9
        rows.append({"trade_date": d.strftime("%Y-%m-%d"), "day_ns": d_ns, "early_close": early,
                     "flat_min": flat_min, "max_gap_min": round(gap, 2),
                     "kept": bool(before_8 and after_flat and gap <= 60)})
    return pd.DataFrame(rows)


def main():
    choice = json.load(open(os.path.join(_paths.OUT, "reconstruction_choice.json")))["chosen_method"]
    suffix = ""
    if len(sys.argv) > 1:
        choice = sys.argv[1]
        suffix = "_" + sys.argv[1]
    method = METHOD_CODE[choice]
    t0 = time.time()
    ts = read("ts").astype(np.int64)
    days = build_days(ts)
    if suffix == "":
        days.to_csv(_paths.DAYS_FILE, index=False)
    days = days[days["kept"]].reset_index(drop=True)
    print("days kept", len(days), "| method", choice, flush=True)
    o = read("o")
    h = read("h")
    l = read("l")
    c = read("c")
    bv = read("bv")
    av = read("av")
    n_d = len(days)
    starts = (days["day_ns"].values[:, None] - 6 * 3600 * fp.SEC) + np.arange(N_CANDLES)[None, :] * 2 * fp.MIN
    flat_starts = starts.ravel()
    base = np.zeros((len(flat_starts), 8))
    mask = np.zeros(len(flat_starts), dtype=np.bool_)
    fp.candle_block(ts, o, h, l, c, bv, av, flat_starts, method, mask, base, np.zeros((1, 2 * fp.N_ROW_FEAT)))
    base = base.reshape(n_d, N_CANDLES, 8)
    print("bases", round(time.time() - t0), "s", flush=True)
    feat_starts = starts[:, FEAT_FIRST:FEAT_LAST + 1].ravel()
    n_f = FEAT_LAST - FEAT_FIRST + 1
    feat = np.zeros((len(feat_starts), 2 * fp.N_ROW_FEAT))
    base_f = np.zeros((len(feat_starts), 8))
    fp.candle_block(ts, o, h, l, c, bv, av, feat_starts, method, np.ones(len(feat_starts), dtype=np.bool_), base_f, feat)
    feat = feat.reshape(n_d, n_f, 2 * fp.N_ROW_FEAT).astype(np.float32)
    print("features", round(time.time() - t0), "s", flush=True)
    del o, h, l, c, bv, av, ts

    # ATR (14 non-empty candles) and volume mean of the 20 previous non-empty candles
    atr = np.full((n_d, N_CANDLES), np.nan)
    volm = np.full((n_d, N_CANDLES), np.nan)
    for d in range(n_d):
        trs = []
        vols = []
        prev_c = np.nan
        for k in range(N_CANDLES):
            O, H, L, C, V = base[d, k, 1], base[d, k, 2], base[d, k, 3], base[d, k, 4], base[d, k, 5]
            if not np.isfinite(V):
                continue
            if len(vols) >= 20:
                volm[d, k] = float(np.mean(vols[-20:]))
            if np.isfinite(prev_c):
                tr = max(H, prev_c) - min(L, prev_c)
            else:
                tr = H - L
            trs.append(tr)
            vols.append(V)
            if len(trs) >= 14:
                atr[d, k] = float(np.mean(trs[-14:]))
            prev_c = C
    # value area volume mean of the 20 previous feature candles, per row size and VA %
    cols = fp.feature_columns()
    va_mean = np.full((n_d, n_f, 2, 4), np.nan, dtype=np.float32)
    for ri in range(2):
        for vi, v in enumerate([50, 60, 70, 80]):
            x = feat[:, :, ri * fp.N_ROW_FEAT + cols.index("va%d_vol" % v)].astype(np.float64)
            for d in range(n_d):
                s = pd.Series(x[d])
                va_mean[d, :, ri, vi] = s.shift(1).rolling(20, min_periods=20).mean().values
    out = os.path.join(_paths.WORK, "nq_candles%s.npz" % suffix)
    np.savez(out, days_ns=days["day_ns"].values, early=days["early_close"].values, flat_min=days["flat_min"].values,
             base=base, feat=feat, atr=atr, volm=volm, va_mean=va_mean, feat_first=FEAT_FIRST, method=choice)
    print("saved", out, "days", n_d, "seconds", round(time.time() - t0), flush=True)


if __name__ == "__main__":
    main()
