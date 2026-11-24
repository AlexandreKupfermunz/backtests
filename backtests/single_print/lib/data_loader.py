"""
Reads the NQ bars (Sierra Chart export) and caches them as parquet.

Output: a DataFrame with one row per range bar:
    ts      : start of the bar, in UTC (datetime64[ns, UTC])
    o, h, l, c : prices in ticks (int32)  -> price = ticks * TICK_SIZE
    vol, bid_vol, ask_vol : volumes (int32)
"""
from pathlib import Path

import numpy as np
import pandas as pd


def _clean_name(name):
    """'  # of Trades' -> 'oftrades', ' BidVolume' -> 'bidvolume'."""
    out = ""
    for ch in str(name).lower():
        if ch.isalnum():
            out = out + ch
    return out


# possible names in the Sierra exports -> internal name
_COLUMN_MAP = {
    "date": "date",
    "time": "time",
    "open": "o",
    "high": "h",
    "low": "l",
    "last": "c",
    "close": "c",
    "volume": "vol",
    "bidvolume": "bid_vol",
    "askvolume": "ask_vol",
}


def _standardize(df, tick_size, timezone):
    rename = {}
    for col in df.columns:
        key = _clean_name(col)
        if key in _COLUMN_MAP:
            rename[col] = _COLUMN_MAP[key]
    df = df.rename(columns=rename)

    if "ts" not in df.columns:
        text = df["date"].astype(str).str.strip() + " " + df["time"].astype(str).str.strip()
        ts = pd.to_datetime(text, format="mixed")
    else:
        ts = pd.to_datetime(df["ts"])

    out = pd.DataFrame({"ts": ts})
    for col in ["o", "h", "l", "c"]:
        out[col] = np.round(df[col].astype(float).to_numpy() / tick_size).astype(np.int32)
    for col in ["vol", "bid_vol", "ask_vol"]:
        if col in df.columns:
            out[col] = df[col].fillna(0).astype(np.int64).to_numpy().astype(np.int32)
        else:
            out[col] = np.zeros(len(df), dtype=np.int32)
    return out


def _to_utc(ts, timezone):
    """Local time -> UTC. The repeated hour of the autumn clock change
    is resolved by the order of the bars ('infer')."""
    if ts.dt.tz is not None:
        return ts.dt.tz_convert("UTC")
    try:
        local = ts.dt.tz_localize(timezone, ambiguous="infer", nonexistent="shift_forward")
    except Exception:
        local = ts.dt.tz_localize(timezone, ambiguous="NaT", nonexistent="shift_forward")
    return local.dt.tz_convert("UTC")


def load_bars(raw_file, cache_dir, tick_size, timezone, chunk_rows=2_000_000):
    """Reads the raw file only once, then uses the parquet cache."""
    raw_file = Path(raw_file)
    cache_dir = Path(cache_dir)
    cache_dir.mkdir(parents=True, exist_ok=True)
    cache = cache_dir / (raw_file.stem + "_bars.parquet")

    if cache.exists() and cache.stat().st_mtime >= raw_file.stat().st_mtime:
        return pd.read_parquet(cache)

    suffix = raw_file.suffix.lower()
    if suffix == ".parquet":
        df = _standardize(pd.read_parquet(raw_file), tick_size, timezone)
    else:
        # read in chunks: the text file can be several GB
        parts = []
        reader = pd.read_csv(raw_file, chunksize=chunk_rows, skipinitialspace=True)
        for chunk in reader:
            parts.append(_standardize(chunk, tick_size, timezone))
        df = pd.concat(parts, ignore_index=True)

    df["ts"] = _to_utc(df["ts"], timezone)
    df = df[df["ts"].notna()]
    df = df.sort_values("ts", kind="stable").reset_index(drop=True)
    df.to_parquet(cache, index=False)
    return df


def _naive_local_ns_to_utc_ns(local_ns, timezone):
    """
    Local time (integer ns, no time zone) -> UTC in ns, without big pandas objects.
    The offset is computed hour by hour. For the repeated hour of the
    autumn clock change, the order of the file decides: before the
    clock goes back = summer time.
    """
    hour_ns = 3_600_000_000_000
    hours = local_ns // hour_ns
    uniq = np.unique(hours)
    naive = pd.DatetimeIndex(uniq * hour_ns)
    off_std = np.empty(len(uniq), dtype=np.int64)
    off_dst = np.empty(len(uniq), dtype=np.int64)
    loc_a = naive.tz_localize(timezone, ambiguous=np.ones(len(uniq), dtype=bool), nonexistent="shift_forward")
    loc_b = naive.tz_localize(timezone, ambiguous=np.zeros(len(uniq), dtype=bool), nonexistent="shift_forward")
    off_dst[:] = naive.asi8 - loc_a.tz_convert("UTC").tz_localize(None).asi8
    off_std[:] = naive.asi8 - loc_b.tz_convert("UTC").tz_localize(None).asi8
    pos = np.searchsorted(uniq, hours)
    offset = off_std[pos].copy()
    ambiguous = np.nonzero(off_dst != off_std)[0]
    for u in ambiguous:
        rows = np.nonzero(pos == u)[0]
        if len(rows) == 0:
            continue
        back = np.nonzero(np.diff(local_ns[rows]) < 0)[0]
        if len(back) == 0:
            split = len(rows)
        else:
            split = back[0] + 1
        offset[rows[:split]] = off_dst[u]
    return local_ns - offset


def load_pre_open_cache(parts, cache_dir, timezone):
    """
    The pre_open_box cache: columns ts (New York local time
    stored as an integer in ns), o, h, l, c (already in ticks), v, bv, av.
    """
    import pyarrow.parquet as pq

    cache_dir = Path(cache_dir)
    cache_dir.mkdir(parents=True, exist_ok=True)
    cache = cache_dir / "NQ_pre_open_bars.parquet"
    newest = 0.0
    for p in parts:
        newest = max(newest, Path(p).stat().st_mtime)
    if cache.exists() and cache.stat().st_mtime >= newest:
        return pd.read_parquet(cache)

    cols = {"ts": [], "o": [], "h": [], "l": [], "c": [], "vol": [], "bid_vol": [], "ask_vol": []}
    src = {"ts": "ts", "o": "o", "h": "h", "l": "l", "c": "c", "vol": "v", "bid_vol": "bv", "ask_vol": "av"}
    for p in parts:
        t = pq.read_table(p, columns=list(src.values()))
        for name, col in src.items():
            arr = t.column(col).to_numpy()
            if name == "ts":
                cols[name].append(arr.astype(np.int64))
            else:
                cols[name].append(arr.astype(np.int32))
        del t
    data = {}
    for name in cols:
        data[name] = np.concatenate(cols[name])
        cols[name] = None
    data["ts"] = _naive_local_ns_to_utc_ns(data["ts"], timezone)
    order = np.argsort(data["ts"], kind="stable")
    out = pd.DataFrame({name: data[name][order] for name in data})
    del data
    out["ts"] = pd.to_datetime(out["ts"].to_numpy(), utc=True)
    out.to_parquet(cache, index=False)
    return out
