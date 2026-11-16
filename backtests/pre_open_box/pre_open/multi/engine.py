"""
Numba engines of the multi-market study. All prices in TICKS.

1. find_breakouts: first candle (anchored at the open) that closes outside the box. One try per day.
2. simulate_targets: ONE walk per trade gives the result of every target at once (fixed stop).
   Same conservative rules as pre_open/execution/simulator.py, bar by bar:
     time exit first (at the bar open, minus slippage), then the stop (if the bar opens beyond the stop,
     fill at the open; minus slippage), then the targets (limit orders: no slippage).
     If the stop and a target are touched in the same bar, the stop counts.
   For a target T the trade ends at the first bar where T is reached, unless the stop or the time exit
   comes first. Walking on after a target is reached only serves the farther targets.
3. clock candles and Wilder ATR(14) for the ATR stops (value of the last candle CLOSED at the signal).
"""
import numpy as np
from numba import njit, prange

INF = 1e18


@njit(cache=True)
def find_breakouts(ts, o, h, l, c, i_box, i_open, i_sig, i_last, open_ns, last_sig_ns, width_ns):
    n = i_box.shape[0]
    direction = np.zeros(n, dtype=np.int64)
    entry_bar = np.full(n, -1, dtype=np.int64)
    entry_raw = np.full(n, np.nan)
    signal_end = np.zeros(n, dtype=np.int64)
    box_high = np.full(n, np.nan)
    box_low = np.full(n, np.nan)
    sig_high = np.full(n, np.nan)
    sig_low = np.full(n, np.nan)
    sig_close = np.full(n, np.nan)
    for j in range(n):
        if i_open[j] <= i_box[j]:
            continue
        bh = -INF
        bl = INF
        for i in range(i_box[j], i_open[j]):
            if h[i] > bh:
                bh = h[i]
            if l[i] < bl:
                bl = l[i]
        box_high[j] = bh
        box_low[j] = bl
        a = i_open[j]
        b = i_sig[j]
        if b <= a:
            continue
        cur_k = -1
        ch = -INF
        cl = INF
        cc = 0.0
        found = False
        i = a
        while i <= b:
            if i < b:
                k = (ts[i] - open_ns[j]) // width_ns
            else:
                k = -2   # end of the signal window: close the last candle
            if k != cur_k:
                if cur_k >= 0:
                    end = open_ns[j] + (cur_k + 1) * width_ns
                    if end <= last_sig_ns[j]:
                        d = 0
                        if cc > bh:
                            d = 1
                        elif cc < bl:
                            d = -1
                        if d != 0:
                            if i <= i_last[j] and i < ts.shape[0]:
                                direction[j] = d
                                entry_bar[j] = i
                                entry_raw[j] = o[i]
                                signal_end[j] = end
                                sig_high[j] = ch
                                sig_low[j] = cl
                                sig_close[j] = cc
                            found = True
                            break
                if i == b:
                    break
                cur_k = k
                ch = h[i]
                cl = l[i]
            else:
                if h[i] > ch:
                    ch = h[i]
                if l[i] < cl:
                    cl = l[i]
            cc = c[i]
            i += 1
    return direction, entry_bar, entry_raw, signal_end, box_high, box_low, sig_high, sig_low, sig_close


@njit(cache=True)
def _walk(o, h, l, c, start, flat_bar, last_bar, direction, entry, risk, targets, slip, out_profit, out_bar):
    """Fills out_profit[t] / out_bar[t] for every target t, and the 'no target' result in the last slot."""
    n_t = targets.shape[0]
    stop = -risk
    hit_bar = np.full(n_t, -1, dtype=np.int64)
    end_profit = 0.0
    end_bar = last_bar
    i = start
    ended = False
    while i <= last_bar:
        if i >= flat_bar:
            if direction > 0:
                end_profit = o[i] - entry - slip
            else:
                end_profit = entry - o[i] - slip
            end_bar = i
            ended = True
            break
        if direction > 0:
            worst = l[i] - entry
            best = h[i] - entry
            open_p = o[i] - entry
        else:
            worst = entry - h[i]
            best = entry - l[i]
            open_p = entry - o[i]
        if worst <= stop:
            fill = stop
            if open_p < stop:
                fill = open_p
            end_profit = fill - slip
            end_bar = i
            ended = True
            break
        all_hit = True
        for t in range(n_t):
            if hit_bar[t] < 0:
                if best >= targets[t] * risk:
                    hit_bar[t] = i
                else:
                    all_hit = False
        i += 1
    if not ended:
        if direction > 0:
            end_profit = c[last_bar] - entry - slip
        else:
            end_profit = entry - c[last_bar] - slip
        end_bar = last_bar
    for t in range(n_t):
        if hit_bar[t] >= 0:
            out_profit[t] = targets[t] * risk
            out_bar[t] = hit_bar[t]
        else:
            out_profit[t] = end_profit
            out_bar[t] = end_bar
    out_profit[n_t] = end_profit
    out_bar[n_t] = end_bar


@njit(parallel=True, cache=True)
def simulate_targets(o, h, l, c, entry_bar, flat_bar, last_bar, direction, entry_fill, risk, targets, slip):
    """profit (ticks) and exit bar, shape (n_trades, n_targets + 1). Last column = no target."""
    n = entry_bar.shape[0]
    n_t = targets.shape[0]
    profit = np.full((n, n_t + 1), np.nan)
    exit_bar = np.full((n, n_t + 1), -1, dtype=np.int64)
    for k in prange(n):
        if entry_bar[k] < 0 or direction[k] == 0:
            continue
        if not (risk[k] > 0.0):
            continue
        _walk(o, h, l, c, entry_bar[k], flat_bar[k], last_bar[k], direction[k], entry_fill[k], risk[k],
              targets, slip, profit[k], exit_bar[k])
    return profit, exit_bar


@njit(cache=True)
def clock_candle_atr(ts, h, l, c, width_ns, length):
    """Candles on the clock grid (floor of time to width). Returns candle end times and Wilder ATR."""
    n = ts.shape[0]
    n_c = 0
    prev = -1
    for i in range(n):
        k = ts[i] // width_ns
        if k != prev:
            n_c += 1
            prev = k
    end = np.zeros(n_c, dtype=np.int64)
    atr = np.full(n_c, np.nan)
    j = -1
    prev = -1
    ch = 0.0
    cl = 0.0
    cc = 0.0
    prev_close = np.nan
    value = np.nan
    count = 0
    for i in range(n + 1):
        if i < n:
            k = ts[i] // width_ns
        else:
            k = -5
        if k != prev:
            if j >= 0:
                tr = ch - cl
                if prev_close == prev_close:
                    if abs(ch - prev_close) > tr:
                        tr = abs(ch - prev_close)
                    if abs(cl - prev_close) > tr:
                        tr = abs(cl - prev_close)
                count += 1
                if count == 1:
                    value = tr
                else:
                    value = value + (tr - value) / length
                atr[j] = value
                prev_close = cc
            if i == n:
                break
            j += 1
            prev = k
            end[j] = (k + 1) * width_ns
            ch = h[i]
            cl = l[i]
        else:
            if h[i] > ch:
                ch = h[i]
            if l[i] < cl:
                cl = l[i]
        cc = c[i]
    return end, atr


def value_at(end, values, times):
    """Value of the last candle with end <= time (no look-ahead). NaN if none."""
    pos = np.searchsorted(end, times, side="right") - 1
    out = np.full(len(times), np.nan)
    ok = pos >= 0
    out[ok] = values[pos[ok]]
    return out
