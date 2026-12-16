"""
Entries and exits on the range bars, longs only (shorts use the flipped market).

Entries: 0 mid    buy limit at 70.5 %
         1 poc    buy limit at the POC of the leg, only if the POC is in 62-79 %
         2 react  market order 100 ms after the close of the reaction candle, + 1 tick
Limit orders are placed when the leg is confirmed, cancelled after 60 min, above H, or at 15:30.
Fills : a limit needs a trade 1 tick THROUGH its price. Stop and market exits lose 1 tick.
        Stop and target in the same bar = stop. The bar of the fill can hit the stop, not the target.
Mirror: same time, opposite side, same stop and target distances (for the luck test).
"""
import numpy as np
from numba import njit

ENTRIES = ["mid", "poc", "react"]
STOPS = ["leg", "r886", "tight"]
TARGETS = ["r382", "high", "ext27", "ext62", "1R", "2R", "3R"]
EXITS = [s + "_" + t for s in STOPS for t in TARGETS]
NE = len(EXITS)


@njit(cache=True)
def walk(o, h, l, i0, i_flat, entry, d, stop, target):
    """PnL in ticks before commission of one trade (d = +1 long, -1 short), and the exit bar."""
    n = len(o)
    for j in range(i0, n):
        if j >= i_flat and j > i0:
            return d * (o[j] - d - entry), j
        if d == 1:
            if l[j] <= stop:
                px = stop
                if j > i0 and o[j] < stop:
                    px = o[j]
                return px - 1 - entry, j
            if j > i0 and h[j] >= target + 1:
                return target - entry, j
        else:
            if h[j] >= stop:
                px = stop
                if j > i0 and o[j] > stop:
                    px = o[j]
                return entry - (px + 1), j
            if j > i0 and l[j] <= target - 1:
                return entry - target, j
    return d * (o[n - 1] - d - entry), n - 1


@njit(cache=True)
def trades(ts, o, h, l, ev, flat_ts, wait_ns, t_last, delay_ns, z_lo, z_hi, z_mid, invalid):
    """
    ev: rows of legs.events. Returns pnl, mir (ticks, before commission), risk (ticks), exit bar: (events, 3, 21),
    and the fill bar (events, 3).
    """
    ne = len(ev)
    n = len(ts)
    pnl = np.full((ne, 3, 21), np.nan)
    mir = np.full((ne, 3, 21), np.nan)
    risk = np.full((ne, 3, 21), np.nan)
    iex = np.full((ne, 3, 21), -1, np.int64)
    ifill = np.full((ne, 3), -1, np.int64)
    i_flat = np.searchsorted(ts, flat_ts)
    for q in range(ne):
        if np.isnan(ev[q, 4]):
            continue
        L = ev[q, 0]
        H = ev[q, 1]
        S = H - L
        ic = int(ev[q, 4])
        atr = ev[q, 5]
        for en in range(3):
            fill = -1
            entry = 0.0
            if en < 2:
                r = z_mid
                if en == 1:
                    r = ev[q, 6]
                    if not (r >= z_lo and r <= z_hi):
                        continue
                price = np.rint(H - r * S)
                # the order is live from the bar after the confirmation
                for j in range(ic + 1, n):
                    if ts[j] >= ts[ic] + wait_ns or ts[j] >= t_last or h[j] > H:
                        break
                    if l[j] <= price - 1:
                        fill = j
                        break
                entry = price
            else:
                if np.isnan(ev[q, 16]):
                    continue
                # first bar that starts 100 ms after the clock close of the candle
                b = int(ev[q, 16])
                close_ts = ev[q, 24]
                j = b
                while j < n and ts[j] < close_ts + delay_ns:
                    j += 1
                if j >= n or j >= i_flat:
                    continue
                fill = j
                entry = o[j] + 1.0
            if fill < 0 or fill >= i_flat:
                continue
            ifill[q, en] = fill
            for s in range(3):
                if s == 0:
                    stop = L - 2
                elif s == 1:
                    stop = np.floor(H - invalid * S)
                else:
                    if en == 2:
                        stop = ev[q, 17] - 2
                    else:
                        stop = np.floor(H - z_hi * S) - 2
                dist = max(entry - stop, np.ceil(0.5 * atr), 4.0)
                stop = entry - dist
                for t in range(7):
                    if t == 0:
                        tg = np.rint(H - 0.382 * S)
                    elif t == 1:
                        tg = H
                    elif t == 2:
                        tg = np.rint(H + 0.272 * S)
                    elif t == 3:
                        tg = np.rint(H + 0.618 * S)
                    else:
                        tg = entry + np.rint((t - 3) * dist)
                    gain = tg - entry
                    if gain < 4:
                        continue
                    e = s * 7 + t
                    risk[q, en, e] = dist
                    pnl[q, en, e], iex[q, en, e] = walk(o, h, l, fill, i_flat, entry, 1, stop, tg)
                    # mirror: a market entry pays its tick on the other side
                    m_entry = entry
                    if en == 2:
                        m_entry = entry - 2.0
                    mir[q, en, e], _ = walk(o, h, l, fill, i_flat, m_entry, -1, m_entry + dist, m_entry - gain)
    return pnl, mir, risk, iex, ifill


@njit(cache=True)
def first_passage(ts, o, h, l, ev, flat_ts, levels):
    """
    Test without any exit rule: price reaches the retracement r, then does it see H or L first?
    Returns (events, levels): mark in units of the leg size, (exit price - level) / S, nan if r is not reached
    before H; and won = 1 if H came first, 0 if L, -1 if 15:55 came first.
    A random walk gives a mean of 0 and P(H first) = 1 - r.
    """
    n = len(ts)
    i_flat = min(np.searchsorted(ts, flat_ts), n - 1)
    gain = np.full((len(ev), len(levels)), np.nan)
    won = np.full((len(ev), len(levels)), np.nan)
    itou = np.full((len(ev), len(levels)), -1, np.int64)
    for q in range(len(ev)):
        if np.isnan(ev[q, 4]):
            continue
        L = ev[q, 0]
        H = ev[q, 1]
        S = H - L
        ic = int(ev[q, 4])
        for v in range(len(levels)):
            p = H - levels[v] * S
            if l[ic] <= p:
                continue            # already beyond when the leg is confirmed
            it = -1
            for j in range(ic + 1, i_flat):
                if h[j] >= H:
                    break
                if l[j] <= p:
                    it = j
                    break
            if it < 0:
                continue
            itou[q, v] = it
            ref = min(p, float(h[it]))
            x = float(o[i_flat])
            w = -1.0
            for j in range(it, i_flat):
                if l[j] <= L:
                    x = L
                    w = 0.0
                    break
                if j > it and h[j] >= H:
                    x = H
                    w = 1.0
                    break
            gain[q, v] = (x - ref) / S
            won[q, v] = w
    return gain, won, itou
