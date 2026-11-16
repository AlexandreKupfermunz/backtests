"""
Step i01: NQ_4R_1000D.zip -> parquet in New York time, WITH BidVolume, AskVolume and NumberOfTrades.

nq_fresh/n02 dropped bv / av and n01 never kept NumberOfTrades, so this is a new conversion
(nq_fresh/ is not changed). Same parsing (pre_open.multi.raw_files) and same clock rule
(pre_open.multi.data.file_clock_to_ny) as nq_fresh.
Streaming by chunks of 2 million rows (low memory). The 3 small time inversions of the export are
sorted inside their chunk.
Output: WORK/NQ1000D_ny_bidask.parquet and results/nq_imbalance/convert_info.json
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
from pre_open.multi.data import file_clock_to_ny

KEEP = ["Date", "Time", "Open", "High", "Low", "Last", "Volume", "NumberOfTrades", "BidVolume", "AskVolume"]


def keep_column(name):
    return name.strip() in KEEP


def main():
    t0 = time.time()
    writer = None
    n_rows = 0
    dropped = 0
    worst_round = 0.0
    backwards = 0
    last_ts = -1
    bad_sum = 0
    with zipfile.ZipFile(_paths.ZIP_FILE) as zf:
        with zf.open(_paths.MEMBER) as fh:
            reader = pd.read_csv(fh, skipinitialspace=True, chunksize=2_000_000,
                                 dtype={"Date": str, "Time": str}, usecols=keep_column)
            for chunk in reader:
                chunk.columns = [c.strip() for c in chunk.columns]
                ts = _parse_timestamps(chunk["Date"].values, chunk["Time"].values)
                backwards += int(np.sum(np.diff(ts) < 0))
                order = np.argsort(ts, kind="stable")
                ts = ts[order]
                ny = file_clock_to_ny(ts.copy(), _paths.FILE_TIMEZONE)
                keep = ny >= 0
                dropped += int(np.sum(~keep))
                cols = {"ts": ny[keep]}
                for src, dst in [("Open", "o"), ("High", "h"), ("Low", "l"), ("Last", "c")]:
                    x = chunk[src].values.astype(np.float64)[order] / _paths.TICK
                    r = np.rint(x)
                    worst_round = max(worst_round, float(np.max(np.abs(x - r))))
                    cols[dst] = r.astype(np.int32)[keep]
                cols["v"] = chunk["Volume"].values.astype(np.int32)[order][keep]
                cols["nt"] = chunk["NumberOfTrades"].values.astype(np.int32)[order][keep]
                cols["bv"] = chunk["BidVolume"].values.astype(np.int32)[order][keep]
                cols["av"] = chunk["AskVolume"].values.astype(np.int32)[order][keep]
                bad_sum += int(np.sum(cols["bv"] + cols["av"] != cols["v"]))
                if len(cols["ts"]) > 0:
                    if cols["ts"][0] < last_ts:
                        backwards += 1
                    last_ts = cols["ts"][-1]
                table = pa.table(cols)
                if writer is None:
                    writer = pq.ParquetWriter(_paths.NY_FILE, table.schema, compression="zstd")
                writer.write_table(table)
                n_rows += len(cols["ts"])
                print(n_rows, pd.Timestamp(last_ts), round(time.time() - t0), flush=True)
    writer.close()
    info = {"rows": n_rows, "dropped_nonexistent_hour": dropped, "time_going_backwards": backwards,
            "worst_tick_rounding": worst_round, "rows_bid_plus_ask_not_volume": bad_sum,
            "seconds": round(time.time() - t0)}
    with open(os.path.join(_paths.OUT, "convert_info.json"), "w") as fh:
        json.dump(info, fh, indent=1)
    print(info)


if __name__ == "__main__":
    main()
