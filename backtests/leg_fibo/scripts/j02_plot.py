"""Step j02: pictures of legs with a reaction near the POC and 70.5 % (discovery only, the future is not used to choose)."""
import os
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

import _paths  # noqa: F401
import config
from lib import bars as B
from lib import legs as G

market = sys.argv[1]
count = int(sys.argv[2])
cfg = config.MARKETS[market]
z = np.load(os.path.join(config.WORK, "events_%s.npz" % market))
meta = z["meta"]
ev = z["ev"]
ref = ((z["period"] == 0) & (meta[:, 2] == 1) & (meta[:, 3] == 3) & (ev[:, 6] >= 0.62) & (ev[:, 6] <= 0.79)
       & (ev[:, 21] == 1) & (ev[:, 22] == 1) & (z["htf_react_ema15"] == 1))
rows = np.flatnonzero(ref)
rows = np.sort(np.random.default_rng(5).choice(rows, count, replace=False))
wanted = {}
for r in rows:
    wanted.setdefault(int(meta[r, 0]), []).append(r)
fig, axes = plt.subplots(2, (count + 1) // 2, figsize=(7 * ((count + 1) // 2), 11))
axes = axes.ravel()
p = 0
for day, b in B.iter_days(market):
    if day not in wanted:
        continue
    for r in wanted[day]:
        ax = axes[p]
        p += 1
        side = int(meta[r, 1])
        x = [b[c] for c in ["ts", "o", "h", "l", "c", "bv", "av"]]
        cd = G.candles(*x, B.MIN_NS)
        t0 = z["t_low"][r] - 8 * B.MIN_NS
        t1 = int(ev[r, 24]) + 25 * B.MIN_NS
        sel = np.flatnonzero((cd[:, 0] > t0) & (cd[:, 0] <= t1))
        for i in sel:
            m = (cd[i, 0] - day * B.DAY_NS) / B.MIN_NS - 1
            color = "#2a9d8f"
            if cd[i, 4] < cd[i, 1]:
                color = "#d1495b"
            ax.plot([m, m], [cd[i, 3] / 4, cd[i, 2] / 4], color=color, lw=1)
            ax.plot([m, m], [cd[i, 1] / 4, cd[i, 4] / 4], color=color, lw=4)
        H = side * ev[r, 1] / 4
        S = side * (ev[r, 1] - ev[r, 0]) / 4
        left = (z["t_low"][r] - day * B.DAY_NS) / B.MIN_NS
        right = (t1 - day * B.DAY_NS) / B.MIN_NS
        ax.axhspan(H - 0.62 * S, H - 0.79 * S, color="#f4a261", alpha=0.25)
        ax.axhline(H - 0.705 * S, color="#e76f51", lw=1, ls="--")
        ax.axhline(H - ev[r, 6] * S, color="black", lw=1.2)
        ax.axhline(H, color="grey", lw=0.8)
        ax.axhline(H - S, color="grey", lw=0.8)
        base, bid, ask = G.profile(*x[1:], int(ev[r, 2]), int(ev[r, 3]), cfg["row"], cfg["method"])
        vol = bid + ask
        ax.barh((base + np.arange(len(vol)) * cfg["row"]) / 4, vol / vol.max() * (right - left) * 0.3, left=left,
                height=cfg["row"] / 4, color="#457b9d", alpha=0.35)
        ax.axvline((ev[r, 24] - day * B.DAY_NS) / B.MIN_NS - 0.5, color="blue", lw=1, ls=":")
        word = "LONG"
        if side == -1:
            word = "SHORT"
        ax.set_title("%s %s, POC a %.0f %%" % (np.datetime64(day, "D"), word, 100 * ev[r, 6]))
fig.suptitle("Orange: 62-79 % zone, dashes 70.5 %, black: POC of the leg, blue dots: close of the reaction")
fig.tight_layout()
fig.savefig(os.path.join(config.OUT, "examples", "%s_exemples.png" % market), dpi=60)
