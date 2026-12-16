"""Step j09: independent check of POC, TPO POC, reaction candle and the reaction trade (stop under L, target H), longs, plain loops."""
import json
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
meta, ev, pnl = z["meta"], z["ev"], z["pnl"]
chosen = set(np.random.default_rng(8).choice(z["days"], 25, replace=False).tolist())
res = defaultdict(int)
for day, b in B.iter_days(market):
    if day not in chosen:
        continue
    ts, o, h, l, c, bv, av = [b[x].tolist() for x in ["ts", "o", "h", "l", "c", "bv", "av"]]
    n = len(ts)
    end = day * B.DAY_NS + config.SETUP_END * B.MIN_NS
    flat = day * B.DAY_NS + config.FLAT * B.MIN_NS
    for q in np.flatnonzero((meta[:, 0] == day) & (meta[:, 1] == 1) & (meta[:, 3] == 3) & (meta[:, 2] <= 2)):
        span = int(meta[q, 2]) * B.MIN_NS
        L, H, a, e, ic = [int(v) for v in ev[q, :5]]
        S = H - L
        vol = defaultdict(float)
        letters = defaultdict(set)
        ext = {}
        for j in range(a, e + 1):
            v = bv[j] + av[j]
            if cfg["method"] == 3:
                vol[l[j] // row] += bv[j]
                vol[h[j] // row] += av[j]
            else:
                # list the prices visited: open -> far extreme -> close
                if l[j] <= o[j] <= h[j] and c[j] in (l[j], h[j]):
                    if c[j] == l[j] and c[j] != h[j]:
                        path = list(range(o[j], h[j] + 1)) + list(range(h[j] - 1, l[j] - 1, -1))
                    else:
                        path = list(range(o[j], l[j] - 1, -1)) + list(range(l[j] + 1, h[j] + 1))
                else:
                    path = list(range(l[j], h[j] + 1))
                for p in path:
                    vol[p // row] += v / len(path)
            key = ts[j] // span
            lo, hi = ext.get(key, (l[j], h[j]))
            ext[key] = (min(lo, l[j]), max(hi, h[j]))
        for key, (lo, hi) in ext.items():
            for r in range(lo // row, hi // row + 1):
                letters[r].add(key)
        top = max(vol.values())
        poc = min(r for r in vol if vol[r] >= top - 1e-6)
        mine = (H - (poc * row + (row - 1) / 2)) / S
        res["legs"] += 1
        res["same_poc"] += abs(mine - ev[q, 6]) < 1e-9
        most = max(len(s) for s in letters.values())
        best = [(H - (r * row + (row - 1) / 2)) / S for r in letters if len(letters[r]) == most]
        res["same_tpo_poc"] += min(abs(x - ev[q, 11]) for x in best) < 1e-9
        zone = [len(letters[r]) for r in letters if 0.62 <= (H - (r * row + (row - 1) / 2)) / S <= 0.79]
        res["same_tpo_min"] += (min(zone) if zone else 1e9) == ev[q, 12]
        # reaction
        it = None
        for j in range(ic, n):
            if ts[j] >= ts[ic] + 60 * B.MIN_NS or ts[j] >= end or h[j] > H:
                break
            if l[j] <= H - 0.62 * S:
                it = j
                break
        trade = None
        if it is not None:
            keys = sorted(set(t // span for t in ts[it:min(n, it + 400000)]))[:config.REACTION_CANDLES]
            pos = {}
            for j in range(n):
                pos.setdefault(ts[j] // span, []).append(j)
            for key in keys:
                J = pos[key]
                if (key + 1) * span >= end:
                    break
                if any((l[j] < H - 0.886 * S or h[j] > H) for j in J if j >= it):
                    break
                lo, hi, op, cl = min(l[j] for j in J), max(h[j] for j in J), o[J[0]], c[J[-1]]
                if cl < H - 0.79 * S:
                    break
                if lo <= H - 0.62 * S and cl > op and cl - lo >= 0.5 * (hi - lo) and cl <= H - 0.5 * S:
                    f = next(j for j in range(J[-1] + 1, n) if ts[j] >= (key + 1) * span + 100_000_000)
                    entry = o[f] + 1
                    stop = entry - max(entry - (L - 2), int(np.ceil(0.5 * ev[q, 5])), 4)
                    if H - entry >= 4:
                        for j in range(f, n):
                            if j > f and ts[j] >= flat:
                                trade = o[j] - 1 - entry
                                break
                            if l[j] <= stop:
                                trade = (min(stop, o[j]) if j > f else stop) - 1 - entry
                                break
                            if j > f and h[j] > H:
                                trade = H - entry
                                break
                    break
        p = pnl[q, 2, 1]
        if trade is not None or np.isfinite(p):
            res["reaction_trades"] += 1
            res["same_reaction_trades"] += trade is not None and np.isfinite(p) and trade == p
res = {k: int(v) for k, v in res.items()}
json.dump(res, open(os.path.join(config.OUT, "%s_recode_profile.json" % market), "w"))
print(market, res)
