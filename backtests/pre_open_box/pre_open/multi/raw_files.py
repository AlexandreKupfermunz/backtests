"""
Read the Sierra Chart text exports (range bars or 1 min bars) into compact parquet files.

Nothing is converted here: timestamps stay in the CLOCK OF THE FILE (Brussels or New York,
decided in multi/m01_timezones.py). Prices are stored in ticks (whole numbers).

Output columns: ts (int64, ns, file clock), o, h, l, c (int32 ticks), v (int32 volume).
"""
import os
import zipfile

import numpy as np
import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq

PROJECT_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import config  # noqa: E402  (pre_open_box/config.py: DATA_DIR comes from shared/paths.py)
DATA_DIR = config.DATA_DIR
RAW_DIR = os.path.join(PROJECT_DIR, "data_cache", "multi")

# name -> (archive or None, member or file name, market key)
SOURCES = {
    "ES_1R": ("1000D_DATA.zip", "1000D_DATA/ES_1R_1000D.txt", "ES"),
    "GC_1R": ("1000D_DATA.zip", "1000D_DATA/GC_1R_1000D.txt", "GC"),
    "BTC_1R": ("1000D_DATA.zip", "1000D_DATA/BTC_1R_1000D.txt", "BTC"),
    "CL_1R": ("1000D_DATA.zip", "1000D_DATA/CL_1R.txt", "CL"),
    "6E_1R": ("1000D_DATA.zip", "1000D_DATA/6E_1R.txt", "6E"),
    "RTY_1R": ("1000D_DATA.zip", "1000D_DATA/RTY_1R.txt", "RTY"),
    "ES_4R": ("ES_4R_100D.zip", "ES_4R_100D.txt", "ES"),
    "NQ_4R": (None, "NQ_4R.txt", "NQ"),
    "NQ_4R_test": (None, "NQ_4R_test.txt", "NQ"),
    "NQ_1min": (None, "NQ_1min.txt", "NQ"),
}

CHUNK_ROWS = 2_000_000


def raw_path(name):
    return os.path.join(RAW_DIR, "raw_" + name + ".parquet")


def _parse_time_of_day_ns(time_values):
    """'HH:MM:SS' or 'HH:MM:SS.ffffff' (any number of fraction digits up to 6) -> ns since midnight."""
    b = np.asarray(time_values, dtype="S15")
    d = b.view(np.uint8).reshape(len(b), 15).astype(np.int64)
    is_digit = (d >= 48) & (d <= 57)
    digit = np.where(is_digit, d - 48, 0)
    hh = digit[:, 0] * 10 + digit[:, 1]
    mm = digit[:, 3] * 10 + digit[:, 4]
    ss = digit[:, 6] * 10 + digit[:, 7]
    micro = np.zeros(len(b), dtype=np.int64)
    scale = 100_000
    for pos in range(9, 15):
        micro = micro + digit[:, pos] * scale
        scale = scale // 10
    has_dot = d[:, 8] == 46
    micro = np.where(has_dot, micro, 0)
    bad = ~(is_digit[:, 0] & is_digit[:, 1] & is_digit[:, 3] & is_digit[:, 4] & is_digit[:, 6] & is_digit[:, 7])
    if bad.any():
        raise ValueError("Unexpected time format, e.g. " + str(b[np.argmax(bad)]))
    return ((hh * 3600 + mm * 60 + ss) * 1_000_000 + micro) * 1000


def _parse_timestamps(date_values, time_values):
    codes, uniques = pd.factorize(pd.Series(date_values).str.strip())
    day_ns = pd.to_datetime(pd.Series(uniques), format="%Y/%m/%d").values.astype("datetime64[ns]").astype(np.int64)
    tod = _parse_time_of_day_ns(pd.Series(time_values).str.strip().values)
    return day_ns[codes] + tod


def _open_text(name):
    archive, member, _ = SOURCES[name]
    if archive is None:
        return open(os.path.join(DATA_DIR, member), "rb")
    zf = zipfile.ZipFile(os.path.join(DATA_DIR, archive))
    return zf.open(member)


def convert(name, tick, rebuild=False):
    """Text export -> parquet (file clock, prices in ticks). Returns a small info dict."""
    out = raw_path(name)
    if os.path.exists(out) and not rebuild:
        return {"name": name, "cached": True}
    os.makedirs(RAW_DIR, exist_ok=True)
    parts = {"ts": [], "o": [], "h": [], "l": [], "c": [], "v": []}
    worst_round = 0.0
    with _open_text(name) as fh:
        reader = pd.read_csv(fh, skipinitialspace=True, chunksize=CHUNK_ROWS,
                             dtype={"Date": str, "Time": str})
        for chunk in reader:
            chunk.columns = [c.strip() for c in chunk.columns]
            parts["ts"].append(_parse_timestamps(chunk["Date"].values, chunk["Time"].values))
            for src, dst in [("Open", "o"), ("High", "h"), ("Low", "l"), ("Last", "c")]:
                x = chunk[src].values.astype(np.float64) / tick
                r = np.rint(x)
                worst_round = max(worst_round, float(np.max(np.abs(x - r))))
                parts[dst].append(r.astype(np.int32))
            parts["v"].append(chunk["Volume"].values.astype(np.int32))
    cols = {}
    for k, v in parts.items():
        cols[k] = np.concatenate(v)
    n = len(cols["ts"])
    backwards = int(np.sum(np.diff(cols["ts"]) < 0))
    if backwards > 0:
        order = np.argsort(cols["ts"], kind="stable")
        for k in cols:
            cols[k] = cols[k][order]
    table = pa.table(cols)
    pq.write_table(table, out, compression="zstd")
    return {"name": name, "rows": n, "time_going_backwards": backwards, "worst_tick_rounding": worst_round,
            "first": str(pd.Timestamp(cols["ts"][0])), "last": str(pd.Timestamp(cols["ts"][-1]))}


def load_raw(name, columns=None):
    return pq.read_table(raw_path(name), columns=columns).to_pandas()
