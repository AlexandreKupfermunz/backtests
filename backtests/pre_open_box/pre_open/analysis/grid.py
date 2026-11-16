"""
Grid search: candle size x exit model x filter combination.

How it stays fast:
- With "first breakout only", the candidate trade of a day does not depend
  on the filters. So we simulate each (candle size, exit) only ONCE per day.
- A filter combination is then just a mask on the days.
  The stats of ALL combinations are computed with a few matrix products.

For each trade we also simulate the MIRROR trade (same time, same risk,
opposite direction). The null test uses it to measure how good the best
config looks when the direction is pure chance.
"""
from dataclasses import dataclass

import numpy as np
import pandas as pd

from pre_open.execution.simulator import compute_risk, run_exit
from pre_open.features.filters import FILTER_NAMES, FILTER_IS_DIRECTIONAL


@dataclass
class SimResult:
    r_actual: np.ndarray    # (n_exits, n_days) R multiple, NaN = no trade
    r_mirror: np.ndarray    # (n_exits, n_days)
    pts_actual: np.ndarray  # (n_exits, n_days) net points per contract
    reason: np.ndarray      # (n_exits, n_days) exit reason code
    exit_bar: np.ndarray    # (n_exits, n_days)
    risk: np.ndarray        # (n_exits, n_days) initial risk in points


def simulate_all_exits(cands, exits, market):
    n_exits = len(exits)
    n_days = len(cands.days)
    r_actual = np.full((n_exits, n_days), np.nan, dtype=np.float32)
    r_mirror = np.full((n_exits, n_days), np.nan, dtype=np.float32)
    pts_actual = np.full((n_exits, n_days), np.nan, dtype=np.float32)
    reason = np.zeros((n_exits, n_days), dtype=np.int8)
    exit_bar = np.full((n_exits, n_days), -1, dtype=np.int64)
    risks = np.full((n_exits, n_days), np.nan, dtype=np.float32)

    mirror_dir, mirror_fill = cands.mirror()
    comm = market.commission_points
    for e, cfg in enumerate(exits):
        risk = compute_risk(cfg, cands.direction, cands.entry_fill, cands.extra)
        flat = cands.flat_bar(cfg.flat_time)
        profit, xbar, why = run_exit(cfg, market.price_arrays, cands.entry_bar, flat, cands.last_bar,
                                     cands.direction, cands.entry_fill, risk, market.slip)
        profit_m, _, _ = run_exit(cfg, market.price_arrays, cands.entry_bar, flat, cands.last_bar,
                                  mirror_dir, mirror_fill, risk, market.slip)
        net = profit - comm
        r_actual[e] = net / risk
        r_mirror[e] = (profit_m - comm) / risk
        pts_actual[e] = net
        reason[e] = why
        exit_bar[e] = xbar
        risks[e] = risk
    return SimResult(r_actual, r_mirror, pts_actual, reason, exit_bar, risks)


# ---------------------------------------------------------------- filter combinations

def build_filter_sets():
    """No filter, every single filter, every pair of filters."""
    n = len(FILTER_NAMES)
    first = [-1]
    second = [-1]
    for i in range(n):
        first.append(i)
        second.append(-1)
    for i in range(n):
        for j in range(i + 1, n):
            first.append(i)
            second.append(j)
    first = np.array(first)
    second = np.array(second)
    names = []
    for a, b in zip(first, second):
        if a < 0:
            names.append("none")
        elif b < 0:
            names.append(FILTER_NAMES[a])
        else:
            names.append(FILTER_NAMES[a] + " & " + FILTER_NAMES[b])
    return first, second, names


def filter_pass(states, direction, has_trade):
    """(n_filters, n_days) bool. Directional filter passes if state == trade direction."""
    st = states.T
    d = direction[None, :]
    passed = np.where(FILTER_IS_DIRECTIONAL[:, None], st == d, st == 1)
    passed = passed & has_trade[None, :]
    return passed


def filter_set_masks(passed, has_trade, first, second):
    n_sets = len(first)
    n_days = passed.shape[1]
    masks = np.empty((n_sets, n_days), dtype=bool)
    masks[0] = has_trade
    singles = (first >= 0) & (second < 0)
    pairs = (second >= 0)
    masks[singles] = passed[first[singles]]
    masks[pairs] = passed[first[pairs]] & passed[second[pairs]]
    return masks


# ---------------------------------------------------------------- statistics

def masked_sums(masks, r, pts=None):
    """Sums of R over the days of each mask. Returns dict of (n_sets, n_exits) arrays."""
    m = masks.astype(np.float32)
    valid = ~np.isnan(r)
    r0 = np.where(valid, r, 0.0).astype(np.float32)
    out = {
        "count": m @ valid.T.astype(np.float32),
        "sum": m @ r0.T,
        "sumsq": m @ (r0 * r0).T,
    }
    if pts is not None:
        out["wins"] = m @ (r0 > 0).T.astype(np.float32)
        out["gross_win"] = m @ np.maximum(r0, 0.0).T
        out["gross_loss"] = m @ np.minimum(r0, 0.0).T
        out["pts"] = m @ np.where(valid, pts, 0.0).astype(np.float32).T
    return out


def t_stat_from_sums(count, total, sumsq):
    with np.errstate(divide="ignore", invalid="ignore"):
        mean = total / count
        var = (sumsq - count * mean * mean) / (count - 1)
        std = np.sqrt(np.maximum(var, 1e-12))
        t = mean / std * np.sqrt(count)
    return mean, std, t


def stats_table(sums, n_period_days, min_trades):
    count = sums["count"]
    mean, std, t = t_stat_from_sums(count, sums["sum"], sums["sumsq"])
    with np.errstate(divide="ignore", invalid="ignore"):
        win_rate = sums["wins"] / count
        profit_factor = sums["gross_win"] / (-sums["gross_loss"])
        mean_pts = sums["pts"] / count
        daily_mean = sums["sum"] / n_period_days
        daily_var = sums["sumsq"] / n_period_days - daily_mean * daily_mean
        sharpe = daily_mean / np.sqrt(np.maximum(daily_var, 1e-12)) * np.sqrt(252.0)

    set_idx, exit_idx = np.nonzero(count >= min_trades)
    table = pd.DataFrame({
        "filter_set_id": set_idx.astype(np.int32),
        "exit_id": exit_idx.astype(np.int32),
        "trades": count[set_idx, exit_idx].astype(np.int32),
        "win_rate": win_rate[set_idx, exit_idx].astype(np.float32),
        "mean_r": mean[set_idx, exit_idx].astype(np.float32),
        "t_stat": t[set_idx, exit_idx].astype(np.float32),
        "profit_factor": profit_factor[set_idx, exit_idx].astype(np.float32),
        "total_r": sums["sum"][set_idx, exit_idx].astype(np.float32),
        "mean_pts": mean_pts[set_idx, exit_idx].astype(np.float32),
        "total_pts": sums["pts"][set_idx, exit_idx].astype(np.float32),
        "sharpe": sharpe[set_idx, exit_idx].astype(np.float32),
    })
    return table


# ---------------------------------------------------------------- full run

def run_full_grid(market, days, exits, timeframes, min_trades, progress=True):
    """
    Run every (candle size, exit, filter set) on the given days.
    Returns (table, per_tf) where per_tf keeps the per-day arrays of each candle size.
    """
    import time
    from pre_open.pipeline import Candidates

    first, second, _ = build_filter_sets()
    tables = []
    per_tf = {}
    for tf in timeframes:
        clock = time.time()
        cands = Candidates(market, tf, days)
        sim = simulate_all_exits(cands, exits, market)
        passed = filter_pass(cands.states.values, cands.direction, cands.has_trade)
        masks = filter_set_masks(passed, cands.has_trade, first, second)
        sums = masked_sums(masks, sim.r_actual, sim.pts_actual)
        table = stats_table(sums, len(days), min_trades)
        table.insert(0, "tf", np.int16(tf))
        tables.append(table)
        per_tf[tf] = {"cands": cands, "sim": sim}
        if progress:
            n_long = int((cands.direction > 0).sum())
            print("  " + str(tf) + " min candles: " + str(int(cands.has_trade.sum())) + " breakout days ("
                  + str(n_long) + " long), " + str(round(time.time() - clock, 1)) + " s")
    return pd.concat(tables, ignore_index=True), per_tf
