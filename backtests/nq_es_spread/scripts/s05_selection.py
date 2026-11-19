"""
Step s05: discovery statistics and FROZEN selection (pre-registration 'statistics').

    - random test: per cell p = share of the 2000 runs where the best t of the cell >= the real best t
    - Benjamini-Hochberg over the 72 cells
    - global: number of configs with t > 2 and best t, against the null
    - selection in each cell: best smoothed t (3 x 3 neighbourhood in the map k x time H, other parameters fixed)
    - stability: 4 consecutive blocks of discovery days, at least 3 with mean > 0
    - Deflated Sharpe Ratio of the best config (N = evaluable configs, and N effective from the null)

Outputs: results/discovery_cells.csv, results/discovery_top_configs.csv, results/selection.json
"""
import glob
import json
import os

import numpy as np
import pandas as pd
from scipy.stats import norm

import _paths
import signals as sgn
import sim
import groups
from s04_grid import GRID_DIR, MIN_TRADES

GAMMA = 0.5772156649
K_ORDER = list(sim.K_LIST)
H_ORDER = sim.H_LABELS
FIXED = ["horizon", "version", "W", "window", "target", "stop", "type", "side"]


def bh_adjust(p, family_size):
    p = np.asarray(p, dtype=np.float64)
    m = family_size
    full = np.concatenate([p, np.ones(max(m - len(p), 0))])
    order = np.argsort(full)
    ranked = full[order] * m / (np.arange(m) + 1)
    adj = np.minimum.accumulate(ranked[::-1])[::-1]
    adj = np.minimum(adj, 1.0)
    out = np.empty(m)
    out[order] = adj
    return out[:len(p)]


def smooth_map(mat):
    n_a, n_b = mat.shape
    out = np.full(mat.shape, np.nan)
    for a in range(n_a):
        for b in range(n_b):
            if not np.isfinite(mat[a, b]):
                continue
            block = mat[max(a - 1, 0):a + 2, max(b - 1, 0):b + 2]
            out[a, b] = np.nanmean(block)
    return out


def select_in_cell(cf):
    """cf: configs of one cell. Returns the row of the best smoothed t (or None) and the smoothed value."""
    best = None
    best_val = -np.inf
    cf = cf.copy()
    cf["k_i"] = cf["k"].map({k: i for i, k in enumerate(K_ORDER)})
    cf["h_i"] = cf["time"].astype(str).map({h: i for i, h in enumerate(H_ORDER)})
    for key, g in cf.groupby(["version", "W", "window", "target", "stop"]):
        mat = np.full((len(K_ORDER), len(H_ORDER)), np.nan)
        rows = {}
        for _, r in g.iterrows():
            if r["evaluable"]:
                mat[int(r["k_i"]), int(r["h_i"])] = r["t"]
            rows[(int(r["k_i"]), int(r["h_i"]))] = r
        if not np.isfinite(mat).any():
            continue
        sm = smooth_map(mat)
        a, b = np.unravel_index(np.nanargmax(sm), sm.shape)
        if sm[a, b] > best_val:
            best_val = float(sm[a, b])
            best = rows[(a, b)]
    return best, best_val


def expected_max(n):
    if n <= 1:
        return 0.0
    return (1 - GAMMA) * norm.ppf(1 - 1.0 / n) + GAMMA * norm.ppf(1 - 1.0 / (n * np.e))


def n_effective(target):
    lo = 1.0
    hi = 1e9
    for _ in range(200):
        mid = np.sqrt(lo * hi)
        if expected_max(mid) < target:
            lo = mid
        else:
            hi = mid
    return mid


def deflated_sharpe(pnl, sr_var, n_trials):
    pnl = np.asarray(pnl, dtype=np.float64)
    T = len(pnl)
    sr = pnl.mean() / pnl.std(ddof=1)
    g3 = float(pd.Series(pnl).skew())
    g4 = float(pd.Series(pnl).kurt()) + 3.0
    sr0 = np.sqrt(sr_var) * expected_max(n_trials)
    den = np.sqrt(max(1 - g3 * sr + (g4 - 1) / 4.0 * sr * sr, 1e-12))
    return float(norm.cdf((sr - sr0) * np.sqrt(T - 1) / den)), float(sr), float(sr0), g3, g4


def config_trades(mn, sec, betas30, row, day_rows, delay=1, slip=1.0, cache=None):
    arrays, _ = groups.group_arrays(mn, row["horizon"], row["version"], int(row["W"]), betas30, cache)
    return groups.trades(mn, sec, arrays, day_rows, row["ki"], row["si"], row["w"], row["tg"], row["st"],
                         row["hi"], row["typ"], 0, delay, delay, slip)


def main():
    frames = []
    for path in sorted(glob.glob(os.path.join(GRID_DIR, "configs_*.csv.gz"))):
        frames.append(pd.read_csv(path))
    cf = pd.concat(frames, ignore_index=True)
    cf["time"] = cf["time"].astype(str)
    cells_obs = {}
    null_best = {}
    run_t2 = None
    run_best = None
    for path in sorted(glob.glob(os.path.join(GRID_DIR, "null_*.npz"))):
        z = np.load(path)
        for c, ob, nb in zip(z["cells"], z["obs_best"], z["null_best"]):
            cells_obs[str(c)] = float(ob)
            null_best[str(c)] = nb
        if run_t2 is None:
            run_t2 = z["run_t2"].copy()
            run_best = z["run_best"].copy()
        else:
            run_t2 += z["run_t2"]
            run_best = np.maximum(run_best, z["run_best"])
    ev = cf["evaluable"].values
    obs_t2 = int(np.sum(ev & (cf["t"].values > 2)))
    obs_best = float(np.nanmax(np.where(ev, cf["t"].values, -np.inf)))
    summary = {"configs": int(len(cf)), "evaluable configs": int(ev.sum()), "configs t > 2": obs_t2,
               "null: configs t > 2, median": float(np.median(run_t2)),
               "null: configs t > 2, 95th pct": float(np.percentile(run_t2, 95)),
               "p (count t > 2)": float(np.mean(run_t2 >= obs_t2)),
               "best t": obs_best, "null: best t, median": float(np.median(run_best)),
               "null: best t, 95th pct": float(np.percentile(run_best, 95)),
               "p (best t)": float(np.mean(run_best >= obs_best)),
               "share of evaluable configs with mean > 0": float(np.mean(cf["mean_usd"].values[ev] > 0)),
               "share of evaluable configs with mean > 0 at 2 ticks": float(np.mean(cf["mean_usd_2ticks"].values[ev] > 0))}

    # cells
    rows = []
    for cell in sorted(cells_obs.keys()):
        h, typ, side = cell.split("|")
        sub = cf[cf["cell"] == cell]
        evs = sub["evaluable"].values
        ob = cells_obs[cell]
        if np.isfinite(ob):
            p = float(np.mean(null_best[cell] >= ob))
        else:
            p = 1.0
        best, sm = select_in_cell(sub)
        if evs.any():
            share_pos = float(np.mean(sub["mean_usd"].values[evs] > 0))
        else:
            share_pos = np.nan
        row = {"cell": cell, "horizon": h, "type": typ, "side": side, "configs": int(len(sub)),
               "evaluable": int(evs.sum()), "share_evaluable_mean>0": share_pos, "best_t_raw": ob, "p_null": p}
        if best is not None:
            for col in ["version", "W", "k", "window", "target", "stop", "time", "n", "mean_usd", "sd_usd", "t",
                        "mean_usd_2ticks", "t_2ticks", "positive_blocks", "block1_mean", "block2_mean",
                        "block3_mean", "block4_mean", "ki", "si", "w", "tg", "st", "hi", "typ"]:
                row["sel_" + col] = best[col]
            row["sel_smoothed_t"] = sm
        rows.append(row)
    cells = pd.DataFrame(rows)
    n_cells_family = len(sgn.HORIZONS) * 3 * 2
    cells["p_BH"] = bh_adjust(cells["p_null"].values, n_cells_family)
    official = (cells["p_BH"] < 0.05) & (cells["sel_positive_blocks"] >= 3) & (cells["sel_mean_usd"] > 0)
    cells["to_validation"] = np.where(official, "officiel", "")
    if not official.any():
        top = cells.sort_values("sel_smoothed_t", ascending=False).head(3).index
        for c in top:
            cells.loc[c, "to_validation"] = "info (top 3)"
    summary["cells passing BH"] = int(np.sum(cells["p_BH"] < 0.05))
    summary["cells to validation (official)"] = int(official.sum())

    # Deflated Sharpe Ratio
    evcf = cf[cf["evaluable"]]
    sr = (evcf["mean_usd"] / evcf["sd_usd"]).values
    sr_var = float(np.var(sr, ddof=1))
    n_trials = int(len(evcf))
    n_eff = float(n_effective(summary["null: best t, median"]))
    summary["DSR: N trials"] = n_trials
    summary["DSR: N effective (from null)"] = n_eff
    summary["DSR: variance of per-trade Sharpe across configs"] = sr_var
    mn = sgn.Minutes()
    sec = groups.SecondData()
    betas30 = sgn.rolling_betas(mn)
    disc_rows = groups.day_rows(mn, *_paths.DISCOVERY)
    cache_by_h = {}
    best_row = cf.loc[cf["t"].where(cf["evaluable"]).idxmax()]
    dsr_rows = []
    targets = [("best raw t", best_row)]
    for _, c in cells[cells["to_validation"] != ""].iterrows():
        sub = cf[(cf["cell"] == c["cell"]) & (cf["version"] == c["sel_version"]) & (cf["W"] == c["sel_W"])
                 & (cf["k"] == c["sel_k"]) & (cf["window"] == c["sel_window"]) & (cf["target"] == c["sel_target"])
                 & (cf["stop"] == c["sel_stop"]) & (cf["time"] == str(c["sel_time"]))]
        targets.append(("selected " + c["cell"], sub.iloc[0]))
    for label, row in targets:
        cache = cache_by_h.setdefault(row["horizon"], {})
        tr = config_trades(mn, sec, betas30, row, disc_rows, cache=cache)
        if len(tr) != int(row["n"]) or abs(tr["pnl"].mean() - row["mean_usd"]) > 1e-4 * max(1, abs(row["mean_usd"])):
            raise RuntimeError("trade list does not match the grid for " + label)
        d1, s1, s0a, g3, g4 = deflated_sharpe(tr["pnl"].values, sr_var, n_trials)
        d2, _, s0b, _, _ = deflated_sharpe(tr["pnl"].values, sr_var, n_eff)
        dsr_rows.append({"which": label, "cell": row["cell"], "n": int(row["n"]), "mean_usd": float(row["mean_usd"]),
                         "t": float(row["t"]), "sharpe_per_trade": s1, "skew": g3, "kurtosis": g4,
                         "SR0 (N trials)": s0a, "DSR (N trials)": d1, "SR0 (N effective)": s0b,
                         "DSR (N effective)": d2})
    summary["DSR"] = dsr_rows
    summary["frozen_at"] = pd.Timestamp.now(tz="Europe/Brussels").isoformat(timespec="seconds")

    cells.to_csv(os.path.join(_paths.OUT, "discovery_cells.csv"), index=False, float_format="%.4f")
    top = cf[cf["evaluable"]].sort_values("t", ascending=False).head(60)
    top.to_csv(os.path.join(_paths.OUT, "discovery_top_configs.csv"), index=False, float_format="%.4f")
    by_h = cf[cf["evaluable"]].groupby(["horizon", "type"]).agg(
        configs=("t", "size"), share_mean_pos=("mean_usd", lambda x: float(np.mean(x > 0))),
        best_t=("t", "max"), median_mean_usd=("mean_usd", "median"))
    by_h.to_csv(os.path.join(_paths.OUT, "discovery_by_horizon_type.csv"), float_format="%.4f")
    selection = cells[cells["to_validation"] != ""]
    with open(os.path.join(_paths.OUT, "selection.json"), "w") as fh:
        json.dump({"summary": summary, "selected": selection.to_dict("records")}, fh, indent=1, default=str)
    pd.set_option("display.width", 250)
    pd.set_option("display.max_columns", 40)
    print(json.dumps(summary, indent=1, default=str))
    cols = ["cell", "evaluable", "share_evaluable_mean>0", "best_t_raw", "p_null", "p_BH", "sel_version", "sel_W",
            "sel_k", "sel_window", "sel_target", "sel_stop", "sel_time", "sel_n", "sel_mean_usd", "sel_t",
            "sel_smoothed_t", "sel_positive_blocks", "to_validation"]
    print(cells.sort_values("best_t_raw", ascending=False)[cols].head(30).round(3).to_string(index=False))


if __name__ == "__main__":
    main()
