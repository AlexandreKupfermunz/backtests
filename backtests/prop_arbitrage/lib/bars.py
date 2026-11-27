"""Builds 1 minute bars from the 1 second parquet (cached)."""
import pandas as pd
import pyarrow.parquet as pq

from lib import config
from lib import data_loader


def parquet_path_1m(symbol):
    return config.CACHE_DIR / ("%s_1m_filetime.parquet" % symbol)


def aggregate_to_minutes(frame):
    frame = frame.copy()
    # int64 to avoid any overflow when the volumes are added
    frame["volume"] = frame["volume"].astype("int64")
    frame["minute"] = (frame["ts"] // 60) * 60
    grouped = frame.groupby("minute", sort=True)
    out = pd.DataFrame({
        "open": grouped["open"].first(),
        "high": grouped["high"].max(),
        "low": grouped["low"].min(),
        "close": grouped["close"].last(),
        "volume": grouped["volume"].sum(),
        "seconds": grouped["ts"].count(),
    })
    return out


def build_1m(symbol, force=False):
    """1 min bars in file time (index = seconds of the start of the minute)."""
    target = parquet_path_1m(symbol)
    if target.exists() and not force:
        return pd.read_parquet(target)
    source = pq.ParquetFile(data_loader.build_1s_parquet(symbol))
    pieces = []
    columns = ["ts", "open", "high", "low", "close", "volume"]
    for index in range(source.num_row_groups):
        chunk = source.read_row_group(index, columns=columns).to_pandas()
        pieces.append(aggregate_to_minutes(chunk))
    partial = pd.concat(pieces)
    # a minute can be split between two chunks: aggregate again
    grouped = partial.groupby(level=0, sort=True)
    minutes = pd.DataFrame({
        "open": grouped["open"].first(),
        "high": grouped["high"].max(),
        "low": grouped["low"].min(),
        "close": grouped["close"].last(),
        "volume": grouped["volume"].sum(),
        "seconds": grouped["seconds"].sum(),
    })
    minutes.index.name = "minute"
    minutes.to_parquet(target)
    return minutes
