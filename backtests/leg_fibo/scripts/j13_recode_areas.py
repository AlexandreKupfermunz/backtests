"""Step j13: independent check of the previous legs and of their value areas (plain loops, 20 random days, 1 min, k = 3)."""
import os
import sys
from collections import defaultdict

import numpy as np

import _paths  # noqa: F401
import config
from lib import bars as B

market = sys.argv[1]
cfg = config.MARKETS[market]
row = cfg["row"]
z = np.load(os.path.join(config.WORK, "events_%s.npz" % market))
pr = np.load(os.path.join(config.WORK, "previous_%s.npz" % market))
meta, ev = z["meta"], z["ev"]
chosen = set(np.random.default_rng(21).choice(z["days"], 20, replace=False).tolist())
same = total = 0
for day, b in B.iter_days(market):
    if day not in chosen:
        continue
    ts, o, h, l, c, bv, av = [b[x].tolist() for x in ["ts", "o", "h", "l", "c", "bv", "av"]]
    n = len(ts)
    cd = []
    for j in range(n):
        m = ts[j] // B.MIN_NS
        if not cd or cd[-1][0] != m:
            cd.append([m, h[j], l[j], c[j], j])
        cd[-1][1] = max(cd[-1][1], h[j])
        cd[-1][2] = min(cd[-1][2], l[j])
        cd[-1][3] = c[j]
    tr = [cd[0][1] - cd[0][2]]
    for i in range(1, len(cd)):
        tr.append(max(cd[i][1], cd[i - 1][3]) - min(cd[i][2], cd[i - 1][3]))
    atr = []
    i = 0
    for j in range(n):
        if i + 1 < len(cd) and j >= cd[i + 1][4]:
            i += 1
        atr.append(sum(tr[i - 14:i]) / 14 if i >= 14 else None)
    # pivots: (bar, kind)
    pivots = []
    s = next(j for j in range(n) if atr[j] is not None)
    hi = lo = s
    mode = None
    for j in range(s + 1, n):
        d = 3 * atr[j]
        if mode is None:
            hi = j if h[j] > h[hi] else hi
            lo = j if l[j] < l[lo] else lo
            if h[hi] - l[j] >= d and hi < j:
                pivots.append(hi)
                mode, lo = "down", j
            elif h[j] - l[lo] >= d and lo < j:
                pivots.append(lo)
                mode, hi = "up", j
        elif mode == "up":
            if h[j] > h[hi]:
                hi = j
            elif h[hi] - l[j] >= d:
                pivots.append(hi)
                mode, lo = "down", j
        else:
            if l[j] < l[lo]:
                lo = j
            elif h[j] - l[lo] >= d:
                pivots.append(lo)
                mode, hi = "up", j
    areas = {}

    def area(a, e):
        if (a, e) in areas:
            return areas[(a, e)]
        vol = defaultdict(float)
        for j in range(a, e + 1):
            v = bv[j] + av[j]
            if cfg["method"] == 3:
                vol[l[j] // row] += bv[j]
                vol[h[j] // row] += av[j]
                continue
            if l[j] <= o[j] <= h[j] and c[j] in (l[j], h[j]):
                if c[j] == l[j] and c[j] != h[j]:
                    path = list(range(o[j], h[j] + 1)) + list(range(h[j] - 1, l[j] - 1, -1))
                else:
                    path = list(range(o[j], l[j] - 1, -1)) + list(range(l[j] + 1, h[j] + 1))
            else:
                path = list(range(l[j], h[j] + 1))
            for p in path:
                vol[p // row] += v / len(path)
        first, last = min(l[a:e + 1]) // row, max(h[a:e + 1]) // row
        top = max(vol.values())
        x = y = min(r for r in vol if vol[r] >= top - 1e-6)
        acc = vol[x]
        total_v = sum(vol.values())
        while acc < 0.7 * total_v:
            up = vol.get(y + 1, 0.0) if y + 1 <= last else -1
            dn = vol.get(x - 1, 0.0) if x - 1 >= first else -1
            if up >= dn:
                y += 1
                acc += up
            else:
                x -= 1
                acc += dn
        areas[(a, e)] = (x * row, y * row + row - 1)
        return areas[(a, e)]

    for q in np.flatnonzero((meta[:, 0] == day) & (meta[:, 2] == 1) & (meta[:, 3] == 3)):
        side = int(meta[q, 1])
        start = int(ev[q, 2])
        L, H = side * ev[q, 0], side * ev[q, 1]
        e1, e2 = sorted([H + 0.62 * (L - H), H + 0.79 * (L - H)])
        before = [p for p in pivots if p <= start]
        mine = []
        for x in range(3):
            if len(before) >= x + 2:
                a, e = before[-2 - x], before[-1 - x]
                u, v = area(a, e)
                mine.append(max(0, min(v, e2) - max(u, e1)) / (e2 - e1))
        ref = [x for x in pr["cover"][q] if np.isfinite(x)]
        total += 1
        if len(ref) == len(mine) and all(abs(x - y) < 1e-6 for x, y in zip(ref, mine)):
            same += 1
print(market, "legs", total, "identical", same)
