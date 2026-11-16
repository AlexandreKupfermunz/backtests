"""
Step l02: leader grid, discovery statistics, null test, Benjamini-Hochberg, frozen selection.

Cell = pair x filter x follow/fade (28 cells), longs and shorts together.
Null: 2000 runs; a coin per day reverses every config that day (actual R <-> mirror R).
Outputs: results/nq_es/leader_discovery_cells.csv, leader_selection.json
"""
import json
import os
import time

import numpy as np
import pandas as pd
from numba import njit

import _paths
import leader
from pre_open.multi.stats import t_from_sums, smooth, bh_adjust

MIN_TRADES = 50
N_RUNS = 2000
SEED = 23
N_BLOCKS = 4


@njit(cache=True)
def both_sides_sums(r, rm, direction, day_mask, flip):
    n_g, n_ex, n_d = r.shape
    cnt = np.zeros((n_g, n_ex))
    s = np.zeros((n_g, n_ex))
    q = np.zeros((n_g, n_ex))
    for g in range(n_g):
        for d in range(n_d):
            if not day_mask[d]:
                continue
            if direction[g, d] == 0:
                continue
            for e in range(n_ex):
                if flip[d]:
                    x = rm[g, e, d]
                else:
                    x = r[g, e, d]
                if x == x:
                    cnt[g, e] += 1.0
                    s[g, e] += x
                    q[g, e] += x * x
    return cnt, s, q


def cell_list(groups):
    keys = []
    members = {}
    for g, row in groups.iterrows():
        key = (row["leader"], row["traded"], row["filter"], row["mode"])
        if key not in members:
            members[key] = []
            keys.append(key)
        members[key].append(g)
    cells = pd.DataFrame(keys, columns=["leader", "traded", "filter", "mode"])
    cells["groups"] = [members[k] for k in keys]
    return cells


def cell_max_t(cells, cnt, t):
    best = np.full(len(cells), -np.inf)
    for c, g_list in enumerate(cells["groups"]):
        ok = cnt[g_list] >= MIN_TRADES
        if ok.any():
            best[c] = float(np.max(np.where(ok, t[g_list], -np.inf)))
    return best


def select(cells, groups, cnt, mean, t):
    rows = []
    for c, g_list in enumerate(cells["groups"]):
        evaluable = cnt[g_list] >= MIN_TRADES
        share_positive = np.nan
        if evaluable.any():
            share_positive = float(np.mean(mean[g_list][evaluable] > 0))
        best = None
        for si in range(len(leader.STOPS)):
            for mi in range(len(leader.MODIFIERS)):
                for fi in range(len(leader.FLATS)):
                    e0 = leader.exit_index(si, mi, fi, 0)
                    mat = np.full((len(g_list), leader.N_T), np.nan)
                    for a, g in enumerate(g_list):
                        ok = cnt[g, e0:e0 + leader.N_T] >= MIN_TRADES
                        mat[a] = np.where(ok, t[g, e0:e0 + leader.N_T], np.nan)
                    if not np.isfinite(mat).any():
                        continue
                    sm = smooth(mat)
                    a, b = np.unravel_index(np.argmax(np.where(np.isfinite(mat), sm, -np.inf)), sm.shape)
                    if best is None or sm[a, b] > best["smoothed t"]:
                        g = g_list[a]
                        e = e0 + b
                        stop, modifier, flat, target = leader.exit_name(e)
                        best = {"group": int(g), "exit": int(e), "tf": int(groups.loc[g, "tf"]), "stop": stop,
                                "modifier": modifier, "flat": flat, "target": target,
                                "smoothed t": float(sm[a, b]), "t": float(t[g, e]), "mean R": float(mean[g, e]),
                                "trades": int(cnt[g, e])}
        if best is None:
            best = {"group": -1, "exit": -1}
        best["share of evaluable configs > 0"] = share_positive
        rows.append(best)
    return pd.DataFrame(rows)


def stability(r, direction, disc_idx, g, e):
    n_pos = 0
    for block in np.array_split(disc_idx, N_BLOCKS):
        x = np.where(direction[g, block] != 0, r[g, e, block], np.nan)
        x = x[np.isfinite(x)]
        if len(x) > 0 and x.mean() > 0:
            n_pos += 1
    return n_pos


def main():
    t0 = time.time()
    z = np.load(os.path.join(_paths.WORK, "leader_grid.npz"))
    r = z["r"]
    rm = z["r_mirror"]
    direction = z["direction"]
    days = pd.DatetimeIndex(z["days"].astype("datetime64[ns]"))
    groups = pd.read_csv(os.path.join(_paths.WORK, "leader_groups.csv"))
    disc = np.asarray((days >= _paths.DISCOVERY[0]) & (days <= _paths.DISCOVERY[1]))
    disc_idx = np.flatnonzero(disc)
    cells = cell_list(groups)
    no_flip = np.zeros(len(days), dtype=np.bool_)
    cnt, s, q = both_sides_sums(r, rm, direction, disc, no_flip)
    mean, t = t_from_sums(cnt, s, q)
    ok = cnt >= MIN_TRADES
    obs_cell = cell_max_t(cells, cnt, t)
    obs_best = float(np.max(np.where(ok, t, -np.inf)))
    obs_t2 = int(np.sum(ok & (t > 2)))
    print("evaluable configs", int(ok.sum()), "of", ok.size, "| t > 2:", obs_t2, "| best t %.2f" % obs_best, flush=True)

    rng = np.random.default_rng(SEED)
    null_cell = np.zeros((N_RUNS, len(cells)))
    null_best = np.zeros(N_RUNS)
    null_t2 = np.zeros(N_RUNS)
    for run in range(N_RUNS):
        flip = rng.random(len(days)) < 0.5
        cn, sn, qn = both_sides_sums(r, rm, direction, disc, flip)
        mn, tn = t_from_sums(cn, sn, qn)
        okn = cn >= MIN_TRADES
        null_cell[run] = cell_max_t(cells, cn, tn)
        null_best[run] = float(np.max(np.where(okn, tn, -np.inf)))
        null_t2[run] = int(np.sum(okn & (tn > 2)))
        if run % 250 == 0:
            print("null run", run, round(time.time() - t0), "s", flush=True)

    p_cell = np.ones(len(cells))
    for c in range(len(cells)):
        if np.isfinite(obs_cell[c]):
            p_cell[c] = float(np.mean(null_cell[:, c] >= obs_cell[c]))
    cells["best t (raw)"] = obs_cell
    cells["p null"] = p_cell
    cells["p BH"] = bh_adjust(p_cell, len(cells))
    sel = select(cells, groups, cnt, mean, t)
    cells = pd.concat([cells.drop(columns=["groups"]), sel], axis=1)
    stab = []
    for _, row in cells.iterrows():
        if row["group"] >= 0:
            stab.append(stability(r, direction, disc_idx, int(row["group"]), int(row["exit"])))
        else:
            stab.append(0)
    cells["positive discovery blocks (of 4)"] = stab
    official = (cells["p BH"] < 0.05) & (cells["positive discovery blocks (of 4)"] >= 3)
    cells["to validation"] = np.where(official, "officiel", "")
    top = cells[cells["group"] >= 0].sort_values("smoothed t", ascending=False).head(3).index
    for c in top:
        if cells.loc[c, "to validation"] == "":
            cells.loc[c, "to validation"] = "info (top 3)"
    cells.to_csv(os.path.join(_paths.OUT, "leader_discovery_cells.csv"), index=False, float_format="%.4f")
    summary = {"configs": int(ok.size), "evaluable configs": int(ok.sum()), "configs t > 2": obs_t2,
               "best t": obs_best,
               "null: configs t > 2, median": float(np.median(null_t2)),
               "null: configs t > 2, 95th pct": float(np.percentile(null_t2, 95)),
               "p (count t > 2)": float(np.mean(null_t2 >= obs_t2)),
               "null: best t, median": float(np.median(null_best)),
               "null: best t, 95th pct": float(np.percentile(null_best, 95)),
               "p (best t)": float(np.mean(null_best >= obs_best)),
               "cells passing BH": int(np.sum(cells["p BH"] < 0.05)),
               "cells to validation (official)": int(official.sum()),
               "frozen_at": pd.Timestamp.now().isoformat(timespec="seconds")}
    with open(os.path.join(_paths.OUT, "leader_selection.json"), "w") as fh:
        json.dump({"summary": summary, "selected": cells[cells["to validation"] != ""].to_dict("records")},
                  fh, indent=1, default=str)
    pd.set_option("display.width", 300)
    pd.set_option("display.max_columns", 30)
    print(json.dumps(summary, indent=1))
    print(cells.sort_values("best t (raw)", ascending=False).round(3).to_string(index=False))


if __name__ == "__main__":
    main()
