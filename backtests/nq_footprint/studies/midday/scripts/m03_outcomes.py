"""
Step m03: outcomes of every candle closing 11:00-14:00, long AND short, for the 180 exit slots, normal and mirror.
Engine: lib/exits.py on the pseudo bars of the second grid (variant 2, delta 1, see m01).

    run:  python m03_outcomes.py disc|val|hold [delay=1] [slip=1]
    out:  M_WORK/outcomes_<period>[_d<delay>_s<slip>].npz   (cand = day row, k, side ; close_s ; pnl ; t_exit)
"""
import os
import sys
import time

import numpy as np
import pandas as pd

import _mpaths
import _paths
import exits as ex
from f05_outcomes import load_candles
from m01_engine_check import load_seconds, pseudo_bars, run_day

VARIANT = 2
DELTA = 1


def main():
    period = "disc"
    delay = 1
    slip = 1
    if len(sys.argv) > 1:
        period = sys.argv[1]
    for arg in sys.argv[2:]:
        key, val = arg.split("=")
        if key == "delay":
            delay = int(val)
        elif key == "slip":
            slip = int(val)
        else:
            raise ValueError(arg)
    t0 = time.time()
    cd = load_candles()
    mc = np.load(os.path.join(_mpaths.M_WORK, "midday_candles.npz"))
    days = pd.DatetimeIndex(cd["days_ns"].astype("datetime64[ns]"))
    rng = {"disc": _paths.DISCOVERY, "val": _paths.VALIDATION, "hold": _paths.HOLDOUT}[period]
    nxt, lst, row_of_day = load_seconds()
    d_all = mc["d"]
    k_all = mc["k"]
    keep = np.asarray((days[d_all] >= rng[0]) & (days[d_all] <= rng[1]))
    in_grid = np.array([int(cd["days_ns"][d]) in row_of_day for d in d_all])
    keep = keep & in_grid
    d_sel = d_all[keep]
    k_sel = k_all[keep]
    cand = np.empty((2 * len(d_sel), 3), dtype=np.int64)
    cand[0::2, 0] = d_sel
    cand[0::2, 1] = k_sel
    cand[0::2, 2] = 1
    cand[1::2, 0] = d_sel
    cand[1::2, 1] = k_sel
    cand[1::2, 2] = -1
    ex_rows = ex.exit_table()
    ex_tab = np.array([r[:5] for r in ex_rows], dtype=np.int64)
    pnl = np.full((len(cand), 2, len(ex_rows)), np.nan, dtype=np.float32)
    tex = np.zeros((len(cand), 2, len(ex_rows)), dtype=np.int32)
    for d in np.unique(cand[:, 0]):
        idx = np.flatnonzero(cand[:, 0] == d)
        day0 = int(cd["days_ns"][d])
        r = row_of_day[day0]
        ts, o, h, l = pseudo_bars(nxt[r], lst[r], day0, VARIANT, DELTA)
        p, t = run_day(cd, int(d), idx, cand, ts, o, h, l, ex_tab, slip=slip, delay=delay)
        pnl[idx] = p.astype(np.float32)
        tex[idx] = t.astype(np.int32)
    close_s = (18 * 60 + (cand[:, 1] + 1) * 2 - 24 * 60) * 60
    tag = period
    if delay != 1 or slip != 1:
        tag += "_d%d_s%d" % (delay, slip)
    np.savez(os.path.join(_mpaths.M_WORK, "outcomes_%s.npz" % tag), cand=cand, close_s=close_s, pnl=pnl, t_exit=tex,
             delay=delay, slip=slip, variant=VARIANT, delta=DELTA)
    print(period, "days", len(np.unique(cand[:, 0])), "| candidates", len(cand), "| nan share",
          round(float(np.isnan(pnl).mean()), 4), "| seconds", round(time.time() - t0), flush=True)


if __name__ == "__main__":
    main()
