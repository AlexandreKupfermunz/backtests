"""
Step n01: NQ_4R_1000D.zip -> parquet, file clock, prices in ticks.

Streaming (one chunk of 2 million rows at a time), so it runs with little memory.
Same parsing as pre_open/multi/raw_files.py.
Output: WORK/raw_NQ_1000D.parquet and results/nq_fresh/convert_info.json
"""
import json
import os
import time
import zipfile

import numpy as np
import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq

import _paths
from pre_open.multi.raw_files import _parse_timestamps

TICK = 0.25
KEEP = ["Date", "Time", "Open", "High", "Low", "Last", "Volume", "BidVolume", "AskVolume"]


def keep_column(name):
    return name.strip() in KEEP


def main():
    t0 = time.time()
    writer = None
    n_rows = 0
    backwards = 0
    worst_round = 0.0
    first_ts = None
    last_ts = None
    with zipfile.ZipFile(_paths.ZIP_FILE) as zf:
        with zf.open(_paths.MEMBER) as fh:
            reader = pd.read_csv(fh, skipinitialspace=True, chunksize=2_000_000,
                                 dtype={"Date": str, "Time": str}, usecols=keep_column)
            for chunk in reader:
                chunk.columns = [c.strip() for c in chunk.columns]
                ts = _parse_timestamps(chunk["Date"].values, chunk["Time"].values)
                cols = {"ts": ts}
                for src, dst in [("Open", "o"), ("High", "h"), ("Low", "l"), ("Last", "c")]:
                    x = chunk[src].values.astype(np.float64) / TICK
                    r = np.rint(x)
                    worst_round = max(worst_round, float(np.max(np.abs(x - r))))
                    cols[dst] = r.astype(np.int32)
                cols["v"] = chunk["Volume"].values.astype(np.int32)
                cols["bv"] = chunk["BidVolume"].values.astype(np.int32)
                cols["av"] = chunk["AskVolume"].values.astype(np.int32)
                if last_ts is not None:
                    if ts[0] < last_ts:
                        backwards += 1
                backwards += int(np.sum(np.diff(ts) < 0))
                if first_ts is None:
                    first_ts = ts[0]
                last_ts = ts[-1]
                table = pa.table(cols)
                if writer is None:
                    writer = pq.ParquetWriter(_paths.RAW_FILE, table.schema, compression="zstd")
                writer.write_table(table)
                n_rows += len(ts)
                print(n_rows, pd.Timestamp(last_ts), round(time.time() - t0), flush=True)
    writer.close()
    info = {"rows": n_rows, "time_going_backwards": backwards, "worst_tick_rounding": worst_round,
            "first (file clock)": str(pd.Timestamp(first_ts)), "last (file clock)": str(pd.Timestamp(last_ts)),
            "seconds": round(time.time() - t0)}
    with open(os.path.join(_paths.OUT, "convert_info.json"), "w") as fh:
        json.dump(info, fh, indent=1)
    print(info)


if __name__ == "__main__":
    main()
