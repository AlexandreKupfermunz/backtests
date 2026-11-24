"""
Step v06: pictures of detected volume gaps (footprint like Sierra Chart), to compare with your screenshots.

Each picture: bid x ask per row (rows of 1 point on the NQ), POC of each candle in yellow, sell imbalances in red,
buy imbalances in green, the gap (middle zone) in blue, the entry levels as lines.
    results/examples/<MKT>_<date>_<time>.png
Run:  python v06_plot_gaps.py NQ [how many] [YYYY-MM-DD HH:MM ...]
      with dates: plots those gap candles (any timeframe t = 1), without dates: random gaps of the reference setting
      in discovery.
"""
import os
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

import _paths  # noqa: F401
import config
from lib import bars as B
from lib import footprint as F
from lib import gaps as G
from lib import grid as GR

ROW = {"NQ": 4, "ES": 1}
REF = {"t": 1, "n": 2, "m": 2, "x": 0.25}


def rows_of(cd, k, r):
    lv, b, a = F.candle_profile(cd, k)
    rid = lv // r
    u = np.unique(rid)
    bid = np.array([b[rid == q].sum() for q in u])
    ask = np.array([a[rid == q].sum() for q in u])
    return u, bid, ask


def plot(cd, i, mkt, n, m, x, path, title_extra=""):
    r = ROW[mkt]
    tick = config.MARKETS[mkt][1]
    ks = list(range(max(0, i - n - 3), min(len(cd["O"]), i + m + 6)))
    ks = [k for k in ks if cd["day"][k] == cd["day"][i]]
    f = G.gap_features(cd, i, REF["t"], n, m, x, r)
    fig_h = 0
    data = []
    lo_all = 10 ** 9
    hi_all = -1
    for k in ks:
        u, bid, ask = rows_of(cd, k, r)
        data.append((k, u, bid, ask))
        lo_all = min(lo_all, u[0])
        hi_all = max(hi_all, u[-1])
    nrows = hi_all - lo_all + 1
    fig, ax = plt.subplots(figsize=(1.15 * len(ks) + 1.5, 0.22 * nrows + 1.5))
    ax.set_facecolor("#161a23")
    fig.patch.set_facecolor("#161a23")
    for col, (k, u, bid, ask) in enumerate(data):
        buy, sell = F.imbalances(bid.astype(float), ask.astype(float), config.IMB_RATIO, config.IMB_MIN_VOL)
        vol = bid + ask
        poc = int(np.argmax(vol))
        up = cd["C"][k] >= cd["O"][k]
        edge = "#3f9e8a" if up else "#d9475a"
        y0 = u[0] - lo_all
        ax.add_patch(plt.Rectangle((col - 0.45, y0 - 0.5), 0.9, len(u), fill=False, ec=edge, lw=1.2))
        for j in range(len(u)):
            y = u[j] - lo_all
            if j == poc:
                ax.add_patch(plt.Rectangle((col - 0.43, y - 0.45), 0.86, 0.9, color="#e8e23c", alpha=0.9))
            cb = "#ff4d4d" if sell[j] else ("#202020" if j == poc else "#c8ccd4")
            ca = "#7ed957" if buy[j] else ("#202020" if j == poc else "#c8ccd4")
            ax.text(col - 0.05, y, "%d" % round(bid[j]), ha="right", va="center", fontsize=6.5, color=cb,
                    family="monospace")
            ax.text(col + 0.05, y, "%d" % round(ask[j]), ha="left", va="center", fontsize=6.5, color=ca,
                    family="monospace")
        ax.text(col, -2.2, pd.Timestamp(int(cd["start"][k])).strftime("%H:%M"), ha="center", fontsize=7,
                color="#c8ccd4")
        ax.text(col, -3.4, "%d" % round(cd["delta"][k]), ha="center", fontsize=7,
                color="#ff8080" if cd["delta"][k] < 0 else "#80a0ff")
    gi = ks.index(i)
    if f is not None:
        zlo = f["zone_lo"] // r - lo_all
        zhi = f["zone_hi"] // r - lo_all
        ax.add_patch(plt.Rectangle((gi - 0.5, zlo - 0.5), len(ks) - gi, zhi - zlo + 1, color="#5a50d8", alpha=0.25))
        info = "own %.0f%%  cumul %.0f%%  POC before %+.2f  after %+.2f  imb %d  stack %d" % (
            100 * f["own_edge"], 100 * f["comp_edge"], f["poc_b_dist"], f["poc_a_dist"], f["imb_n"], f["imb_stack"])
    else:
        info = "no gap can be computed"
    ax.set_xlim(-0.7, len(ks) - 0.3)
    ax.set_ylim(-4, nrows + 0.5)
    ax.set_yticks(range(0, nrows, max(1, nrows // 12)))
    ax.set_yticklabels(["%.2f" % ((lo_all + q) * r * tick) for q in range(0, nrows, max(1, nrows // 12))],
                       fontsize=7, color="#c8ccd4")
    ax.set_xticks([])
    when = pd.Timestamp(int(cd["start"][i]))
    ax.set_title("%s %s (New York), t = %d min, n = %d, m = %d, x = %d %%\n%s %s" % (
        mkt, when.strftime("%Y-%m-%d %H:%M"), REF["t"], n, m, int(100 * x), info, title_extra),
        fontsize=8, color="#e0e0e0")
    fig.tight_layout()
    fig.savefig(path, dpi=130)
    plt.close(fig)


def main():
    mkt = sys.argv[1]
    how_many = 12
    if len(sys.argv) > 2:
        how_many = int(sys.argv[2])
    dates = sys.argv[3:]
    out_dir = os.path.join(config.OUT, "examples")
    os.makedirs(out_dir, exist_ok=True)
    cd = dict(np.load(os.path.join(config.WORK, "candles_%s_%d.npz" % (mkt, REF["t"]))))
    if dates:
        for s in dates:
            k = int(np.flatnonzero(cd["start"] == pd.Timestamp(s).value)[0])
            path = os.path.join(out_dir, "%s_%s.png" % (mkt, pd.Timestamp(s).strftime("%Y%m%d_%H%M")))
            plot(cd, k, mkt, REF["n"], REF["m"], REF["x"], path)
            print(path)
        return
    name = GR.group_name(mkt, REF["t"], REF["n"], REF["m"], REF["x"])
    ev = pd.read_parquet(os.path.join(config.WORK, "events_%s.parquet" % name))
    per = B.period_of_days(ev["day"].values.astype(np.int64))
    ok = G.is_gap(ev, "comp", 0.7, 0.7, "s2") & (ev["rng_atr"].values >= 1.5) & (per == 0)
    pick = ev[ok].sample(min(how_many, int(ok.sum())), random_state=3)
    for _, row in pick.iterrows():
        when = pd.Timestamp(int(row["start"]))
        path = os.path.join(out_dir, "%s_%s.png" % (mkt, when.strftime("%Y%m%d_%H%M")))
        plot(cd, int(row["i"]), mkt, REF["n"], REF["m"], REF["x"], path)
        print(path)


if __name__ == "__main__":
    main()
