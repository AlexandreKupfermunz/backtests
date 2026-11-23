"""
Exit engine: simulates every exit configuration for every event, long and short.

Trick for the short side: we flip the prices (x -> -x). Then a short is a long on the flipped
prices, and one piece of code handles both sides.
    long : best price = high, worst = low, open = open
    short: best price = -low, worst = -high, open = -open

Rules inside one bar (the order of high and low inside a range bar is unknown):
    1) stop, with the level set by the PREVIOUS bars  -> fill = min(stop, open) - 1 tick
    2) TP (limit), the bar must trade 1 tick through   -> fill = TP
    3) only then: update the best price, the trailing stop, the step stop, the breakeven
Time exit: open of the first bar at or after T0 + cap, minus 1 tick (or the last close of the day).
Result = fill - entry, in ticks (gross, before commission). Entry = P0 + 1 tick (long).
"""
import numpy as np
from numba import njit, prange

import common as C

FAM_FIXED = 1
FAM_TP_TRAIL = 2
FAM_TRAIL = 3
FAM_STEP = 4
FAM_BE = 5
FAM_TIME = 6
FAM_NAMES = {1: "F1_fixed", 2: "F2_tp_trail", 3: "F3_trail", 4: "F4_step", 5: "F5_breakeven", 6: "F6_time"}
if C.HORIZON == "60min":
    GRID = {"NQ": [40, 60, 80, 120, 160, 240], "ES": [10, 16, 24, 32, 48, 64]}
    TIME_CAPS = [900, 1800, 2700, 3600]
else:
    GRID = {"NQ": [12, 16, 24, 32, 48, 60], "ES": [3, 4, 6, 8, 12, 16]}
    TIME_CAPS = [30, 60, 120, 180]
MAX_CAP_S = TIME_CAPS[-1]
NONE = 0


def make_configs(market):
    """Returns a list of dicts: fam, tp, sl, trail, step, be, cap_s."""
    G = GRID[market]
    cfgs = []
    for tp in G:
        for sl in G:
            cfgs.append({"fam": FAM_FIXED, "tp": tp, "sl": sl, "trail": NONE, "step": NONE, "be": NONE, "cap_s": MAX_CAP_S})
    for tp in G:
        for tr in G:
            cfgs.append({"fam": FAM_TP_TRAIL, "tp": tp, "sl": NONE, "trail": tr, "step": NONE, "be": NONE, "cap_s": MAX_CAP_S})
    for tr in G:
        cfgs.append({"fam": FAM_TRAIL, "tp": NONE, "sl": NONE, "trail": tr, "step": NONE, "be": NONE, "cap_s": MAX_CAP_S})
    for d in G:
        half = int(round(d / 2))
        for st in [half, d]:
            cfgs.append({"fam": FAM_STEP, "tp": NONE, "sl": d, "trail": NONE, "step": st, "be": NONE, "cap_s": MAX_CAP_S})
    for tp in G:
        for sl in G:
            cfgs.append({"fam": FAM_BE, "tp": tp, "sl": sl, "trail": NONE, "step": NONE, "be": int(round(tp / 2)), "cap_s": MAX_CAP_S})
    for cap in TIME_CAPS:
        cfgs.append({"fam": FAM_TIME, "tp": NONE, "sl": NONE, "trail": NONE, "step": NONE, "be": NONE, "cap_s": cap})
    for i, c in enumerate(cfgs):
        c["id"] = i
        c["name"] = config_name(c)
    return cfgs


def config_name(c):
    f = c["fam"]
    if f == FAM_FIXED:
        return f"F1 TP{c['tp']} SL{c['sl']}"
    if f == FAM_TP_TRAIL:
        return f"F2 TP{c['tp']} TR{c['trail']}"
    if f == FAM_TRAIL:
        return f"F3 TR{c['trail']}"
    if f == FAM_STEP:
        return f"F4 SL{c['sl']} STEP{c['step']}"
    if f == FAM_BE:
        return f"F5 TP{c['tp']} SL{c['sl']} BE{c['be']}"
    return f"F6 T{c['cap_s']}"


def config_arrays(cfgs):
    out = {}
    for k in ["fam", "tp", "sl", "trail", "step", "be", "cap_s"]:
        out[k] = np.array([c[k] for c in cfgs], dtype=np.int64)
    return out


@njit(cache=True)
def one_trade(op, hi, lo, cl, ts, j0, end, t0, fam, tp, sl, trail, step, be, cap_ns):
    """Long logic on (possibly flipped) prices. Returns (gross ticks, exit time - t0 in seconds)."""
    p0 = op[j0]
    entry = p0 + 1
    big = 1 << 40
    if fam == 1 or fam == 5:
        stop = entry - sl
    elif fam == 2 or fam == 3:
        stop = entry - trail
    elif fam == 4:
        stop = entry - sl
    else:
        stop = -big
    if tp > 0:
        target = entry + tp
    else:
        target = big
    best = entry
    j = j0
    while j < end and ts[j] < t0 + cap_ns:
        if lo[j] <= stop:
            fill = stop
            if op[j] < fill:
                fill = op[j]
            fill = fill - 1
            return fill - entry, (ts[j] - t0) / 1e9
        if hi[j] >= target + 1:
            return target - entry, (ts[j] - t0) / 1e9
        if hi[j] > best:
            best = hi[j]
            if fam == 2 or fam == 3:
                if best - trail > stop:
                    stop = best - trail
            elif fam == 4:
                n_steps = (best - entry) // step
                new_stop = entry - sl + n_steps * step
                if new_stop > stop:
                    stop = new_stop
            elif fam == 5:
                if best >= entry + be and entry > stop:
                    stop = entry
        j = j + 1
    if j < end:
        fill = op[j] - 1
        return fill - entry, (ts[j] - t0) / 1e9
    fill = cl[end - 1] - 1
    return fill - entry, (ts[end - 1] - t0) / 1e9


@njit(parallel=True, cache=True)
def simulate_core(o, h, l, c, fo, fh, fl, fc, ts, entry_idx, day_end, fam, tp, sl, trail, step, be, cap_s):
    """fo, fh, fl, fc = flipped prices for the short side (-o, -l, -h, -c), made once outside."""
    n = len(entry_idx)
    m = len(fam)
    gross = np.zeros((2, n, m), dtype=np.int16)
    exit_ds = np.zeros((2, n, m), dtype=np.int32)          # exit time after T0, in tenths of a second
    for e in prange(n):
        j0 = entry_idx[e]
        end = day_end[e]
        t0 = ts[j0]
        for side in range(2):
            if side == 0:
                op = o
                hi = h
                lo = l
                cl = c
            else:
                op = fo
                hi = fh
                lo = fl
                cl = fc
            for k in range(m):
                g, sec = one_trade(op, hi, lo, cl, ts, j0, end, t0, fam[k], tp[k], sl[k], trail[k],
                                   step[k], be[k], cap_s[k] * 1_000_000_000)
                if g > 32000:
                    g = 32000
                if g < -32000:
                    g = -32000
                gross[side, e, k] = g
                exit_ds[side, e, k] = int(sec * 10.0)
    return gross, exit_ds


def simulate(sess, entry_idx, day_end, cfg_arrays):
    """gross[side, event, config] (side 0 = long, 1 = short), exit time in tenths of a second."""
    o = sess["o"].astype(np.int64)
    h = sess["h"].astype(np.int64)
    l = sess["l"].astype(np.int64)
    c = sess["c"].astype(np.int64)
    a = cfg_arrays
    return simulate_core(o, h, l, c, -o, -l, -h, -c, sess["ts"], entry_idx.astype(np.int64),
                         day_end.astype(np.int64), a["fam"], a["tp"], a["sl"], a["trail"], a["step"],
                         a["be"], a["cap_s"])
