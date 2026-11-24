"""
Step v02: gap candidates and all their trade outcomes, for every (t, n, m, x).

For each group (t, n, m, x) of a market:
    data_cache/events_<MKT>_t<t>_n<n>_m<m>_x<x>.parquet   one row per candidate candle (features, see lib/gaps.py)
    data_cache/outcomes_<MKT>_t<t>_n<n>_m<m>_x<x>.npz     pnl, mirror (events, levels, expiries, exits), points,
                                                         after costs ; fill_ts
Run:  python v02_events.py NQ [t ...]
"""
import os
import sys
import time

import numpy as np

import _paths  # noqa: F401
import config
from lib import gaps as G
from lib import trades as T

N_LIST = [1, 2, 3]
M_LIST = [1, 2]
X_LIST = [0.25, 0.33]
ROW_TICKS = {"NQ": 4, "ES": 1}       # NQ rows of 1 point (your chart); ES rows of 1 tick
PTS_SCALE = {"NQ": 1.0, "ES": 0.25}  # fixed exits: NQ points, scaled for the ES


def group_name(mkt, t, n, m, x):
    return "%s_t%d_n%d_m%d_x%d" % (mkt, t, n, m, int(round(x * 100)))


def main():
    mkt = sys.argv[1]
    if len(sys.argv) > 2:
        tfs = [int(a) for a in sys.argv[2:]]
    else:
        tfs = config.TIMEFRAMES
    tick = config.MARKETS[mkt][1]
    comm = config.MARKETS[mkt][4]
    bars = dict(np.load(os.path.join(config.WORK, "bars_%s.npz" % mkt)))
    for t in tfs:
        cd = dict(np.load(os.path.join(config.WORK, "candles_%s_%d.npz" % (mkt, t))))
        for n in N_LIST:
            for m in M_LIST:
                for x in X_LIST:
                    t0 = time.time()
                    name = group_name(mkt, t, n, m, x)
                    ev = G.gap_events(cd, t, n, m, x, ROW_TICKS[mkt])
                    pnl, mir, fill_ts = T.simulate(bars, ev, PTS_SCALE[mkt], tick)
                    pnl = (pnl * tick - comm).astype(np.float32)
                    mir = (mir * tick - comm).astype(np.float32)
                    ev.to_parquet(os.path.join(config.WORK, "events_%s.parquet" % name))
                    np.savez_compressed(os.path.join(config.WORK, "outcomes_%s.npz" % name), pnl=pnl, mir=mir,
                                        fill_ts=fill_ts)
                    print(name, "events", len(ev), "seconds", round(time.time() - t0, 1), flush=True)


if __name__ == "__main__":
    main()
