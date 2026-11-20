"""
Step p02: every config of the grid on every day of discovery AND validation (the hold-out is NOT computed).

    run: python p02_grid.py ES 1      (asset, slippage in ticks ; 2 = stress test)
    out: data_cache/grid_<asset>_s<slip>.npz : pnl[sig, stop, tgt, day, mode] (ticks, net of slippage,
         gross of commission ; mode 0 = real trade, 1 = mirror), ntr[sig, stop, tgt, day], side1[sig, day], dates
"""
import sys
import time

import numpy as np
import pandas as pd

import _paths
from engine import grid
from grid_def import signals, stops, targets, times_ns


def main():
    asset = sys.argv[1]
    slip = int(sys.argv[2])
    days = pd.read_parquet(_paths.WORK + "/days_%s.parquet" % asset)
    keep = days["period"].isin(["disc", "val"]).values
    days = days[keep].reset_index(drop=True)
    win = np.load(_paths.WORK + "/win_%s.npz" % asset)
    sig, _ = signals()
    st, _, _ = stops(asset)
    tp, _, _ = targets(asset)
    w_ns, x_ns = times_ns()
    nd = len(days)
    pnl = np.zeros((sig.shape[0], st.shape[0], tp.shape[0], nd, 2), dtype=np.float32)
    ntr = np.zeros((sig.shape[0], st.shape[0], tp.shape[0], nd), dtype=np.int8)
    side1 = np.zeros((sig.shape[0], nd), dtype=np.int8)
    t0 = time.time()
    grid(win["t"], win["o"], win["h"], win["l"], win["c"],
         days["w0"].values.astype(np.int64), days["w1"].values.astype(np.int64),
         days["box_hi"].values.astype(np.int64), days["box_lo"].values.astype(np.int64),
         days["atr5"].values.astype(np.float64), days["atr20"].values.astype(np.float64),
         sig, st, tp, w_ns, x_ns, slip, pnl, ntr, side1)
    print(asset, "slip", slip, nd, "days", round(time.time() - t0), "s", flush=True)
    np.savez(_paths.WORK + "/grid_%s_s%d.npz" % (asset, slip), pnl=pnl, ntr=ntr, side1=side1,
             dates=days["date"].values.astype("U10"), period=days["period"].values.astype("U4"),
             small=days["small_box"].values, night=days["night"].values)


if __name__ == "__main__":
    main()
