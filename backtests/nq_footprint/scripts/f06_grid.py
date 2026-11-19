"""
Step f06: grid of 8 672 signals x 174 exits on DISCOVERY days, and the null test (pre-registration 'statistics').

The outcomes of every candidate and exit slot come from f05 (original and mirror). Here, for each config,
the trades are taken in time order, one position at a time: a signal is taken only if its candle closes
after the exit of the previous trade (same day). Per config and day: trades, sum, sum of squares, for the
original sequence and for the mirror sequence (null test: a coin per day takes the mirror sequence).

Run:  python f06_grid.py                 all chunks
      python f06_grid.py 0 40            chunks 0 .. 39 only (the Mac shell stops after 3 minutes)
Outputs: data_cache/grid/chunk_<i>.npz   (merged by f07)
"""
import os
import sys
import time

import numpy as np
import pandas as pd
from numba import njit, prange

import _paths
import fp_signals as sg
from f05_outcomes import load_candles

N_RUNS = 2000
SEED = 29
MIN_TRADES = 50
N_BLOCKS = 4
CHUNK = 48
GRID_DIR = os.path.join(_paths.WORK, "grid")


def exit_ids(slots):
    """174 exits: every slot, the T4 (POC stop) slots merged across the two row sizes. Returns table and map."""
    ids = []
    slot_r = []
    seen_t4 = {}
    for q, row in slots.iterrows():
        if row["type"] == 4:
            key = row["b"]
            if key not in seen_t4:
                seen_t4[key] = len(ids)
                lab = row["label"].replace("row 1 ", "").replace("row 4 ", "")
                ids.append({"exit_label": lab, "family": "T4_poc_R", "i1": row["i1"], "i2": 0})
                slot_r.append([-1, -1])
            slot_r[seen_t4[key]][int(row["a"])] = q
        else:
            ids.append({"exit_label": row["label"], "family": row["family"], "i1": row["i1"], "i2": row["i2"]})
            slot_r.append([q, q])
    return pd.DataFrame(ids), np.array(slot_r, dtype=np.int64)


@njit(parallel=True, cache=True)
def sequences(offsets, members, cand_dd, close_s, pnl, t_exit, slot_map, n_days, out):
    n_sig = offsets.shape[0] - 1
    n_ex = slot_map.shape[1]
    for si in prange(n_sig):
        a = offsets[si]
        b = offsets[si + 1]
        for e in range(n_ex):
            slot = slot_map[si, e]
            for mode in range(2):
                last_dd = -1
                last_t = -1
                for q in range(a, b):
                    c = members[q]
                    dd = cand_dd[c]
                    if dd != last_dd:
                        last_dd = dd
                        last_t = -1
                    if close_s[c] < last_t:
                        continue
                    p = pnl[c, mode, slot]
                    if p != p:
                        continue
                    base = mode * 3
                    out[si, e, dd, base] += 1.0
                    out[si, e, dd, base + 1] += p
                    out[si, e, dd, base + 2] += p * p
                    last_t = t_exit[c, mode, slot]


def t_stat(n, s, q):
    with np.errstate(divide="ignore", invalid="ignore"):
        mean = s / n
        var = (q - n * mean * mean) / (n - 1)
        sd = np.sqrt(np.maximum(var, 1e-12))
        t = mean / sd * np.sqrt(n)
    t = np.where(n >= 2, t, np.nan)
    return mean, sd, t


def main():
    t0 = time.time()
    cd = load_candles()
    z = np.load(os.path.join(_paths.WORK, "outcomes_disc.npz"))
    cand = z["cand"]
    close_s = z["close_s"].astype(np.int64)
    pnl = z["pnl"]
    t_exit = z["t_exit"].astype(np.int64)
    slots = pd.read_csv(os.path.join(_paths.OUT, "exit_slots.csv"), index_col="slot")
    ex_tab, slot_r = exit_ids(slots)
    days_used = np.unique(cand[:, 0])
    dd_of = {int(d): i for i, d in enumerate(days_used)}
    cand_dd = np.array([dd_of[int(d)] for d in cand[:, 0]], dtype=np.int64)
    n_days = len(days_used)
    cf = sg.CandFeatures(cd, cand)
    table = sg.config_table()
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
        ex_tab.to_csv(os.path.join(_paths.OUT, "exit_ids.csv"), index_label="exit_id")
        table.to_csv(os.path.join(_paths.OUT, "signal_configs.csv"))
    cells = sorted(table["cell"].unique())
    cell_index = {c: i for i, c in enumerate(cells)}
    print("chunks", c_from, "->", c_to, "of", n_chunks, "| days", n_days, "| candidates", len(cand), flush=True)
    for ch in range(c_from, c_to):
        rows = table.iloc[ch * CHUNK:(ch + 1) * CHUNK]
        members = []
        offsets = [0]
        slot_map = np.zeros((len(rows), len(ex_tab)), dtype=np.int64)
        for i, (_, row) in enumerate(rows.iterrows()):
            idx = np.flatnonzero(sg.mask(cf, row))
            members.append(idx)
            offsets.append(offsets[-1] + len(idx))
            slot_map[i] = slot_r[:, int(row["ri"])]
        members = np.concatenate(members).astype(np.int64)
        offsets = np.array(offsets, dtype=np.int64)
        out = np.zeros((len(rows), len(ex_tab), n_days, 6), dtype=np.float32)
        sequences(offsets, members, cand_dd, close_s, pnl, t_exit, slot_map, n_days, out)
        n_cfg = len(rows) * len(ex_tab)
        flat = out.reshape(n_cfg, n_days, 6).astype(np.float64)
        n = flat[:, :, 0].sum(axis=1)
        s = flat[:, :, 1].sum(axis=1)
        q = flat[:, :, 2].sum(axis=1)
        mean, sd, t = t_stat(n, s, q)
        bmean = np.zeros((n_cfg, N_BLOCKS), dtype=np.float32)
        for bi, blk in enumerate(blocks):
            with np.errstate(divide="ignore", invalid="ignore"):
                bmean[:, bi] = flat[:, blk, 1].sum(axis=1) / flat[:, blk, 0].sum(axis=1)
        # null test for this chunk
        diff = flat[:, :, 3:6] - flat[:, :, 0:3]
        nr = n[None, :] + F @ diff[:, :, 0].T
        sr = s[None, :] + F @ diff[:, :, 1].T
        qr = q[None, :] + F @ diff[:, :, 2].T
        _, _, tr = t_stat(nr, sr, qr)
        tr = np.where(nr >= MIN_TRADES, tr, -np.inf)
        cell_of_cfg = np.repeat([cell_index[c] for c in rows["cell"].values], len(ex_tab))
        null_best = np.full((len(cells), N_RUNS), -np.inf)
        for ci in np.unique(cell_of_cfg):
            sel = cell_of_cfg == ci
            null_best[ci] = tr[:, sel].max(axis=1)
        run_t2 = np.sum(tr > 2, axis=1)
        np.savez(os.path.join(GRID_DIR, "chunk_%04d.npz" % ch), sig=np.repeat(rows.index.values, len(ex_tab)),
                 exit_id=np.tile(np.arange(len(ex_tab)), len(rows)), n=n.astype(np.int32),
                 mean=mean.astype(np.float32), sd=sd.astype(np.float32), t=t.astype(np.float32), bmean=bmean,
                 null_best=null_best.astype(np.float32), run_t2=run_t2.astype(np.int32), cells=np.array(cells))
        del out, flat, diff, nr, sr, qr, tr
        if ch % 10 == 0:
            print("chunk", ch, round(time.time() - t0), "s", flush=True)
    print("done", round(time.time() - t0), "s", flush=True)


if __name__ == "__main__":
    main()
