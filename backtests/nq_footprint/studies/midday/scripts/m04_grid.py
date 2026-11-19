"""
Step m04: grid of the midday study on DISCOVERY days, and the null test (preregistration_midday.json, 'statistics').

876 signals x 157 exits. One position at a time per config. Null: 2000 runs, each day a coin swaps the trades of
every config with their mirror trades (opposite side, same distances), seed 41.
Per chunk of signals: n, mean, sd, t, block means (4 blocks of days) of every config, and for each null run and
each cell: number of configs with t > 2 and best t.

    run:  python m04_grid.py [chunk_from chunk_to]
    out:  M_WORK/grid/chunk_XXXX.npz, results/signal_table.csv, results/exit_ids_kept.csv
"""
import os
import sys
import time

import numpy as np
import pandas as pd

import _mpaths
import _paths
import m_signals as ms
from f06_grid import exit_ids as make_exit_ids
from f06_grid import sequences, t_stat

CHUNK = 48
N_RUNS = 2000
SEED = 41
N_BLOCKS = 4
MIN_TRADES = 50
KEPT_FAMILIES = ["T1_fixe", "T2_atr", "T10_fixe_30min", "T10_atr_30min", "T3_bougie_R", "T4_poc_R",
                 "T7_trailing_bougie", "T9_temps"]
GRID_DIR = os.path.join(_mpaths.M_WORK, "grid")


def kept_exits():
    slots = pd.read_csv(os.path.join(_paths.OUT, "exit_slots.csv"), index_col="slot")
    ex_ids, slot_r = make_exit_ids(slots)
    keep = np.flatnonzero(ex_ids["family"].isin(KEPT_FAMILIES).values)
    ex_k = ex_ids.iloc[keep].reset_index(drop=True)
    ex_k.index.name = "exit_id"
    ex_k["exit_id_footprint"] = keep
    return ex_k, slot_r[keep]


def main():
    t0 = time.time()
    z = np.load(os.path.join(_mpaths.M_WORK, "outcomes_disc.npz"))
    cand = z["cand"]
    close_s = z["close_s"].astype(np.int64)
    pnl = z["pnl"]
    t_exit = z["t_exit"].astype(np.int64)
    ex_k, slot_r = kept_exits()
    days_used = np.unique(cand[:, 0])
    dd_of = {int(d): i for i, d in enumerate(days_used)}
    cand_dd = np.array([dd_of[int(d)] for d in cand[:, 0]], dtype=np.int64)
    n_days = len(days_used)
    cm = ms.CandMeasures(cand)
    table = ms.signal_table()
    cells = sorted(table["cell"].unique())
    cell_index = {c: i for i, c in enumerate(cells)}
    n_chunks = (len(table) + CHUNK - 1) // CHUNK
    c_from = 0
    c_to = n_chunks
    if len(sys.argv) > 2:
        c_from = int(sys.argv[1])
        c_to = min(int(sys.argv[2]), n_chunks)
    rng = np.random.default_rng(SEED)
    F = (rng.random((N_RUNS, n_days)) < 0.5).astype(np.float64)
    blocks = np.array_split(np.arange(n_days), N_BLOCKS)
    os.makedirs(GRID_DIR, exist_ok=True)
    if c_from == 0:
        table.to_csv(os.path.join(_mpaths.M_OUT, "signal_table.csv"))
        ex_k.to_csv(os.path.join(_mpaths.M_OUT, "exit_ids_kept.csv"))
    print("signals", len(table), "| exits", len(ex_k), "| chunks", c_from, "->", c_to, "| days", n_days,
          "| candidates", len(cand), flush=True)
    for ch in range(c_from, c_to):
        rows = table.iloc[ch * CHUNK:(ch + 1) * CHUNK]
        members = []
        offsets = [0]
        slot_map = np.zeros((len(rows), len(ex_k)), dtype=np.int64)
        for i, (_, row) in enumerate(rows.iterrows()):
            idx = np.flatnonzero(ms.mask(cm, row))
            members.append(idx)
            offsets.append(offsets[-1] + len(idx))
            slot_map[i] = slot_r[:, int(row["ri"])]
        members = np.concatenate(members).astype(np.int64)
        offsets = np.array(offsets, dtype=np.int64)
        out = np.zeros((len(rows), len(ex_k), n_days, 6), dtype=np.float32)
        sequences(offsets, members, cand_dd, close_s, pnl, t_exit, slot_map, n_days, out)
        n_cfg = len(rows) * len(ex_k)
        flat = out.reshape(n_cfg, n_days, 6).astype(np.float64)
        n = flat[:, :, 0].sum(axis=1)
        s = flat[:, :, 1].sum(axis=1)
        q = flat[:, :, 2].sum(axis=1)
        mean, sd, t = t_stat(n, s, q)
        bmean = np.zeros((n_cfg, N_BLOCKS), dtype=np.float32)
        for bi, blk in enumerate(blocks):
            with np.errstate(divide="ignore", invalid="ignore"):
                bmean[:, bi] = flat[:, blk, 1].sum(axis=1) / flat[:, blk, 0].sum(axis=1)
        diff = flat[:, :, 3:6] - flat[:, :, 0:3]
        nr = n[None, :] + F @ diff[:, :, 0].T
        sr = s[None, :] + F @ diff[:, :, 1].T
        qr = q[None, :] + F @ diff[:, :, 2].T
        _, _, tr = t_stat(nr, sr, qr)
        tr = np.where(nr >= MIN_TRADES, tr, -np.inf)
        cell_of_cfg = np.repeat([cell_index[c] for c in rows["cell"].values], len(ex_k))
        null_best = np.full((len(cells), N_RUNS), -np.inf)
        null_t2 = np.zeros((len(cells), N_RUNS))
        for ci in np.unique(cell_of_cfg):
            sel = cell_of_cfg == ci
            null_best[ci] = tr[:, sel].max(axis=1)
            null_t2[ci] = np.sum(tr[:, sel] > 2, axis=1)
        np.savez(os.path.join(GRID_DIR, "chunk_%04d.npz" % ch), sig=np.repeat(rows.index.values, len(ex_k)),
                 exit_id=np.tile(np.arange(len(ex_k)), len(rows)), n=n.astype(np.int32),
                 mean=mean.astype(np.float32), sd=sd.astype(np.float32), t=t.astype(np.float32), bmean=bmean,
                 null_best=null_best.astype(np.float32), null_t2=null_t2.astype(np.int32), cells=np.array(cells))
        del out, flat, diff, nr, sr, qr, tr
        print("chunk", ch, round(time.time() - t0), "s", flush=True)
    print("done", round(time.time() - t0), "s", flush=True)


if __name__ == "__main__":
    main()
