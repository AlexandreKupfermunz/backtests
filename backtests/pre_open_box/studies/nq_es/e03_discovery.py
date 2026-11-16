"""
Step e03: discovery statistics, null test (random direction per day), Benjamini-Hochberg, frozen selection.

Cell = traded market x variant (with k) x follow/fade x side.  80 cells.
Config = cell x candle x stop x flat x target.
Evaluable config: >= 50 discovery trades (amendment of 2026-11-19 14:40).
Null: 2000 runs. In each run a coin per day reverses the direction of EVERY config that day.
Selection (discovery only): best smoothed t (mean of the neighbours candle x target, same stop and flat).
Outputs: results/nq_es/discovery_configs.csv, discovery_cells.csv, selection.json
"""
import json
import os
import time

import numpy as np
import pandas as pd

import _paths
import core
from pre_open.multi.stats import cell_sums, t_from_sums, smooth, bh_adjust

MIN_TRADES = 50
N_RUNS = 2000
SEED = 11
N_BLOCKS = 4


def load():
    z = np.load(os.path.join(_paths.WORK, "grid.npz"))
    groups = pd.read_csv(os.path.join(_paths.WORK, "groups.csv"))
    days = pd.DatetimeIndex(z["days"].astype("datetime64[ns]"))
    return z["r"], z["r_mirror"], z["direction"], groups, days


def cell_table(groups):
    """One row per cell, with the list of its groups (one group per candle size)."""
    keys = []
    members = {}
    for g, row in groups.iterrows():
        if pd.isna(row["k"]):
            k = "-"
        else:
            k = str(row["k"])
        for side in ["long", "short"]:
            key = (row["market"], row["variant"], k, row["mode"], side)
            if key not in members:
                members[key] = []
                keys.append(key)
            members[key].append(g)
    cells = pd.DataFrame(keys, columns=["market", "variant", "k", "mode", "side"])
    cells["groups"] = [members[k] for k in keys]
    return cells


def stats_for(r, rm, direction, mask, flip):
    out = {}
    for side, sign in [("long", 1), ("short", -1)]:
        cnt, s, q = cell_sums(r, rm, direction, sign, mask, flip)
        mean, t = t_from_sums(cnt, s, q)
        out[side] = (cnt, mean, t)
    return out


def cell_max_t(cells, st):
    best = np.full(len(cells), -np.inf)
    for c, row in cells.iterrows():
        cnt, mean, t = st[row["side"]]
        g = row["groups"]
        ok = cnt[g] >= MIN_TRADES
        if ok.any():
            best[c] = float(np.max(np.where(ok, t[g], -np.inf)))
    return best


def global_numbers(st):
    best = -np.inf
    n_t2 = 0
    n_eval = 0
    for side in st:
        cnt, mean, t = st[side]
        ok = cnt >= MIN_TRADES
        n_eval += int(ok.sum())
        if ok.any():
            best = max(best, float(np.max(t[ok])))
            n_t2 += int(np.sum(ok & (t > 2)))
    return best, n_t2, n_eval


def select(cells, groups, st):
    """Best smoothed config of each cell."""
    rows = []
    for c, row in cells.iterrows():
        cnt, mean, t = st[row["side"]]
        g_list = row["groups"]
        tfs = [int(groups.loc[g, "tf"]) for g in g_list]
        evaluable = cnt[g_list] >= MIN_TRADES
        if evaluable.any():
            share_positive = float(np.mean(mean[g_list][evaluable] > 0))
        else:
            share_positive = np.nan
        best = None
        for si, stop in enumerate(core.STOPS):
            for fi, flat in enumerate(core.FLATS):
                e0 = core.exit_index(si, fi, 0)
                mat = np.full((len(g_list), core.N_T), np.nan)
                for a, g in enumerate(g_list):
                    ok = cnt[g, e0:e0 + core.N_T] >= MIN_TRADES
                    mat[a] = np.where(ok, t[g, e0:e0 + core.N_T], np.nan)
                if not np.isfinite(mat).any():
                    continue
                sm = smooth(mat)
                a, b = np.unravel_index(np.nanargmax(np.where(np.isfinite(mat), sm, -np.inf)), sm.shape)
                if best is None or sm[a, b] > best["smoothed t"]:
                    g = g_list[a]
                    e = e0 + b
                    best = {"group": int(g), "exit": int(e), "tf": tfs[a], "stop": stop, "flat": flat,
                            "target": core.TARGET_LABELS[b], "smoothed t": float(sm[a, b]), "t": float(t[g, e]),
                            "mean R": float(mean[g, e]), "trades": int(cnt[g, e]),
                            "share of evaluable configs > 0": share_positive}
        if best is None:
            best = {"group": -1, "exit": -1}
        rows.append(best)
    return pd.DataFrame(rows)


def stability(r, rm, direction, disc_idx, group, exit_i, side):
    """Number of the 4 consecutive discovery blocks with mean R > 0."""
    sign = 1
    if side == "short":
        sign = -1
    blocks = np.array_split(disc_idx, N_BLOCKS)
    n_pos = 0
    for b in blocks:
        d = direction[group, b]
        x = np.where(d == sign, r[group, exit_i, b], np.nan)
        x = x[np.isfinite(x)]
        if len(x) > 0 and x.mean() > 0:
            n_pos += 1
    return n_pos


def main():
    t0 = time.time()
    r, rm, direction, groups, days = load()
    disc = np.asarray((days >= _paths.DISCOVERY[0]) & (days <= _paths.DISCOVERY[1]))
    disc_idx = np.flatnonzero(disc)
    cells = cell_table(groups)
    no_flip = np.zeros(len(days), dtype=np.bool_)
    st = stats_for(r, rm, direction, disc, no_flip)
    obs_cell = cell_max_t(cells, st)
    obs_best, obs_t2, n_eval = global_numbers(st)
    print("evaluable configs", n_eval, "| configs t > 2:", obs_t2, "| best t %.2f" % obs_best, flush=True)

    rng = np.random.default_rng(SEED)
    null_cell = np.zeros((N_RUNS, len(cells)))
    null_best = np.zeros(N_RUNS)
    null_t2 = np.zeros(N_RUNS)
    for run in range(N_RUNS):
        flip = rng.random(len(days)) < 0.5
        st_n = stats_for(r, rm, direction, disc, flip)
        null_cell[run] = cell_max_t(cells, st_n)
        b, n2, _ = global_numbers(st_n)
        null_best[run] = b
        null_t2[run] = n2
        if run % 250 == 0:
            print("null run", run, round(time.time() - t0), "s", flush=True)

    p_cell = np.ones(len(cells))
    for c in range(len(cells)):
        if np.isfinite(obs_cell[c]):
            p_cell[c] = float(np.mean(null_cell[:, c] >= obs_cell[c]))
    cells["best t (raw)"] = obs_cell
    cells["p null"] = p_cell
    cells["p BH"] = bh_adjust(p_cell, len(cells))
    sel = select(cells, groups, st)
    cells = pd.concat([cells.drop(columns=["groups"]), sel], axis=1)
    stab = []
    for c, row in cells.iterrows():
        if row["group"] >= 0:
            stab.append(stability(r, rm, direction, disc_idx, int(row["group"]), int(row["exit"]), row["side"]))
        else:
            stab.append(0)
    cells["positive discovery blocks (of 4)"] = stab
    official = (cells["p BH"] < 0.05) & (cells["positive discovery blocks (of 4)"] >= 3)
    cells["to validation"] = np.where(official, "officiel", "")
    top = cells[cells["group"] >= 0].sort_values("smoothed t", ascending=False).head(3).index
    for c in top:
        if cells.loc[c, "to validation"] == "":
            cells.loc[c, "to validation"] = "info (top 3)"
    cells.to_csv(os.path.join(_paths.OUT, "discovery_cells.csv"), index=False, float_format="%.4f")

    summary = {"evaluable configs": n_eval, "configs t > 2": obs_t2, "best t": obs_best,
               "null: configs t > 2, median": float(np.median(null_t2)),
               "null: configs t > 2, 95th pct": float(np.percentile(null_t2, 95)),
               "p (count t > 2)": float(np.mean(null_t2 >= obs_t2)),
               "null: best t, median": float(np.median(null_best)),
               "null: best t, 95th pct": float(np.percentile(null_best, 95)),
               "p (best t)": float(np.mean(null_best >= obs_best)),
               "cells passing BH": int(np.sum(cells["p BH"] < 0.05)),
               "cells to validation (official)": int(official.sum()),
               "frozen_at": pd.Timestamp.now().isoformat(timespec="seconds")}
    selection = cells[cells["to validation"] != ""]
    with open(os.path.join(_paths.OUT, "selection.json"), "w") as fh:
        json.dump({"summary": summary, "selected": selection.to_dict("records")}, fh, indent=1, default=str)
    pd.set_option("display.width", 300)
    pd.set_option("display.max_columns", 30)
    print(json.dumps(summary, indent=1))
    cols = ["market", "variant", "k", "mode", "side", "best t (raw)", "p null", "p BH", "tf", "stop", "flat", "target",
            "smoothed t", "t", "mean R", "trades", "share of evaluable configs > 0", "positive discovery blocks (of 4)",
            "to validation"]
    print(cells.sort_values("best t (raw)", ascending=False)[cols].head(25).round(3).to_string(index=False))


if __name__ == "__main__":
    main()
