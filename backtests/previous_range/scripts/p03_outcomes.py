"""
Step p03: PnL of every event for the 363 exit slots, normal and mirror (lib/engine.py).

    run:  python p03_outcomes.py <asset> disc|val|hold|all [slip=1]
    out:  data_cache/outcomes_<asset>_<period>[_s<slip>].npz
          ev = row of events_<asset>.parquet ; pnl[event, mode, slot] in ticks, net of costs
"""
import os
import sys
import time

import numpy as np
import pandas as pd

import _paths
from engine import exit_table, tables, window_outcomes
from markets import MARKETS
from p01_events import load_bars

PERIODS = {"disc": _paths.DISCOVERY, "val": _paths.VALIDATION, "hold": _paths.HOLDOUT,
           "all": (_paths.DISCOVERY[0], _paths.HOLDOUT[1])}


def run(asset, period, slip_mult=1):
    t0 = time.time()
    m = MARKETS[asset]
    slip = m.slip_ticks * slip_mult
    comm = m.commission_ticks
    ts, o, h, l, c = load_bars(asset)
    ev = pd.read_parquet(os.path.join(_paths.WORK, "events_%s.parquet" % asset))
    lo_d, hi_d = PERIODS[period]
    ev = ev[(ev["trade_date"] >= lo_d) & (ev["trade_date"] <= hi_d)]
    n_slots = len(exit_table())
    tp_tab, sl_tab = tables()
    pnl = np.full((len(ev), 2, n_slots), np.nan, dtype=np.float32)
    rows = ev.index.values
    pos = 0
    for inst, g in ev.groupby("inst", sort=True):
        w0 = int(g["e"].min())
        w1 = int(g["flat_idx"].max()) + 1
        out = np.full((len(g), 2, n_slots), np.nan)
        window_outcomes(o[w0:w1], h[w0:w1], l[w0:w1], w0, g["e"].values.astype(np.int64),
                        g["side"].values.astype(np.int64), g["E0"].values.astype(np.int64),
                        g["ref_hi"].values.astype(np.int64), g["ref_lo"].values.astype(np.int64),
                        g["struct_px"].values.astype(np.float64), g["D"].values.astype(np.float64),
                        g["flat_idx"].values.astype(np.int64), g["end60"].values.astype(np.int64),
                        g["end120"].values.astype(np.int64), tp_tab, sl_tab, slip, comm, out)
        idx = np.searchsorted(rows, g.index.values)
        pnl[idx] = out.astype(np.float32)
        pos += len(g)
    tag = "%s_%s" % (asset, period)
    if slip_mult != 1:
        tag += "_s%d" % slip_mult
    np.savez(os.path.join(_paths.WORK, "outcomes_%s.npz" % tag), ev=rows, pnl=pnl, slip=slip, comm=comm)
    print(tag, "events", len(ev), "| nan share", round(float(np.isnan(pnl).mean()), 3), "|",
          round(time.time() - t0), "s", flush=True)


def main():
    asset = sys.argv[1]
    period = sys.argv[2]
    slip_mult = 1
    for arg in sys.argv[3:]:
        key, val = arg.split("=")
        if key == "slip":
            slip_mult = int(val)
        else:
            raise ValueError(arg)
    run(asset, period, slip_mult)


if __name__ == "__main__":
    main()
