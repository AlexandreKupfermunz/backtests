"""
Step p02 (descriptive): does the price go back to the reference range more often than it goes away from it ?

For every event of the modes 'open' and 'after' (price outside the reference range at the decision):
    d = distance from the entry price to the edge of the range
    in  = the price touches the edge of the range before the flat
    out = the price touches the MIRROR level (d ticks on the other side) before the flat
    race: which one is touched first (same bar = tie)
Without any magnet effect, 'in first' and 'out first' are equally likely.

    run:  python p02_descriptive.py NQ ES GC BTC
    out:  results/descriptive_touch.csv
"""
import os
import sys

import numpy as np
import pandas as pd
from numba import njit

import _paths
from engine import NONE, build_sparse, first_ge, first_le
from p01_events import load_bars

PERIODS = [("discovery", _paths.DISCOVERY), ("validation", _paths.VALIDATION)]


@njit(cache=True)
def race(o, h, l, w0, ev_e, ev_side, ev_E0, ev_refhi, ev_reflo, ev_flat, out):
    lo_t = build_sparse(l, True)
    hi_t = build_sparse(h, False)
    for q in range(ev_e.shape[0]):
        e = ev_e[q] - w0
        end = ev_flat[q] - w0
        E = ev_E0[q]
        if ev_side[q] < 0:
            d = E - ev_refhi[q]
            if d < 1:
                d = 1
            i_in = first_le(lo_t, e, end, E - d)
            i_out = first_ge(hi_t, e, end, E + d)
        else:
            d = ev_reflo[q] - E
            if d < 1:
                d = 1
            i_in = first_ge(hi_t, e, end, E + d)
            i_out = first_le(lo_t, e, end, E - d)
        out[q, 0] = d
        out[q, 1] = 1.0 if i_in != NONE else 0.0
        out[q, 2] = 1.0 if i_out != NONE else 0.0
        if i_in == NONE and i_out == NONE:
            out[q, 3] = 0.0
        elif i_in < i_out:
            out[q, 3] = 1.0
        elif i_out < i_in:
            out[q, 3] = -1.0
        else:
            out[q, 3] = 0.5


def main():
    rows = []
    for asset in sys.argv[1:]:
        ts, o, h, l, c = load_bars(asset)
        ev = pd.read_parquet(os.path.join(_paths.WORK, "events_%s.parquet" % asset))
        ev = ev[ev["mode"].isin(["open", "after"])]
        res = np.zeros((len(ev), 4))
        rows_idx = ev.index.values
        for inst, g in ev.groupby("inst", sort=True):
            w0 = int(g["e"].min())
            w1 = int(g["flat_idx"].max()) + 1
            out = np.zeros((len(g), 4))
            race(o[w0:w1], h[w0:w1], l[w0:w1], w0, g["e"].values.astype(np.int64), g["side"].values.astype(np.int64),
                 g["E0"].values.astype(np.int64), g["ref_hi"].values.astype(np.int64),
                 g["ref_lo"].values.astype(np.int64), g["flat_idx"].values.astype(np.int64), out)
            res[np.searchsorted(rows_idx, g.index.values)] = out
        ev = ev.assign(d=res[:, 0], touch_in=res[:, 1], touch_out=res[:, 2], first=res[:, 3])
        ev["d_over_D"] = ev["d"] / ev["D"]
        for period, (a, b) in PERIODS:
            sub = ev[(ev["trade_date"] >= a) & (ev["trade_date"] <= b)]
            for keys, g in sub.groupby(["session", "ref", "L", "mode"]):
                decided = g[(g["first"] == 1.0) | (g["first"] == -1.0)]
                n_dec = len(decided)
                in_first = float(np.mean(decided["first"] == 1.0)) if n_dec else np.nan
                z = np.nan
                if n_dec > 0:
                    z = (in_first - 0.5) / np.sqrt(0.25 / n_dec)
                rows.append({"asset": asset, "period": period, "session": keys[0], "ref": keys[1], "L": keys[2],
                             "mode": keys[3], "events": len(g), "median_d_over_D": float(g["d_over_D"].median()),
                             "touch_range": float(g["touch_in"].mean()), "touch_mirror": float(g["touch_out"].mean()),
                             "range_first": in_first, "z_range_first": z, "races": n_dec})
        print(asset, "done", flush=True)
    res = pd.DataFrame(rows)
    res.to_csv(os.path.join(_paths.OUT, "descriptive_touch.csv"), index=False, float_format="%.4f")
    pd.set_option("display.width", 220)
    keep = res[(res["L"] == 30)]
    print(keep.round(3).to_string(index=False))


if __name__ == "__main__":
    main()
