"""
Step s04: pictures of trades of the professor's setting (footprint like Sierra Chart, rows of 1 point on the NQ).

The stack rows are framed in blue, the 5 entry levels are dotted lines, the fill is a triangle.
    results/examples/<MKT>_<date>_<time>.png
Run:  python s04_plot.py NQ [how many]
"""
import json
import os
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

import _paths  # noqa: F401
import config
from lib import grid as G
from lib import trades as T

PROF = {"t": 1, "x": 4.0, "k": 3, "mode": "react_dwell_D1", "expiry": 120, "level": "near", "exit": "zone_2R",
        "vol": "none"}


def rows_of(cd, k, r):
    a = cd["prof_off"][k]
    b = cd["prof_off"][k + 1]
    lv = np.arange(cd["L"][k], cd["H"][k] + 1)
    rid = lv // r
    u = np.unique(rid)
    bid = np.array([cd["prof_bid"][a:b][rid == q].sum() for q in u])
    ask = np.array([cd["prof_ask"][a:b][rid == q].sum() for q in u])
    return u, bid, ask


def imb(bid, ask, x, mv):
    n = len(bid)
    buy = np.zeros(n, bool)
    sell = np.zeros(n, bool)
    for i in range(n):
        above = ask[i + 1] if i + 1 < n else 0.0
        below = bid[i - 1] if i >= 1 else 0.0
        if bid[i] >= mv and bid[i] >= x * above:
            sell[i] = True
        if ask[i] >= mv and ask[i] >= x * below:
            buy[i] = True
    return buy, sell


def plot(mkt, cd, tr_row, path):
    r = config.MARKETS[mkt]["row"]
    k0 = int(np.flatnonzero(cd["start"] == tr_row["stack_candle"].value)[0])
    kf = int(np.searchsorted(cd["start"], tr_row["fill"].value, side="right") - 1)
    ke = int(np.searchsorted(cd["start"], tr_row["exit_time"].value, side="right") - 1)
    ks = [k for k in range(k0 - 2, min(len(cd["O"]), max(kf, ke) + 3)) if cd["day"][k] == cd["day"][k0]]
    if len(ks) > 26:
        ks = ks[:4] + [k for k in ks if k >= kf - 6][:22]
    data = [(k,) + rows_of(cd, k, r) for k in ks]
    lo = min(d[1][0] for d in data)
    hi = max(d[1][-1] for d in data)
    nrows = hi - lo + 1
    fig, ax = plt.subplots(figsize=(1.0 * len(ks) + 1.5, 0.2 * nrows + 1.6))
    ax.set_facecolor("#161a23")
    fig.patch.set_facecolor("#161a23")
    for col, (k, u, bid, ask) in enumerate(data):
        buy, sell = imb(bid, ask, PROF["x"], config.IMB_MIN_VOL)
        poc = int(np.argmax(bid + ask))
        edge = "#3f9e8a" if cd["C"][k] >= cd["O"][k] else "#d9475a"
        ax.add_patch(plt.Rectangle((col - 0.45, u[0] - lo - 0.5), 0.9, len(u), fill=False, ec=edge, lw=1.1))
        for j in range(len(u)):
            y = u[j] - lo
            if j == poc:
                ax.add_patch(plt.Rectangle((col - 0.43, y - 0.45), 0.86, 0.9, color="#e8e23c", alpha=0.85))
            ax.text(col - 0.05, y, "%d" % round(bid[j]), ha="right", va="center", fontsize=6, family="monospace",
                    color="#ff4d4d" if sell[j] else ("#202020" if j == poc else "#c8ccd4"))
            ax.text(col + 0.05, y, "%d" % round(ask[j]), ha="left", va="center", fontsize=6, family="monospace",
                    color="#7ed957" if buy[j] else ("#202020" if j == poc else "#c8ccd4"))
        ax.text(col, -2, pd.Timestamp(int(cd["start"][k])).strftime("%H:%M"), ha="center", fontsize=6.5,
                color="#c8ccd4")
    entry_row = tr_row["entry_price"] / 0.25 / r - lo
    c0 = ks.index(k0)
    ax.axhline(entry_row, color="#5a8cff", lw=0.8, ls=":")
    cf = ks.index(kf) if kf in ks else len(ks) - 1
    ax.plot([cf], [entry_row], marker="v" if tr_row["side"] == -1 else "^", color="#5a8cff", ms=9)
    ax.add_patch(plt.Rectangle((c0 - 0.5, entry_row - 0.5 - (0 if tr_row["side"] == -1 else tr_row["stack_len"] - 1)),
                               1.0, tr_row["stack_len"], fill=False, ec="#5a8cff", lw=2))
    ax.set_xlim(-0.7, len(ks) - 0.3)
    ax.set_ylim(-3, nrows + 0.5)
    ax.set_xticks([])
    step = max(1, nrows // 12)
    ax.set_yticks(range(0, nrows, step))
    ax.set_yticklabels(["%.2f" % ((lo + q) * r * 0.25) for q in range(0, nrows, step)], fontsize=7, color="#c8ccd4")
    ax.set_title("%s %s : stack of %d %s imbalances (400 %%), %s on the return, result %+.2f points" % (
        mkt, tr_row["stack_candle"].strftime("%Y-%m-%d %H:%M"), tr_row["stack_len"],
        "sell" if tr_row["side"] == -1 else "buy", "sell" if tr_row["side"] == -1 else "buy",
        tr_row["pnl_pts"]), fontsize=8, color="#e0e0e0")
    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)


def main():
    mkt = sys.argv[1]
    how_many = 8
    if len(sys.argv) > 2:
        how_many = int(sys.argv[2])
    out_dir = os.path.join(config.OUT, "examples")
    os.makedirs(out_dir, exist_ok=True)
    thr = json.load(open(os.path.join(config.OUT, "%s_vol_thresholds.json" % mkt)))
    z = G.load(mkt, PROF["t"], PROF["x"])
    cd = dict(np.load(os.path.join(config.VG_CACHE, "candles_%s_%d.npz" % (mkt, PROF["t"]))))
    tr = T.trade_list(z, PROF, thr, 0)
    pick = tr.sample(min(how_many, len(tr)), random_state=5)
    for _, row in pick.iterrows():
        path = os.path.join(out_dir, "%s_%s.png" % (mkt, row["stack_candle"].strftime("%Y%m%d_%H%M")))
        plot(mkt, cd, row, path)
        print(path)


if __name__ == "__main__":
    main()
