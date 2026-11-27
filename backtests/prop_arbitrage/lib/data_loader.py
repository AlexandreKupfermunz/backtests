"""Converts the Sierra Chart 1 second exports (inside the zip) to parquet.

The zip is never extracted on disk: the text is read as a stream,
in chunks, and one parquet per asset is written to data_cache/.
Timestamps are kept as they are (file time, no time zone),
in seconds since 1970. The time zone is checked in p00.
"""
import zipfile

import numpy as np
import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq

from lib import config

CHUNK_ROWS = 2_000_000
COLUMN_NAMES = ["date", "time", "open", "high", "low", "close",
                "volume", "trades", "bid_volume", "ask_volume"]


def parquet_path_1s(symbol):
    return config.CACHE_DIR / ("%s_1s.parquet" % symbol)


def convert_chunk(chunk):
    """Turns one chunk of raw text into a clean table."""
    text_stamp = chunk["date"].str.strip() + " " + chunk["time"].str.strip()
    stamp = pd.to_datetime(text_stamp, format="%Y/%m/%d %H:%M:%S")
    out = pd.DataFrame()
    out["ts"] = stamp.astype("int64") // 1_000_000_000
    for name in ["open", "high", "low", "close"]:
        out[name] = chunk[name].astype("float64")
    for name in ["volume", "trades", "bid_volume", "ask_volume"]:
        out[name] = chunk[name].astype("int32")
    return out


def build_1s_parquet(symbol, force=False):
    """Creates data_cache/<symbol>_1s.parquet if missing. Returns the path."""
    target = parquet_path_1s(symbol)
    if target.exists() and not force:
        return target
    config.CACHE_DIR.mkdir(parents=True, exist_ok=True)
    temp = target.with_suffix(".tmp")
    writer = None
    with zipfile.ZipFile(config.ZIP_1S) as archive:
        with archive.open(config.ZIP_MEMBERS[symbol]) as handle:
            reader = pd.read_csv(handle, header=0, names=COLUMN_NAMES,
                                 dtype=str, chunksize=CHUNK_ROWS,
                                 skipinitialspace=True)
            for chunk in reader:
                table = pa.Table.from_pandas(convert_chunk(chunk),
                                             preserve_index=False)
                if writer is None:
                    writer = pq.ParquetWriter(temp, table.schema,
                                              compression="zstd")
                writer.write_table(table)
    if writer is not None:
        writer.close()
    temp.rename(target)
    return target


def load_1s(symbol, columns=None):
    """Loads the 1 second parquet (creates it if needed)."""
    path = build_1s_parquet(symbol)
    return pd.read_parquet(path, columns=columns)
