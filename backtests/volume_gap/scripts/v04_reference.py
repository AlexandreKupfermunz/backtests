"""
Step v04: YOUR setting, fixed in advance (results/preregistration.json, 'alexandre_reference').
Reported in discovery and validation, whatever the result. One position at a time.

    t = 1, n = 2, m = 2, x = 25 %, cumulative volume test >= 70 %, POC D = 0.7, at least 2 consecutive
    imbalances in the gap, gap candle >= 1.5 ATR ; entry 'stack', 'mid', 'far' ; order valid until 15:50.
Compared with: the same entries / exits on every impulse candle (baseline) and the mirror trade.

    results/<MKT>_reference.csv, results/<MKT>_reference_trades.csv
Run:  python v04_reference.py NQ ES
"""
import os
import sys

import numpy as np
import pandas as pd

import _paths  # noqa: F401
import config
from lib import bars as B
from lib import gaps as G
from lib import grid as GR
from lib import report as R
from lib import trades as T

REF = {"t": 1, "n": 2, "m": 2, "x": 0.25, "vol": "comp", "thr": 0.7, "poc": 0.7, "imb": "s2", "atr": 1.5}
LEVELS = ["stack", "mid", "far"]
EXPIRY = 0          # until 15:50


def run(mkt):
    tick = config.MARKETS[mkt][1]
    comm = config.MARKETS[mkt][4]
    pv = config.MARKETS[mkt][3]
    bars = dict(np.load(os.path.join(config.WORK, "bars_%s.npz" % mkt)))
    name = GR.group_name(mkt, REF["t"], REF["n"], REF["m"], REF["x"])
    ev_all = pd.read_parquet(os.path.join(config.WORK, "events_%s.parquet" % name))
    per = B.period_of_days(ev_all["day"].values.astype(np.int64))
    days_by_period = {}
    for p in [0, 1]:
        d = np.unique(ev_all["day"].values[per == p])
        days_by_period[p] = len(d)
    rows = []
    trades_out = []
    is_ref = G.is_gap(ev_all, REF["vol"], REF["thr"], REF["poc"], REF["imb"]) & (ev_all["rng_atr"].values >= REF["atr"])
    is_base = ev_all["rng_atr"].values >= REF["atr"]
    for who, mask in [("volume_gap", is_ref), ("baseline_impulse", is_base)]:
        for p in [0, 1]:
            sel = mask & (per == p)
            ev = ev_all[sel].reset_index(drop=True)
            pnl, mir, fill, ext = T.simulate(bars, ev, GR_PTS[mkt], tick, return_exit_ts=True)
            xi = T.EXPIRIES.index(EXPIRY)
            for lv in LEVELS:
                li = T.LEVELS.index(lv)
                for ei, ex in enumerate(T.EXITS):
                    pp = pnl[:, li, xi, ei] * tick - comm
                    mm = mir[:, li, xi, ei] * tick - comm
                    keep = R.one_at_a_time(fill[:, li, xi], ext[:, li, xi, ei], pp)
                    s = R.summary(pp[keep], days_by_period[p], pv)
                    sm = R.summary(mm[keep], days_by_period[p], pv)
                    row = {"who": who, "period": ["discovery", "validation"][p], "level": lv, "exit": ex[0],
                           "events": int(sel.sum())}
                    row.update(s)
                    row["mirror_mean_pts"] = sm.get("mean_pts", np.nan)
                    rows.append(row)
                    if who == "volume_gap":
                        for k in keep:
                            trades_out.append({"period": row["period"], "level": lv, "exit": ex[0],
                                               "gap_start": pd.Timestamp(int(ev["start"][k])),
                                               "side": int(ev["side"][k]),
                                               "fill": pd.Timestamp(int(fill[k, li, xi])),
                                               "exit_time": pd.Timestamp(int(ext[k, li, xi, ei])),
                                               "pnl_pts": float(pp[k])})
    res = pd.DataFrame(rows)
    res.to_csv(os.path.join(config.OUT, "%s_reference.csv" % mkt), index=False)
    pd.DataFrame(trades_out).to_csv(os.path.join(config.OUT, "%s_reference_trades.csv" % mkt), index=False)
    return res


GR_PTS = {"NQ": 1.0, "ES": 0.25}


def main():
    pd.set_option("display.width", 250)
    for mkt in sys.argv[1:]:
        res = run(mkt)
        cols = ["who", "period", "level", "exit", "events", "trades", "mean_pts", "t", "win_rate", "max_dd_pts",
                "mirror_mean_pts"]
        print(mkt)
        print(res[cols].round(2).to_string())


if __name__ == "__main__":
    main()
