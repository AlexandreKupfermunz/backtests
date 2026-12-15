"""
Step 2: all tests for one market.

  A. Base case (published rules)
  B. Random direction, same entries (his luck test), N_RANDOM_RUNS runs
  C. Random entry times + random direction, same exits (are the exits alone profitable?)
  D. Random entry times + direction of the moving average only (trend filter alone)
  E. Grid of 80 settings
  F. Costs: 1 full point slippage per fill
  G. Simple exit: initial stop + flat at 15:55 (no trailing)
  H. Noise band without the gap adjustment
  I. Longs only / shorts only, by year

Usage: python scripts/s02_run_all.py NQ
"""
import itertools
import json
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import config
from lib import engine
from lib.indicators import compute_all
from lib.stats import summarize


def log(msg):
    print(time.strftime("%H:%M:%S"), msg, flush=True)


def run_rules(bars, bd, candidates, table, lookup, params, market):
    ind = compute_all(bars, params)
    sig = engine.signal_directions(bars, ind, params, len(bars))
    trades = engine.sequence_trades(sig, candidates, table, lookup)
    return trades, sig, ind


def random_direction_test(trades, table, lookup, n_runs, rng):
    """Same entry bars as the real trades, coin flip for the direction."""
    entry = trades["entry_bar"].to_numpy()
    r_long = np.array([table["R"].iat[lookup[(e, 1)]] for e in entry])
    r_short = np.array([table["R"].iat[lookup[(e, -1)]] for e in entry])
    totals = np.empty(n_runs)
    for k in range(n_runs):
        flip = rng.random(len(entry)) < 0.5
        totals[k] = np.where(flip, r_long, r_short).sum()
    return totals


def random_time_test(n_target, candidates, table, lookup, n_runs, rng, direction_mode, ma_up, ma_down, close, ma):
    """
    Random entry bars in the same time window, one position at a time.
    direction_mode = "coin": coin flip; "trend": long if close>ma and ma rising, short if mirrored, else skip.
    Returns mean R per trade for each run (and count).
    """
    exit_bar = table["exit_bar"].to_numpy()
    r_all = table["R"].to_numpy()
    means = np.empty(n_runs)
    counts = np.empty(n_runs)
    for k in range(n_runs):
        # Pick more bars than needed, then keep the first n_target that do not overlap.
        pick = np.sort(rng.choice(candidates, size=min(len(candidates), n_target * 4), replace=False))
        busy_until = -1
        rs = []
        for e in pick:
            if e <= busy_until:
                continue
            if direction_mode == "coin":
                d = 1 if rng.random() < 0.5 else -1
            else:
                s = e - 1
                if close[s] > ma[s] and ma_up[s]:
                    d = 1
                elif close[s] < ma[s] and ma_down[s]:
                    d = -1
                else:
                    continue
            key = (e, d)
            if key not in lookup:
                continue
            row = lookup[key]
            rs.append(r_all[row])
            busy_until = exit_bar[row]
        rs = np.array(rs)
        if len(rs) > n_target:
            # keep a random subset of the right size (keeps the calendar spread)
            rs = rng.choice(rs, size=n_target, replace=False)
        means[k] = rs.mean()
        counts[k] = len(rs)
    return means, counts


def main():
    mkt = sys.argv[1]
    market = config.MARKETS[mkt]
    out_dir = config.RESULTS_DIR / mkt
    out_dir.mkdir(parents=True, exist_ok=True)
    rng = np.random.default_rng(config.RANDOM_SEED)
    t0 = time.time()

    bars = pd.read_pickle(config.CACHE_DIR / f"{mkt}_5m.pkl")
    base = dict(config.BASE_PARAMS)
    results = {"market": mkt, "params": base, "data_first": str(bars.index[0]), "data_last": str(bars.index[-1])}

    ind = compute_all(bars, base)
    bd = engine.BarData(bars, ind["atr"])
    candidates = bd.entry_candidates(base["first_entry"], base["last_entry"])
    log(f"{mkt}: {len(bars)} bars, {len(candidates)} candidate entry bars")

    # Outcome of every possible entry, both directions, base exits
    table = engine.outcome_table(bd, candidates, base, market)
    lookup = engine.table_lookup(table)
    table.to_pickle(config.CACHE_DIR / f"{mkt}_outcomes_base.pkl")
    log(f"outcome table: {len(table)} rows")

    # ---------- A. Base case ----------
    sig = engine.signal_directions(bars, ind, base, len(bars))
    trades = engine.sequence_trades(sig, candidates, table, lookup)
    summary = summarize(trades, bars.index, market["point_value"])
    results["A_base"] = summary
    tr = trades.copy()
    tr["entry_time"] = bars.index[tr["entry_bar"].to_numpy()]
    tr["exit_time"] = bars.index[tr["exit_bar"].to_numpy()]
    tr.to_csv(out_dir / "A_base_trades.csv", index=False)
    log(f"A base: {summary['trades']} trades, {summary['total_R']:.1f}R, PF {summary['profit_factor']:.2f}")

    # Unconditional average of all candidate trades (what a random entry earns, both directions)
    results["all_candidates_mean_R"] = {
        "long": float(table.loc[table["direction"] == 1, "R"].mean()),
        "short": float(table.loc[table["direction"] == -1, "R"].mean()),
    }

    # ---------- B. Random direction, same entries ----------
    totals = random_direction_test(trades, table, lookup, config.N_RANDOM_RUNS, rng)
    real = summary["total_R"]
    results["B_random_direction"] = {
        "runs": config.N_RANDOM_RUNS,
        "median_R": float(np.median(totals)),
        "p95_R": float(np.percentile(totals, 95)),
        "best_R": float(totals.max()),
        "share_runs_above_real": float((totals >= real).mean()),
    }
    np.save(out_dir / "B_random_direction_totals.npy", totals)
    log(f"B random direction: median {np.median(totals):.1f}R, p {results['B_random_direction']['share_runs_above_real']:.4f}")

    # ---------- C / D. Random entry times ----------
    close = bars["close"].to_numpy()
    ma = ind["ma"].to_numpy()
    ma_up = ind["ma_up"].to_numpy()
    ma_down = ind["ma_down"].to_numpy()
    n_target = summary["trades"]
    real_mean = summary["mean_R"]
    for label, mode in (("C_random_time_coin", "coin"), ("D_random_time_trend_only", "trend")):
        means, counts = random_time_test(n_target, candidates, table, lookup, config.N_RANDOM_RUNS // 2,
                                         rng, mode, ma_up, ma_down, close, ma)
        results[label] = {
            "runs": int(len(means)),
            "trades_per_run_median": float(np.median(counts)),
            "mean_R_median": float(np.median(means)),
            "mean_R_p95": float(np.percentile(means, 95)),
            "share_runs_above_real_mean": float((means >= real_mean).mean()),
            "real_mean_R": real_mean,
        }
        np.save(out_dir / f"{label}_means.npy", means)
        log(f"{label}: median mean R {np.median(means):.3f} vs real {real_mean:.3f}")

    # ---------- E. Grid of 80 ----------
    grid_rows = []
    keys = list(config.GRID.keys())
    for combo in itertools.product(*[config.GRID[k] for k in keys]):
        p = dict(base)
        for k, v in zip(keys, combo):
            p[k] = v
        g_trades, _, _ = run_rules(bars, bd, candidates, table, lookup, p, market)
        s = summarize(g_trades, bars.index, market["point_value"])
        row = {k: v for k, v in zip(keys, combo)}
        row.update({x: s.get(x) for x in ("trades", "total_R", "mean_R", "t_stat", "profit_factor", "win_rate", "max_dd_R")})
        grid_rows.append(row)
    grid = pd.DataFrame(grid_rows)
    grid.to_csv(out_dir / "E_grid.csv", index=False)
    results["E_grid"] = {
        "combos": int(len(grid)),
        "profitable": int((grid["total_R"] > 0).sum()),
        "worst_R": float(grid["total_R"].min()),
        "median_R": float(grid["total_R"].median()),
        "best_R": float(grid["total_R"].max()),
        "median_mean_R": float(grid["mean_R"].median()),
        "t_above_2": int((grid["t_stat"] > 2).sum()),
    }
    log(f"E grid: {results['E_grid']}")

    # Exit / cost variants: only entries that can be signals matter, but sequencing
    # depends on exit bars, so we recompute on all bars where the base rules signal.
    sig_bars = candidates[sig[candidates] != 0]

    def variant(label, changes):
        p = dict(base)
        p.update(changes)
        if "noise_gap_adjust" in changes:
            v_ind = compute_all(bars, p)
            v_sig = engine.signal_directions(bars, v_ind, p, len(bars))
            v_bars = candidates[v_sig[candidates] != 0]
        else:
            v_sig = sig
            v_bars = sig_bars
        t = engine.outcome_table(bd, v_bars, p, market)
        lk = engine.table_lookup(t)
        v_trades = engine.sequence_trades(v_sig, candidates, t, lk)
        s = summarize(v_trades, bars.index, market["point_value"])
        results[label] = s
        vt = v_trades.copy()
        vt["entry_time"] = bars.index[vt["entry_bar"].to_numpy()]
        vt.to_csv(out_dir / f"{label}_trades.csv", index=False)
        log(f"{label}: {s['trades']} trades, {s['total_R']:.1f}R, PF {s['profit_factor']:.2f}, DD {s['max_dd_R']:.1f}R")

    variant("F_costs_1pt_per_fill", {"slippage_ticks": 4.0})
    variant("G_simple_exit", {"trail_atr": 0.0})
    variant("G2_simple_exit_costs_1pt", {"trail_atr": 0.0, "slippage_ticks": 4.0})
    variant("H_no_gap_adjust", {"noise_gap_adjust": False})

    # ---------- I. Filters one by one (what each rule adds) ----------
    c_s = bars["close"]
    parts = {
        "trend": ((c_s > ind["ma"]) & ind["ma_up"], (c_s < ind["ma"]) & ind["ma_down"]),
        "breakout": (c_s > ind["hh"], c_s < ind["ll"]),
        "er": (ind["er"] > base["er_min"], ind["er"] > base["er_min"]),
        "noise": (c_s > ind["upper"], c_s < ind["lower"]),
    }
    ablation = {}
    for drop in [None] + list(parts.keys()):
        lo = pd.Series(True, index=bars.index)
        sh = pd.Series(True, index=bars.index)
        for name, (l_cond, s_cond) in parts.items():
            if name == drop:
                continue
            lo = lo & l_cond.fillna(False)
            sh = sh & s_cond.fillna(False)
        lo = lo.to_numpy(dtype=bool)
        sh = sh.to_numpy(dtype=bool)
        both = lo & sh
        lo = lo & ~both
        sh = sh & ~both
        s_dir = np.zeros(len(bars), dtype=np.int64)
        s_dir[1:][lo[:-1]] = 1
        s_dir[1:][sh[:-1]] = -1
        a_trades = engine.sequence_trades(s_dir, candidates, table, lookup)
        s = summarize(a_trades, bars.index, market["point_value"])
        name = "all_rules" if drop is None else f"without_{drop}"
        ablation[name] = {x: s.get(x) for x in ("trades", "total_R", "mean_R", "t_stat", "profit_factor")}
    results["I_rule_by_rule"] = ablation
    log(f"I ablation: {ablation}")

    results["seconds"] = round(time.time() - t0, 1)
    with open(out_dir / "results.json", "w") as f:
        json.dump(results, f, indent=2, default=str)
    log(f"done in {results['seconds']} s")


if __name__ == "__main__":
    main()
