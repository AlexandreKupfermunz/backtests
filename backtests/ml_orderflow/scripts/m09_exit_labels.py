"""
Step m09: simulate the 130 exits (6 families), long and short, for every event of one market.
Output: data_cache/labels_<market>.npz  gross[2, n_events, 130] (int16 ticks), exit_ds (tenths of s)
        results/exit_configs_<market>.csv
Run:  python3 m09_exit_labels.py NQ     python3 m09_exit_labels.py ES
"""
import os
import sys
import time

import numpy as np
import pandas as pd

import _paths
import common as C
import data
import exits


def main():
    market = sys.argv[1]
    t0 = time.time()
    sess = data.load_session(market)
    z = dict(np.load(os.path.join(C.WORK, "events_" + market + ".npz")))
    cfgs = exits.make_configs(market)
    arr = exits.config_arrays(cfgs)
    day_end = sess["day_end"][z["day"]]
    j0 = z["entry_idx"].astype(np.int64)
    ts = sess["ts"]
    if C.ENTRY_DELAY_MS == 0:
        jd = j0
    else:
        # amendment 2: the order reaches the market ENTRY_DELAY_MS after the event, never before j0
        jd = np.searchsorted(ts, ts[j0] + C.ENTRY_DELAY_MS * 1_000_000, side="left")
        jd = np.maximum(jd, j0)
    jd = np.minimum(jd, day_end - 1)
    gross, exit_ds = exits.simulate(sess, jd, day_end, arr)
    # the position is busy from the event (T0), so the exit time is counted from T0
    extra = ((ts[jd] - ts[j0]) // 100_000_000).astype(np.int64)
    exit_ds = (exit_ds.astype(np.int64) + extra[None, :, None]).astype(np.int32)
    np.savez(os.path.join(C.WORK, "labels_" + market + C.SUFFIX + ".npz"), gross=gross, exit_ds=exit_ds)
    pd.DataFrame(cfgs).to_csv(os.path.join(C.RESULTS, "exit_configs_" + market + ".csv"), index=False)
    print(market, "delay ms", C.ENTRY_DELAY_MS, "configs", len(cfgs), "events", gross.shape[1], "seconds", round(time.time() - t0))


if __name__ == "__main__":
    main()
