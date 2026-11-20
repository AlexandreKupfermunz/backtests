"""
Step p01: opens with complete data, opening ranges, reference ranges, D, and the trade events of every asset.

    run:  python p01_events.py NQ ES GC BTC CL 6E RTY
    out:  data_cache/instances_<asset>.parquet, data_cache/events_<asset>.parquet,
          results/data_summary.csv (one line per asset and session)
"""
import glob
import os
import sys
import time

import numpy as np
import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq

import _paths
from ranges import build_events, build_instances


def load_bars(asset):
    """Bars of one asset (the file, or its parts _p1, _p2 ... when it had to be split for the copy)."""
    path = _paths.bars_file(asset)
    if os.path.exists(path):
        t = pq.read_table(path)
    else:
        parts = sorted(glob.glob(path.replace(".parquet", "_p*.parquet")))
        if len(parts) == 0:
            raise FileNotFoundError(path)
        t = pa.concat_tables([pq.read_table(p) for p in parts])
    ts = t.column("ts").to_numpy().astype(np.int64)
    o = t.column("o").to_numpy().astype(np.int64)
    h = t.column("h").to_numpy().astype(np.int64)
    l = t.column("l").to_numpy().astype(np.int64)
    c = t.column("c").to_numpy().astype(np.int64)
    if np.any(np.diff(ts) < 0):
        order = np.argsort(ts, kind="stable")
        ts, o, h, l, c = ts[order], o[order], h[order], l[order], c[order]
    return ts, o, h, l, c


def main():
    summary = []
    for asset in sys.argv[1:]:
        t0 = time.time()
        ts, o, h, l, c = load_bars(asset)
        inst = build_instances(ts, h, l, c)
        ev = build_events(inst, ts, o, h, l, c)
        inst.to_parquet(os.path.join(_paths.WORK, "instances_%s.parquet" % asset))
        ev.to_parquet(os.path.join(_paths.WORK, "events_%s.parquet" % asset))
        for s, g in inst.groupby("session"):
            e = ev[ev["session"] == s]
            summary.append({"asset": asset, "session": s, "first_day": g["local_date"].min(),
                            "last_day": g["local_date"].max(), "opens": len(g),
                            "median_D_ticks": float(np.nanmedian(g["D"])), "events": len(e)})
        print(asset, "bars", len(ts), "| opens", len(inst), "| events", len(ev), "|", round(time.time() - t0), "s",
              flush=True)
    out = os.path.join(_paths.OUT, "data_summary.csv")
    new = pd.DataFrame(summary)
    if os.path.exists(out):
        old = pd.read_csv(out)
        old = old[~old["asset"].isin(new["asset"].unique())]
        new = pd.concat([old, new], ignore_index=True)
    new.to_csv(out, index=False, float_format="%.2f")
    print(new.to_string(index=False))


if __name__ == "__main__":
    main()
