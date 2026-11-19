"""
Step s04: grid on DISCOVERY days + null test (pre-registration 'grid' and 'statistics').

For each horizon: the 9 groups (version x W) are simulated (lib/sim.run_group), then for each of its 6 cells
(type x side) the null test is computed with the SAME 2000 coins for every horizon (seed 23):
in a run, a coin per discovery day makes EVERY config take its mirror sequence that day.

Run on the Mac in pieces (each call < 3 min):   python s04_grid.py R1 R5      (default: all horizons)
Outputs per horizon (data_cache/grid/):
    configs_<h>.csv.gz   one row per config: parameters, n, mean, sd, t, 2-tick numbers, 4 discovery blocks
    null_<h>.npz         per cell: observed best t, null best t (2000); per run: configs with t > 2, best t
"""
import os
import sys
import time

import numpy as np
import pandas as pd

import _paths
import signals as sgn
import sim
import groups

MIN_TRADES = 50
N_RUNS = 2000
SEED = 23
N_BLOCKS = 4
GRID_DIR = os.path.join(_paths.WORK, "grid")


def flips(n_days):
    rng = np.random.default_rng(SEED)
    return rng.random((N_RUNS, n_days)) < 0.5


def t_stat(n, s, q):
    with np.errstate(divide="ignore", invalid="ignore"):
        mean = s / n
        var = (q - n * mean * mean) / (n - 1)
        sd = np.sqrt(np.maximum(var, 1e-12))
        t = mean / sd * np.sqrt(n)
    t = np.where(n >= 2, t, np.nan)
    return mean, sd, t


def keep_config(horizon, window_label):
    """Configs that can trade: A0930 has no preopen window, BOX trades only in the open window."""
    if horizon == "A0930":
        if window_label == "preopen":
            return False
    if horizon == "BOX":
        if window_label != "open":
            return False
    return True


def run_horizon(mn, sec, betas30, horizon, disc_rows, F):
    table = sim.cfg_table()
    cache = {}
    frames = []
    stats_o = []
    stats_m = []
    n_days = len(disc_rows)
    blocks = np.array_split(np.arange(n_days), N_BLOCKS)
    for version in sgn.VERSIONS:
        for w in sgn.W_LIST:
            t0 = time.time()
            arrays, _ = groups.group_arrays(mn, horizon, version, w, betas30, cache)
            out, extra2 = groups.run(mn, sec, arrays, disc_rows)
            n = out[:, :, 0].sum(axis=1)
            s = out[:, :, 1].sum(axis=1)
            q = out[:, :, 2].sum(axis=1)
            mean, sd, t = t_stat(n, s, q)
            ex = extra2.sum(axis=1)
            with np.errstate(divide="ignore", invalid="ignore"):
                mean2 = (s - ex) / n
                t2 = mean2 / sd * np.sqrt(n)
            f = table.copy()
            f.insert(0, "W", w)
            f.insert(0, "version", version)
            f.insert(0, "horizon", horizon)
            f["n"] = n
            f["mean_usd"] = mean
            f["sd_usd"] = sd
            f["t"] = t
            f["mean_usd_2ticks"] = mean2
            f["t_2ticks"] = t2
            n_pos = np.zeros(len(f), dtype=np.int64)
            for bi, blk in enumerate(blocks):
                bn = out[:, blk, 0].sum(axis=1)
                bs = out[:, blk, 1].sum(axis=1)
                with np.errstate(divide="ignore", invalid="ignore"):
                    bm = bs / bn
                f["block%d_n" % (bi + 1)] = bn
                f["block%d_mean" % (bi + 1)] = bm
                n_pos = n_pos + np.where(bm > 0, 1, 0)
            f["positive_blocks"] = n_pos
            frames.append(f)
            stats_o.append(out[:, :, 0:3].astype(np.float64))
            stats_m.append(out[:, :, 3:6].astype(np.float64))
            print(horizon, version, w, "%.1fs" % (time.time() - t0), flush=True)
            del out, extra2
    configs = pd.concat(frames, ignore_index=True)
    so = np.concatenate(stats_o, axis=0)          # (n_cfg_total, days, 3)
    sm = np.concatenate(stats_m, axis=0)
    del stats_o, stats_m
    keep = np.array([keep_config(horizon, wl) for wl in configs["window"].values])
    configs = configs[keep].reset_index(drop=True)
    so = so[keep]
    sm = sm[keep]
    configs["cell"] = horizon + "|" + configs["type"] + "|" + configs["side"]
    configs["evaluable"] = configs["n"] >= MIN_TRADES

    # null test, cell by cell
    Ff = F.astype(np.float64)
    null = {}
    run_t2 = np.zeros(N_RUNS)
    run_best = np.full(N_RUNS, -np.inf)
    for cell in sorted(configs["cell"].unique()):
        idx = np.flatnonzero(configs["cell"].values == cell)
        obs_ok = configs["evaluable"].values[idx]
        if obs_ok.any():
            obs_best = float(np.nanmax(np.where(obs_ok, configs["t"].values[idx], -np.inf)))
        else:
            obs_best = -np.inf
        base = so[idx].sum(axis=1)                       # (cfg, 3)
        diff = sm[idx] - so[idx]                         # (cfg, days, 3)
        best_runs = np.full(N_RUNS, -np.inf)
        chunk = 2500
        for a in range(0, len(idx), chunk):
            b = min(a + chunk, len(idx))
            nr = base[a:b, 0][None, :] + Ff @ diff[a:b, :, 0].T
            sr = base[a:b, 1][None, :] + Ff @ diff[a:b, :, 1].T
            qr = base[a:b, 2][None, :] + Ff @ diff[a:b, :, 2].T
            _, _, tr = t_stat(nr, sr, qr)
            ok = nr >= MIN_TRADES
            tr = np.where(ok, tr, -np.inf)
            best_runs = np.maximum(best_runs, tr.max(axis=1))
            run_t2 += np.sum(tr > 2, axis=1)
            del nr, sr, qr, tr, ok
        run_best = np.maximum(run_best, best_runs)
        null[cell] = (obs_best, best_runs)
    os.makedirs(GRID_DIR, exist_ok=True)
    configs.to_csv(os.path.join(GRID_DIR, "configs_%s.csv.gz" % horizon), index=False, float_format="%.6g")
    cells = sorted(null.keys())
    np.savez(os.path.join(GRID_DIR, "null_%s.npz" % horizon), cells=np.array(cells),
             obs_best=np.array([null[c][0] for c in cells]), null_best=np.array([null[c][1] for c in cells]),
             run_t2=run_t2, run_best=run_best)
    print(horizon, "configs", len(configs), "evaluable", int(configs["evaluable"].sum()), flush=True)


def main():
    horizons = sys.argv[1:]
    if len(horizons) == 0:
        horizons = sgn.HORIZONS
    mn = sgn.Minutes()
    sec = groups.SecondData()
    betas30 = sgn.rolling_betas(mn)
    disc_rows = groups.day_rows(mn, *_paths.DISCOVERY)
    F = flips(len(disc_rows))
    for h in horizons:
        run_horizon(mn, sec, betas30, h, disc_rows, F)


if __name__ == "__main__":
    main()
