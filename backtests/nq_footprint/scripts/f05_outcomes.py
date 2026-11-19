"""
Step f05: outcome of every exit slot for every CANDIDATE candle, original and mirror (lib/exits.py).

Candidate = (candle, side) with the POC row in the signal wick for rows of 1 tick OR 4 ticks
            (lower wick -> long candidate, upper wick -> short candidate), candle closing in 08:00-15:50
            (half days: until 12:55). Every signal config is a subset of these candidates.
Days: discovery and validation only by default (the hold-out is never computed here).

Run on the Mac (needs the NQ bars):   python f05_outcomes.py disc|val|hold [delay=1] [slip=1] [method=M1|M3] [all=1]
                                      [touch=1] (target filled when touched, instead of passed by 1 tick)
    all=1 : EVERY candle of the windows, both sides (for the reference "enter at every candle")
Output: data_cache/outcomes_<period>[_d<delay>_s<slip>][_<method>][_all].npz
"""
import os
import sys
import time

import numpy as np
import pandas as pd
import pyarrow.parquet as pq
from numba import njit

import _paths
import exits as ex
import footprint as fp

SEC = 1_000_000_000
WIN_START_MIN = 8 * 60
WIN_END_MIN = 15 * 60 + 50
EARLY_LAST_MIN = 12 * 60 + 55


def load_candles(suffix=""):
    z = np.load(os.path.join(_paths.WORK, "nq_candles%s.npz" % suffix))
    return {k: z[k] for k in z.files}


def candidates(cd, rows_days, all_candles=False):
    """Candidate list: (day row, candle index k, side) with the POC in the signal wick (row 1 or 4 ticks).
    all_candles=True: every candle of the windows, both sides."""
    cols = fp.feature_columns()
    nf = fp.N_ROW_FEAT
    ff = int(cd["feat_first"])
    out = []
    for d in rows_days:
        early = bool(cd["early"][d])
        feat = cd["feat"][d]
        base = cd["base"][d]
        for f in range(feat.shape[0]):
            k = ff + f
            close_min = 18 * 60 + (k + 1) * 2 - 24 * 60          # minutes after midnight of the trade date
            if close_min < WIN_START_MIN or close_min >= WIN_END_MIN:
                continue
            if early and close_min > EARLY_LAST_MIN:
                continue
            O, H, L, C = base[k, 1], base[k, 2], base[k, 3], base[k, 4]
            if not np.isfinite(O):
                continue
            body_lo = min(O, C)
            body_hi = max(O, C)
            is_long = False
            is_short = False
            for ri in range(2):
                plo = feat[f, ri * nf + cols.index("poc_lo")]
                phi = feat[f, ri * nf + cols.index("poc_hi")]
                if not np.isfinite(plo):
                    continue
                if phi < body_lo:
                    is_long = True
                if plo > body_hi:
                    is_short = True
            if all_candles:
                is_long = True
                is_short = True
            if is_long:
                out.append((d, k, 1))
            if is_short:
                out.append((d, k, -1))
    return np.array(out, dtype=np.int64).reshape(-1, 3)


@njit(cache=True)
def day_outcomes(cand_k, cand_side, cand_atr, cand_lo, cand_hi, cand_poc_lo, cand_poc_hi, close_ns, ts, o, h, l,
                 day0, flat_ns, delay_ns, slip, tt, ex_tab, out_pnl, out_t):
    lo_t = ex.build_sparse(l, True)
    hi_t = ex.build_sparse(h, False)
    n = ts.shape[0]
    flat_i = np.searchsorted(ts, flat_ns + delay_ns)
    if flat_i >= n:
        flat_i = n - 1
    cand_close_bar = np.searchsorted(ts, close_ns + delay_ns)
    for k in range(cand_close_bar.shape[0]):
        if cand_close_bar[k] > flat_i:
            cand_close_bar[k] = flat_i
    for q in range(cand_k.shape[0]):
        k0 = cand_k[q]
        e = cand_close_bar[k0]
        if e >= flat_i:
            for mode in range(2):
                for s in range(ex_tab.shape[0]):
                    out_pnl[q, mode, s] = np.nan
                    out_t[q, mode, s] = 0
            continue
        side = cand_side[q]
        ex.candidate_outcomes(side, -side, e, flat_i, k0, cand_atr[q], cand_lo[k0], cand_hi[k0], cand_poc_lo[q],
                              cand_poc_hi[q], cand_close_bar, cand_lo, cand_hi, ex_tab, o, h, l, lo_t, hi_t, ts, day0,
                              slip, tt, out_pnl[q], out_t[q])


def main():
    period = "disc"
    delay = 1
    slip = 1
    method_suffix = ""
    all_candles = False
    tt = 1
    if len(sys.argv) > 1:
        period = sys.argv[1]
    for arg in sys.argv[2:]:
        key, val = arg.split("=")
        if key == "delay":
            delay = int(val)
        elif key == "slip":
            slip = int(val)
        elif key == "method":
            method_suffix = "_" + val
        elif key == "all":
            all_candles = val == "1"
        elif key == "touch":
            if val == "1":
                tt = 0
        else:
            raise ValueError(arg)
    t0 = time.time()
    cd = load_candles(method_suffix)
    days = pd.DatetimeIndex(cd["days_ns"].astype("datetime64[ns]"))
    rng = {"disc": _paths.DISCOVERY, "val": _paths.VALIDATION, "hold": _paths.HOLDOUT}[period]
    rows_days = np.flatnonzero(np.asarray((days >= rng[0]) & (days <= rng[1])))
    cand = candidates(cd, rows_days, all_candles)
    print(period, "days", len(rows_days), "candidates", len(cand), flush=True)
    ex_rows = ex.exit_table()
    ex_tab = np.array([r[:5] for r in ex_rows], dtype=np.int64)
    pd.DataFrame(ex_rows, columns=["type", "a", "b", "c", "cap", "label", "i1", "i2", "family"]).to_csv(
        os.path.join(_paths.OUT, "exit_slots.csv"), index_label="slot")
    ts = pq.read_table(_paths.NQ_BARS, columns=["ts"]).column("ts").to_numpy()
    o = pq.read_table(_paths.NQ_BARS, columns=["o"]).column("o").to_numpy().astype(np.int64)
    h = pq.read_table(_paths.NQ_BARS, columns=["h"]).column("h").to_numpy().astype(np.int64)
    l = pq.read_table(_paths.NQ_BARS, columns=["l"]).column("l").to_numpy().astype(np.int64)
    cols = fp.feature_columns()
    nf = fp.N_ROW_FEAT
    ff = int(cd["feat_first"])
    n_c = len(cand)
    pnl = np.full((n_c, 2, len(ex_rows)), np.nan, dtype=np.float32)
    tex = np.zeros((n_c, 2, len(ex_rows)), dtype=np.int32)
    for d in np.unique(cand[:, 0]):
        idx = np.flatnonzero(cand[:, 0] == d)
        day0 = int(cd["days_ns"][d])
        a = int(np.searchsorted(ts, day0 + 8 * 3600 * SEC - 60 * SEC))
        b = int(np.searchsorted(ts, day0 + 16 * 3600 * SEC + 300 * SEC))
        close_ns = day0 - 6 * 3600 * SEC + (np.arange(cd["base"].shape[1]) + 1) * 120 * SEC
        base = cd["base"][d]
        c_lo = np.where(np.isfinite(base[:, 3]), base[:, 3], -1e9).astype(np.int64)
        c_hi = np.where(np.isfinite(base[:, 2]), base[:, 2], 1e9).astype(np.int64)
        ks = cand[idx, 1]
        fi = ks - ff
        poc_lo = np.stack([cd["feat"][d, fi, ri * nf + cols.index("poc_lo")] for ri in range(2)], axis=1)
        poc_hi = np.stack([cd["feat"][d, fi, ri * nf + cols.index("poc_hi")] for ri in range(2)], axis=1)
        poc_lo = np.nan_to_num(poc_lo, nan=0).astype(np.int64)
        poc_hi = np.nan_to_num(poc_hi, nan=0).astype(np.int64)
        atr = cd["atr"][d, ks]
        atr = np.where(np.isfinite(atr), atr, 40.0)
        flat_ns = day0 + int(cd["flat_min"][d]) * 60 * SEC
        sub_p = np.full((len(idx), 2, len(ex_rows)), np.nan, dtype=np.float64)
        sub_t = np.zeros((len(idx), 2, len(ex_rows)), dtype=np.int64)
        day_outcomes(ks.astype(np.int64), cand[idx, 2].astype(np.int64), atr.astype(np.float64), c_lo, c_hi, poc_lo,
                     poc_hi, close_ns.astype(np.int64), ts[a:b], o[a:b], h[a:b], l[a:b], day0, flat_ns,
                     delay * SEC, slip, tt, ex_tab, sub_p, sub_t)
        pnl[idx] = sub_p.astype(np.float32)
        tex[idx] = sub_t.astype(np.int32)
    tag = period
    if delay != 1 or slip != 1:
        tag += "_d%d_s%d" % (delay, slip)
    if tt != 1:
        tag += "_touch"
    tag += method_suffix
    if all_candles:
        tag += "_all"
    close_s = (18 * 60 + (cand[:, 1] + 1) * 2 - 24 * 60) * 60
    np.savez(os.path.join(_paths.WORK, "outcomes_%s.npz" % tag), cand=cand, close_s=close_s, pnl=pnl, t_exit=tex,
             delay=delay, slip=slip, trade_through=tt)
    print("saved outcomes_%s.npz" % tag, "seconds", round(time.time() - t0), "| nan share", float(np.isnan(pnl).mean()),
          flush=True)


if __name__ == "__main__":
    main()
