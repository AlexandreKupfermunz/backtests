"""
Round 2 helpers: periods, partial exits, mean reversion trades.
Same timing rules as lib/engine.py (signal at bar close, entry at next bar open,
stop fixed inside a bar, stop checked before target in the same bar).
"""
import numpy as np
import pandas as pd

PERIODS = [
    ("discovery", "2024-03-04", "2025-08-25"),
    ("validation", "2025-08-26", "2026-06-23"),
    ("holdout", "2026-06-24", "2026-12-31"),
]


def period_of(timestamps):
    ts = pd.DatetimeIndex(timestamps)
    out = np.full(len(ts), "", dtype=object)
    for name, a, b in PERIODS:
        mask = (ts >= pd.Timestamp(a)) & (ts < pd.Timestamp(b) + pd.Timedelta(days=1))
        out[mask] = name
    return out


def r_stats(r):
    r = np.asarray(r, dtype=float)
    out = {"trades": int(len(r))}
    if len(r) < 2:
        return out
    out["total_R"] = round(float(r.sum()), 2)
    out["mean_R"] = round(float(r.mean()), 4)
    out["t"] = round(float(r.mean() / (r.std(ddof=1) / np.sqrt(len(r)))), 2)
    out["win_rate"] = round(float((r > 0).mean()), 3)
    eq = np.cumsum(r)
    peak = np.maximum.accumulate(np.concatenate(([0.0], eq)))[1:]
    out["max_dd_R"] = round(float((peak - eq).max()), 2)
    k = int(np.ceil(0.05 * len(r)))
    out["total_without_best_5pct"] = round(float(np.sort(r)[:-k].sum()), 2)
    losses = -r[r < 0].sum()
    if losses > 0:
        out["profit_factor"] = round(float(r[r > 0].sum() / losses), 3)
    return out


def simulate_partial(bd, e, direction, flat_idx, at_open, p, tick, commission_pts, target_r, breakeven):
    """
    Two halves. Half A: limit target at +target_r R (fill if price trades 1 tick through) or stop.
    Half B: round-1 trailing stop. If breakeven, the stop of half B moves to entry after A fills.
    Returns R of the whole position (average of the halves, commission counted once per unit).
    """
    slip = p["slippage_ticks"] * tick
    a = bd.atr[e - 1]
    risk = p["stop_atr"] * a
    entry = bd.o[e] + direction * slip
    stop = entry - direction * risk
    target = entry + direction * target_r * risk
    extreme = entry
    last = flat_idx[e]
    last_at_open = at_open[e]
    a_open = True
    a_exit = np.nan
    b_exit = np.nan
    j = e
    while True:
        if j == last and last_at_open:
            px = bd.o[j] - direction * slip
            if a_open:
                a_exit = px
            b_exit = px
            break
        stopped = False
        if direction == 1:
            if bd.o[j] <= stop and j > e:
                px = bd.o[j] - slip
                stopped = True
            elif bd.l[j] <= stop:
                px = stop - slip
                stopped = True
        else:
            if bd.o[j] >= stop and j > e:
                px = bd.o[j] + slip
                stopped = True
            elif bd.h[j] >= stop:
                px = stop + slip
                stopped = True
        if stopped:
            if a_open:
                a_exit = px
            b_exit = px
            break
        if a_open:
            hit = False
            if direction == 1:
                if bd.h[j] >= target + tick:
                    hit = True
            else:
                if bd.l[j] <= target - tick:
                    hit = True
            if hit:
                a_exit = target
                a_open = False
                if breakeven:
                    if direction == 1:
                        if entry > stop:
                            stop = entry
                    else:
                        if entry < stop:
                            stop = entry
        if j == last:
            px = bd.c[j] - direction * slip
            if a_open:
                a_exit = px
            b_exit = px
            break
        if direction == 1:
            if bd.h[j] > extreme:
                extreme = bd.h[j]
            trail = extreme - p["trail_atr"] * bd.atr[j]
            if trail > stop:
                stop = trail
        else:
            if bd.l[j] < extreme:
                extreme = bd.l[j]
            trail = extreme + p["trail_atr"] * bd.atr[j]
            if trail < stop:
                stop = trail
        j += 1
    pnl_a = direction * (a_exit - entry)
    pnl_b = direction * (b_exit - entry)
    pnl = 0.5 * pnl_a + 0.5 * pnl_b - commission_pts
    return pnl / risk


def simulate_mr(bd, e, direction, stop_dist, target, flat_idx, at_open, tick, commission_pts, slip_ticks, hold_bars):
    """
    Mean reversion trade. direction = +1 long, -1 short.
    stop_dist: distance entry -> stop (points). target: absolute price (limit).
    Returns (exit_bar, R, pnl_pts, reason) or None if the target is on the wrong side.
    """
    slip = slip_ticks * tick
    entry = bd.o[e] + direction * slip
    if direction == 1:
        if target <= entry:
            return None
    else:
        if target >= entry:
            return None
    stop = entry - direction * stop_dist
    last = flat_idx[e]
    last_at_open = at_open[e]
    time_bar = e + hold_bars
    j = e
    exit_px = np.nan
    reason = ""
    while True:
        if j == last and last_at_open:
            exit_px = bd.o[j] - direction * slip
            reason = "flat"
            break
        if j >= time_bar and bd.day[j] == bd.day[e]:
            exit_px = bd.o[j] - direction * slip
            reason = "time"
            break
        if direction == 1:
            if bd.o[j] <= stop and j > e:
                exit_px = bd.o[j] - slip
                reason = "stop_gap"
                break
            if bd.l[j] <= stop:
                exit_px = stop - slip
                reason = "stop"
                break
            if bd.o[j] >= target and j > e:
                exit_px = bd.o[j]
                reason = "target_gap"
                break
            if bd.h[j] >= target + tick:
                exit_px = target
                reason = "target"
                break
        else:
            if bd.o[j] >= stop and j > e:
                exit_px = bd.o[j] + slip
                reason = "stop_gap"
                break
            if bd.h[j] >= stop:
                exit_px = stop + slip
                reason = "stop"
                break
            if bd.o[j] <= target and j > e:
                exit_px = bd.o[j]
                reason = "target_gap"
                break
            if bd.l[j] <= target - tick:
                exit_px = target
                reason = "target"
                break
        if j == last:
            exit_px = bd.c[j] - direction * slip
            reason = "flat"
            break
        j += 1
    pnl = direction * (exit_px - entry) - commission_pts
    return j, pnl / stop_dist, pnl, reason
