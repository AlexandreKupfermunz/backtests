"""
Step s01: stacks of imbalances and all their outcomes, for every (t, x).

    data_cache/out_<MKT>_t<t>_x<x>.npz : stacks (side, length, edges, day, times), fill_ts (stacks, 5 levels),
        valid (stacks, 5 levels, 5 invalidation modes), pnl / mir (stacks, 5, 11 exits) in points AFTER costs,
        approach (points travelled in the 3 min before the fill), atr_ratio (speed of the market at the fill)
Needs volume_gap/data_cache (run volume_gap/scripts/v01_candles.py NQ ES first).
Run:  python s01_outcomes.py NQ [t ...]
"""
import os
import sys
import time

import numpy as np

import _paths  # noqa: F401
import config
from lib import engine as E
from lib import features as FT
from lib import stacks as S

DAY_NS = 86_400 * 1_000_000_000
MIN_NS = 60 * 1_000_000_000


def main():
    mkt = sys.argv[1]
    tfs = config.TIMEFRAMES
    if len(sys.argv) > 2:
        tfs = [int(a) for a in sys.argv[2:]]
    mk = config.MARKETS[mkt]
    tick = mk["tick"]
    pts = mk["scale"] / tick                     # NQ points -> ticks of this market
    bars = dict(np.load(os.path.join(config.VG_CACHE, "bars_%s.npz" % mkt)))
    ts = bars["ts"]
    o = bars["o"].astype(np.int64)
    h = bars["h"].astype(np.int64)
    l = bars["l"].astype(np.int64)
    c1 = dict(np.load(os.path.join(config.VG_CACHE, "candles_%s_1.npz" % mkt)))
    for t in tfs:
        cd = dict(np.load(os.path.join(config.VG_CACHE, "candles_%s_%d.npz" % (mkt, t))))
        for x in config.RATIOS:
            t0 = time.time()
            st = S.find_stacks(cd, t, mk["row"], x, config.IMB_MIN_VOL, config.STACK_START, config.STACK_END)
            prices = E.level_prices(st, mk["row"])
            sl, tp, tstop = E.exit_distances(st, prices, mk["scale"], tick)
            start_idx = np.searchsorted(ts, st["form_ts"], side="left")
            day0 = st["day"] * DAY_NS
            life_end = np.minimum(st["form_ts"] + config.MAX_LIFE_MIN * MIN_NS, day0 + config.CANCEL * MIN_NS)
            flat = day0 + config.FLAT * MIN_NS
            near_d = np.array([int(round(d * pts)) for d in config.NEAR_PTS], np.int64)
            ns = len(st["side"])
            ne = len(E.EXITS)
            fill_ts = np.empty((ns, 5), np.int64)
            valid = np.empty((ns, 5, 5), np.bool_)
            pnl = np.empty((ns, 5, ne))
            mir = np.empty((ns, 5, ne))
            arm_ts = np.empty(ns, np.int64)
            exit_ts = np.empty((ns, 5, ne), np.int64)
            E.run(ts, o, h, l, start_idx, st["side"], st["near"], prices, life_end, flat,
                  int(round(config.CLEAR_PTS * pts)), near_d, int(round(config.REACT_PTS * pts)),
                  config.DWELL_SEC * 1_000_000_000, sl, tp, tstop * MIN_NS, config.THROUGH, config.SLIP,
                  fill_ts, valid, pnl, mir, arm_ts, exit_ts)
            pnl = (pnl * tick - mk["comm"]).astype(np.float32)
            mir = (mir * tick - mk["comm"]).astype(np.float32)
            appr = FT.approach_move(ts, bars["c"].astype(np.int64), fill_ts, prices) * tick
            atr_r = FT.atr_ratio(c1, fill_ts)
            name = "out_%s_t%d_x%d.npz" % (mkt, t, int(x * 100))
            np.savez_compressed(os.path.join(config.WORK, name), fill_ts=fill_ts, valid=valid, pnl=pnl, mir=mir,
                                arm_ts=arm_ts, exit_ts=exit_ts, prices=prices, approach=appr.astype(np.float32),
                                atr_ratio=atr_r.astype(np.float32), **st)
            print(name, "stacks", ns, "armed %.0f%%" % (100 * (arm_ts > 0).mean()),
                  "filled near %.0f%%" % (100 * (fill_ts[:, 1] > 0).mean()), round(time.time() - t0, 1), "s",
                  flush=True)


if __name__ == "__main__":
    main()
