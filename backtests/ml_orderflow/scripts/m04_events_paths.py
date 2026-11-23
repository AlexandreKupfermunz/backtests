"""
Step m04: CUSUM events + path table, per market.
Output: data_cache/events_<market>.npz
    entry_idx, day (index in the kept days), cusum_side, t0 (ns), p0 (ticks), period code
    up_off, dn_off (n x 64), px_at, mfe_up, mfe_dn (n x 4 horizons 30/60/120/180 s), n_bars, exit_ok
Run:  python3 m04_events_paths.py NQ     python3 m04_events_paths.py ES
"""
import json
import os
import sys
import time

import numpy as np
import pandas as pd

import _paths
import common as C
import data
import events
import paths

PERIOD_CODE = {"discovery": 0, "validation": 1, "holdout": 2, "before": -1}


def events_file(market):
    return os.path.join(C.WORK, "events_" + market + ".npz")


def main():
    market = sys.argv[1]
    t0 = time.time()
    with open(os.path.join(C.RESULTS, "cusum_choice.json")) as fh:
        h = json.load(fh)["h"][market]
    sess = data.load_session(market)
    days = pd.read_csv(data.days_file(market))
    kept = days[days.reason == "kept"].reset_index(drop=True)
    assert len(kept) == len(sess["day_start"])
    idx, side, day = events.cusum_events(sess, h)
    day_end = sess["day_end"][day]
    period = np.array([PERIOD_CODE[p] for p in kept.period.values], dtype=np.int8)[day]
    out = paths.build_paths(sess["o"].astype(np.int64), sess["h"].astype(np.int64), sess["l"].astype(np.int64),
                            sess["c"].astype(np.int64), sess["ts"], idx, day_end,
                            paths.HORIZONS * C.SEC, C.N_LEVELS, C.MAX_HOLD)
    up_off, dn_off, px_at, mfe_up, mfe_dn, n_bars, exit_ok = out
    np.savez(events_file(market), entry_idx=idx, day=day, cusum_side=side, t0=sess["ts"][idx],
             p0=sess["o"][idx], period=period, up_off=up_off, dn_off=dn_off, px_at=px_at,
             mfe_up=mfe_up, mfe_dn=mfe_dn, n_bars=n_bars, exit_ok=exit_ok, horizons=paths.HORIZONS)
    print(market, "h", h, "events", len(idx), "exit_ok", round(exit_ok.mean(), 5),
          "median bars in 180 s", int(np.median(n_bars)), "seconds", round(time.time() - t0))
    for p, code in PERIOD_CODE.items():
        print("  ", p, int((period == code).sum()))


if __name__ == "__main__":
    main()
