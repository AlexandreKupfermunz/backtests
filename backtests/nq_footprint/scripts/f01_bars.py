"""
Step f01: range bars WITH bid / ask volume, in New York time, prices in ticks.

    NQ : from pre_open_box/data_cache/nq_fresh/raw_NQ_1000D.parquet (Brussels clock, has bv / av),
         converted row group by row group (low memory)            -> data_cache/NQ_ny_ba.parquet
    ES : ES_1R (1 tick) and ES_4R (4 ticks) read again from the zip exports, because the older parquet
         caches dropped the bid / ask volume. Used ONLY to choose the footprint reconstruction method.
                                                                  -> data_cache/ES_1R_ny_ba.parquet, ES_4R_ny_ba.parquet
Run:  python f01_bars.py NQ        python f01_bars.py ES_4R        python f01_bars.py ES_1R
"""
import os
import sys
import time
import zipfile

import numpy as np
import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq

import _paths
from pre_open.multi.data import file_clock_to_ny
from pre_open.multi.raw_files import _parse_timestamps

TICK = 0.25
COLS = ["ts", "o", "h", "l", "c", "v", "bv", "av"]


def convert_nq():
    pf = pq.ParquetFile(_paths.NQ_RAW)
    writer = None
    n = 0
    last = -1
    breaks = 0
    for g in range(pf.num_row_groups):
        table = pf.read_row_group(g, columns=COLS)
        ts = table.column("ts").to_numpy().astype(np.int64)
        order = np.argsort(ts, kind="stable")
        ny = file_clock_to_ny(ts[order], "Europe/Brussels")
        keep = ny >= 0
        out = {"ts": ny[keep]}
        for col in COLS[1:]:
            out[col] = table.column(col).to_numpy()[order][keep]
        if len(out["ts"]) > 0:
            if out["ts"][0] < last:
                breaks += 1
            last = out["ts"][-1]
        t = pa.table(out)
        if writer is None:
            writer = pq.ParquetWriter(_paths.NQ_BARS, t.schema, compression="zstd")
        writer.write_table(t)
        n += len(out["ts"])
    writer.close()
    print("NQ rows", n, "order breaks between row groups", breaks)


def keep_column(name):
    return name.strip() in ["Date", "Time", "Open", "High", "Low", "Last", "Volume", "BidVolume", "AskVolume"]


def convert_es(name):
    archive, member, tz = _paths.ES_SOURCES[name]
    t0 = time.time()
    parts = {c: [] for c in COLS}
    with zipfile.ZipFile(os.path.join(_paths.DATA_DIR, archive)) as zf:
        with zf.open(member) as fh:
            reader = pd.read_csv(fh, skipinitialspace=True, chunksize=2_000_000, dtype={"Date": str, "Time": str},
                                 usecols=keep_column)
            for chunk in reader:
                chunk.columns = [c.strip() for c in chunk.columns]
                ts = _parse_timestamps(chunk["Date"].values, chunk["Time"].values)
                parts["ts"].append(ts)
                for src, dst in [("Open", "o"), ("High", "h"), ("Low", "l"), ("Last", "c")]:
                    parts[dst].append(np.rint(chunk[src].values.astype(np.float64) / TICK).astype(np.int32))
                parts["v"].append(chunk["Volume"].values.astype(np.int32))
                parts["bv"].append(chunk["BidVolume"].values.astype(np.int32))
                parts["av"].append(chunk["AskVolume"].values.astype(np.int32))
                print(name, sum(len(x) for x in parts["ts"]), round(time.time() - t0), "s", flush=True)
    out = {c: np.concatenate(parts[c]) for c in COLS}
    order = np.argsort(out["ts"], kind="stable")
    for c in COLS:
        out[c] = out[c][order]
    ny = file_clock_to_ny(out["ts"], tz)
    keep = ny >= 0
    out["ts"] = ny
    for c in COLS:
        out[c] = out[c][keep]
    pq.write_table(pa.table(out), _paths.ES_BARS[name], compression="zstd")
    print(name, "rows", int(keep.sum()), "seconds", round(time.time() - t0))


def main():
    for target in sys.argv[1:]:
        if target == "NQ":
            convert_nq()
        else:
            convert_es(target)


if __name__ == "__main__":
    main()
