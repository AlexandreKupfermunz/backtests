"""
Stops that move in STAGES: "when the trade reaches +T R, move the stop to +L R".

A rule is a list of (trigger T, lock L) pairs, in R. After each bar, for every pair whose trigger
has been reached by the best price so far, the stop goes to L (if that is better than the current stop).
The stop never moves back. A moved stop is used from the NEXT bar.

Examples:
    [(2, 1)]                          at +2R the stop goes to +1R            (your idea)
    [(1, 0)]                          breakeven at +1R
    [(1, 0), (2, 1), (3, 2), ...]     a ladder: every +1R, the stop follows 1R behind
    [(1.5, 0), (3, 1.5)]              two stages

Same engine rules as managed_stops.py (conservative): time exit, then stop, then target;
stop and target in the same bar = stop; a bar opening beyond the stop fills at the open;
stops and time exits pay slippage, targets do not.

Several legs (contracts) with their own targets are built in step19 as a weighted average of single legs
that see the same price path. A leg's stop moves when an earlier leg's target is reached, which is the same
as a stage triggered at that target.
"""
import numpy as np
from numba import njit, prange

REASON_STOP = 1
REASON_MOVED_STOP = 2
REASON_TARGET = 3
REASON_TIME = 4
REASON_END_OF_DAY = 5


@njit(cache=True)
def _staged_one(open_, high, low, close, start, flat_bar, last_bar, direction, entry, risk, tp_r,
                trig, lock, slip):
    """Returns (profit points, exit bar, reason, best profit points, worst profit points before the exit)."""
    stop = -risk
    moved = False
    best = 0.0
    worst = 0.0
    n_st = trig.shape[0]
    i = start
    while i <= last_bar:
        if i >= flat_bar:
            if direction > 0:
                p = open_[i] - entry
            else:
                p = entry - open_[i]
            p = p - slip
            if p < worst:
                worst = p
            return p, i, REASON_TIME, best, worst
        if direction > 0:
            worst_bar = low[i] - entry
            best_bar = high[i] - entry
            open_bar = open_[i] - entry
        else:
            worst_bar = entry - high[i]
            best_bar = entry - low[i]
            open_bar = entry - open_[i]
        if worst_bar <= stop:
            fill = stop
            if open_bar < stop:
                fill = open_bar
            p = fill - slip
            if p < worst:
                worst = p
            if moved:
                return p, i, REASON_MOVED_STOP, best, worst
            return p, i, REASON_STOP, best, worst
        if worst_bar < worst:
            worst = worst_bar
        if tp_r > 0.0:
            if best_bar >= tp_r * risk:
                if best_bar > best:
                    best = best_bar
                return tp_r * risk, i, REASON_TARGET, best, worst
        if best_bar > best:
            best = best_bar
        new_stop = stop
        for k in range(n_st):
            if best >= trig[k] * risk:
                level = lock[k] * risk
                if level > new_stop:
                    new_stop = level
        if new_stop > stop:
            stop = new_stop
            moved = True
        i += 1
    if direction > 0:
        p = close[last_bar] - entry
    else:
        p = entry - close[last_bar]
    p = p - slip
    if p < worst:
        worst = p
    return p, last_bar, REASON_END_OF_DAY, best, worst


@njit(parallel=True, cache=True)
def simulate_staged(open_, high, low, close, entry_bar, flat_bar, last_bar, direction, entry_fill, risk,
                    tp_r, trig, lock, slip):
    n = entry_bar.shape[0]
    profit = np.full(n, np.nan)
    exit_bar = np.full(n, -1, dtype=np.int64)
    reason = np.zeros(n, dtype=np.int8)
    best = np.full(n, np.nan)
    worst = np.full(n, np.nan)
    for k in prange(n):
        if entry_bar[k] < 0:
            continue
        if not (risk[k] > 0.0):
            continue
        p, e, r, b, w = _staged_one(open_, high, low, close, entry_bar[k], flat_bar[k], last_bar[k], direction[k],
                                    entry_fill[k], risk[k], tp_r, trig, lock, slip)
        profit[k] = p
        exit_bar[k] = e
        reason[k] = r
        best[k] = b
        worst[k] = w
    return profit, exit_bar, reason, best, worst


def ladder(first_trigger, gap, step, up_to=30.0):
    """Stages: at first_trigger lock first_trigger - gap, then every +step R the lock follows."""
    trig = []
    lock = []
    t = first_trigger
    while t <= up_to + 1e-9:
        trig.append(t)
        lock.append(t - gap)
        t = t + step
    return np.array(trig, dtype=np.float64), np.array(lock, dtype=np.float64)


def stages(pairs):
    """[(trigger, lock), ...] -> two float arrays. Empty list = fixed stop."""
    if len(pairs) == 0:
        return np.zeros(0, dtype=np.float64), np.zeros(0, dtype=np.float64)
    trig = np.array([p[0] for p in pairs], dtype=np.float64)
    lock = np.array([p[1] for p in pairs], dtype=np.float64)
    return trig, lock
