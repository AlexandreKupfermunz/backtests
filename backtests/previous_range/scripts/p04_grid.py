"""
Step p04: grid of the "previous range" study on DISCOVERY days, and the null test.

Per cell (asset x session): 54 signals x 363 exit slots (351 possible). One trade per open at most.
Null: 2000 runs (seed 53). In each run, for each open, a coin replaces the trades of every config by their
mirror trades (opposite side, same distances).

    run:  python p04_grid.py NQ ES GC BTC
    out:  data_cache/grid/grid_<asset>_<session>.npz, results/signal_table.csv, results/exit_slots.csv
"""
import os
import sys
import time

import numpy as np
import pandas as pd

import _paths
import signals as sg
from engine import exit_table

N_RUNS = 2000
SEED = 53
N_BLOCKS = 4
MIN_TRADES = 50
GRID_DIR = os.path.join(_paths.WORK, "grid")


def t_stat(n, s, q):
    with np.errstate(divide="ignore", invalid="ignore"):
        mean = s / n
        var = (q - n * mean * mean) / (n - 1)
        sd = np.sqrt(np.maximum(var, 1e-12))
        t = mean / sd * np.sqrt(n)
    t = np.where(n >= 2, t, np.nan)
    return mean, sd, t


def load_disc(asset):
    ev = pd.read_parquet(os.path.join(_paths.WORK, "events_%s.parquet" % asset))
    z = np.load(os.path.join(_paths.WORK, "outcomes_%s_disc.npz" % asset))
    ev = ev.loc[z["ev"]].reset_index()
    return ev, z["pnl"]


def main():
    t0 = time.time()
    os.makedirs(GRID_DIR, exist_ok=True)
    table = sg.signal_table()
    table.to_csv(os.path.join(_paths.OUT, "signal_table.csv"))
    pd.DataFrame(exit_table(), columns=["slot", "tp_i", "sl_i", "time_i", "label", "tp", "sl", "time",
                                        "possible"]).to_csv(os.path.join(_paths.OUT, "exit_slots.csv"), index=False)
    for asset in sys.argv[1:]:
        ev, pnl = load_disc(asset)
        for session in sg.SESSIONS:
            sigs = table[(table["asset"] == asset) & (table["session"] == session)]
            ev_s = ev[ev["session"] == session]
            inst = np.unique(ev_s["inst"].values)
            inst_pos = {int(v): k for k, v in enumerate(inst)}
            rng = np.random.default_rng(SEED + 1000 * sg.SEARCH_ASSETS.index(asset) + 10 * sg.SESSIONS.index(session))
            F = (rng.random((N_RUNS, len(inst))) < 0.5).astype(np.float64)
            blocks = np.array_split(np.arange(len(inst)), N_BLOCKS)
            block_of = np.zeros(len(inst), dtype=np.int64)
            for bi, blk in enumerate(blocks):
                block_of[blk] = bi
            n_slots = pnl.shape[2]
            res = {k: [] for k in ["n", "mean", "sd", "t", "bmean"]}
            null_t2 = np.zeros(N_RUNS)
            null_best = np.full(N_RUNS, -np.inf)
            for sig, row in sigs.iterrows():
                mem = sg.members(ev, row)
                p0 = pnl[mem, 0, :].astype(np.float64)
                p1 = pnl[mem, 1, :].astype(np.float64)
                valid = np.isfinite(p0)
                p0 = np.where(valid, p0, 0.0)
                p1 = np.where(valid, p1, 0.0)
                n = valid.sum(axis=0).astype(np.float64)
                s = p0.sum(axis=0)
                q = (p0 * p0).sum(axis=0)
                mean, sd, t = t_stat(n, s, q)
                cols = np.array([inst_pos[int(v)] for v in ev["inst"].values[mem]], dtype=np.int64)
                bmean = np.full((n_slots, N_BLOCKS), np.nan)
                for bi in range(N_BLOCKS):
                    sel = block_of[cols] == bi
                    with np.errstate(divide="ignore", invalid="ignore"):
                        bmean[:, bi] = p0[sel].sum(axis=0) / valid[sel].sum(axis=0)
                Fm = F[:, cols]
                sr = s[None, :] + Fm @ (p1 - p0)
                qr = q[None, :] + Fm @ (p1 * p1 - p0 * p0)
                _, _, tr = t_stat(np.broadcast_to(n, sr.shape), sr, qr)
                tr = np.where(n[None, :] >= MIN_TRADES, tr, -np.inf)
                null_t2 += np.sum(tr > 2, axis=1)
                null_best = np.maximum(null_best, tr.max(axis=1))
                res["n"].append(n)
                res["mean"].append(mean)
                res["sd"].append(sd)
                res["t"].append(t)
                res["bmean"].append(bmean)
            np.savez(os.path.join(GRID_DIR, "grid_%s_%s.npz" % (asset, session)), sig=sigs.index.values,
                     n=np.array(res["n"]), mean=np.array(res["mean"]), sd=np.array(res["sd"]), t=np.array(res["t"]),
                     bmean=np.array(res["bmean"]), null_t2=null_t2, null_best=null_best, n_opens=len(inst))
            print(asset, session, "| opens", len(inst), "| events", len(ev_s), "|", round(time.time() - t0), "s",
                  flush=True)


if __name__ == "__main__":
    main()
