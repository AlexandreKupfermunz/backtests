"""
Step j08: independent check. Everything is written again with plain loops on the raw bars, shorts are coded directly
(no flipped market), for random days. Compared with data_cache/events_<MKT>.npz.
"""
import json
import os
import sys

import numpy as np

import _paths  # noqa: F401
import config
from lib import bars as B

MS = 1_000_000


def check_day(day, b, tf, k, side, row, com):
    ts, o, h, l, c = [b[x].tolist() for x in ["ts", "o", "h", "l", "c"]]
    bv, av = b["bv"].tolist(), b["av"].tolist()
    n = len(ts)
    t0 = day * B.DAY_NS
    span = tf * B.MIN_NS
    groups = []
    for j in range(n):
        key = ts[j] // span
        if not groups or groups[-1]["key"] != key:
            groups.append({"key": key, "a": j, "o": o[j], "h": h[j], "l": l[j]})
        g = groups[-1]
        g["h"] = max(g["h"], h[j])
        g["l"] = min(g["l"], l[j])
        g["c"] = c[j]
        g["b"] = j + 1
    atr = [None] * n
    tr = []
    for i, g in enumerate(groups):
        if i >= 14:
            for j in range(g["a"], g["b"]):
                atr[j] = sum(tr[i - 14:i]) / 14
        r = g["h"] - g["l"]
        if i > 0:
            pc = groups[i - 1]["c"]
            r = max(r, abs(g["h"] - pc), abs(g["l"] - pc))
        tr.append(r)
    # zigzag in real prices: a list of pivots for both directions
    start = next(j for j in range(n) if atr[j] is not None)
    mode = 0
    hi = lo = start
    legs = []
    for j in range(start + 1, n):
        thr = k * atr[j]
        if mode == 0:
            if h[j] > h[hi]:
                hi = j
            if l[j] < l[lo]:
                lo = j
            down = h[hi] - l[j] >= thr and hi < j
            up = h[j] - l[lo] >= thr and lo < j
            if side == 1:
                if down:
                    mode, lo = -1, j
                elif up:
                    mode, hi = 1, j
            else:
                if up:
                    mode, hi = 1, j
                elif down:
                    mode, lo = -1, j
        elif mode == 1:
            if h[j] > h[hi]:
                hi = j
            elif h[hi] - l[j] >= thr:
                if side == 1 and h[hi] - l[lo] >= thr / 0.62:
                    legs.append((lo, hi, j))
                mode, lo = -1, j
        else:
            if l[j] < l[lo]:
                lo = j
            elif h[j] - l[lo] >= thr:
                if side == -1 and h[hi] - l[lo] >= thr / 0.62:
                    legs.append((hi, lo, j))
                mode, hi = 1, j
    out = []
    end = t0 + config.SETUP_END * B.MIN_NS
    flat = t0 + config.FLAT * B.MIN_NS
    for a, z, ic in legs:
        if not (t0 + 480 * B.MIN_NS <= ts[ic] < end):
            continue
        if side == 1:
            A, Z = l[a], h[z]
        else:
            A, Z = h[a], l[z]
        S = abs(Z - A)
        delta = sum(av[j] - bv[j] for j in range(a, z + 1)) * side / max(1, sum(av[j] + bv[j] for j in range(a, z + 1)))
        # limit order at 70.5 %, stop behind the start of the leg, target 38.2 %
        price = side * int(np.rint(side * Z - 0.705 * S))
        res = None
        for j in range(ic + 1, n):
            if ts[j] >= ts[ic] + 60 * B.MIN_NS or ts[j] >= end:
                break
            if (side == 1 and h[j] > Z) or (side == -1 and l[j] < Z):
                break
            if (side == 1 and l[j] <= price - 1) or (side == -1 and h[j] >= price + 1):
                res = j
                break
        pnl = None
        if res is not None:
            dist = max(abs(price - (A - 2 * side)), int(np.ceil(0.5 * atr[ic])), 4)
            stop = price - side * dist
            goal = side * int(np.rint(side * Z - 0.382 * S))
            for j in range(res, n):
                if j > res and ts[j] >= flat:
                    pnl = side * (o[j] - price) - 1
                    break
                if side == 1:
                    if l[j] <= stop:
                        px = stop
                        if j > res:
                            px = min(stop, o[j])
                        pnl = px - 1 - price
                        break
                    if j > res and h[j] > goal:
                        pnl = goal - price
                        break
                else:
                    if h[j] >= stop:
                        px = stop
                        if j > res:
                            px = max(stop, o[j])
                        pnl = price - px - 1
                        break
                    if j > res and l[j] < goal:
                        pnl = price - goal
                        break
        out.append((ts[ic], A, Z, delta, pnl))
    return out


def main():
    market = sys.argv[1]
    cfg = config.MARKETS[market]
    z = np.load(os.path.join(config.WORK, "events_%s.npz" % market))
    meta, ev, pnl, t_conf = z["meta"], z["ev"], z["pnl"], z["t_conf"]
    chosen = set(np.random.default_rng(3).choice(z["days"], 25, replace=False).tolist())
    total = same_leg = same_pnl = trades = 0
    for day, b in B.iter_days(market):
        if day not in chosen:
            continue
        for tf, k in [(1, 3.0), (2, 3.0)]:
            for side in [1, -1]:
                mine = check_day(day, b, tf, k, side, cfg["row"], cfg["commission"])
                rows = np.flatnonzero((meta[:, 0] == day) & (meta[:, 1] == side) & (meta[:, 2] == tf) & (meta[:, 3] == k))
                total += max(len(mine), len(rows))
                for m, r in zip(mine, rows):
                    if m[0] == t_conf[r] and m[1] == side * ev[r, 0] and m[2] == side * ev[r, 1] and abs(m[3] - ev[r, 13]) < 1e-9:
                        same_leg += 1
                    p = pnl[r, 0, 0]
                    if m[4] is not None or np.isfinite(p):
                        trades += 1
                        if m[4] is not None and np.isfinite(p) and m[4] == p:
                            same_pnl += 1
    res = {"legs": total, "identical_legs": same_leg, "trades": trades, "identical_trades": same_pnl}
    json.dump(res, open(os.path.join(config.OUT, "%s_recode_check.json" % market), "w"))
    print(market, res)


main()
