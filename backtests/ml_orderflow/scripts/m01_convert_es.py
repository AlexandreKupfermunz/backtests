"""
Step m01: ES_1R_1000D.txt (inside Data/1000D_DATA.zip) -> parquet, New York clock, prices in ticks,
WITH NumberOfTrades (the older nq_footprint parquet did not keep it).

Same parsing and same clock rule as pre_open_box/studies/nq_imbalance/i01_convert.py.
Run on the Mac VM:  python3 m01_convert_es.py
Output: ml_orderflow/data_cache/ES1R_ny.parquet  (columns ts, o, h, l, c, v, nt, bv, av)
"""
import json
import os
import sys
import time
import zipfile

sys.dont_write_bytecode = True

import numpy as np
import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq

HERE = os.path.dirname(os.path.abspath(__file__))
PROJECT = os.path.dirname(HERE)
BACKTESTS = os.path.dirname(PROJECT)
PRE_OPEN = os.path.join(BACKTESTS, "pre_open_box")
if PRE_OPEN not in sys.path:
    sys.path.insert(0, PRE_OPEN)

from pre_open.multi.raw_files import _parse_timestamps
from pre_open.multi.data import file_clock_to_ny

import config as _pre_open_config  # noqa: E402  (pre_open_box/config.py, DATA_DIR from shared/paths.py)

ZIP_FILE = os.path.join(_pre_open_config.DATA_DIR, "1000D_DATA.zip")
MEMBER = "1000D_DATA/ES_1R_1000D.txt"
FILE_TIMEZONE = "Europe/Brussels"
TICK = 0.25
WORK = os.path.join(PROJECT, "data_cache")
OUT_FILE = os.path.join(WORK, "ES1R_ny.parquet")
KEEP = ["Date", "Time", "Open", "High", "Low", "Last", "Volume", "NumberOfTrades", "BidVolume", "AskVolume"]


def keep_column(name):
    return name.strip() in KEEP


def main():
    os.makedirs(WORK, exist_ok=True)
    t0 = time.time()
    writer = None
    n_rows = 0
    dropped = 0
    backwards = 0
    bad_sum = 0
    worst_round = 0.0
    last_ts = -1
    with zipfile.ZipFile(ZIP_FILE) as zf:
        with zf.open(MEMBER) as fh:
            reader = pd.read_csv(fh, skipinitialspace=True, chunksize=2_000_000,
                                 dtype={"Date": str, "Time": str}, usecols=keep_column)
            for chunk in reader:
                chunk.columns = [c.strip() for c in chunk.columns]
                ts = _parse_timestamps(chunk["Date"].values, chunk["Time"].values)
                backwards += int(np.sum(np.diff(ts) < 0))
                order = np.argsort(ts, kind="stable")
                ts = ts[order]
                ny = file_clock_to_ny(ts.copy(), FILE_TIMEZONE)
                keep = ny >= 0
                dropped += int(np.sum(~keep))
                cols = {"ts": ny[keep]}
                for src, dst in [("Open", "o"), ("High", "h"), ("Low", "l"), ("Last", "c")]:
                    x = chunk[src].values.astype(np.float64)[order] / TICK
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
                    writer = pq.ParquetWriter(OUT_FILE, table.schema, compression="zstd")
                writer.write_table(table)
                n_rows += len(cols["ts"])
                print(n_rows, pd.Timestamp(last_ts), round(time.time() - t0), flush=True)
    writer.close()
    info = {"rows": n_rows, "dropped_nonexistent_hour": dropped, "time_going_backwards": backwards,
            "worst_tick_rounding": worst_round, "rows_bid_plus_ask_not_volume": bad_sum,
            "seconds": round(time.time() - t0)}
    with open(os.path.join(WORK, "convert_es_info.json"), "w") as fh:
        json.dump(info, fh, indent=1)
    print(info)


if __name__ == "__main__":
    main()
