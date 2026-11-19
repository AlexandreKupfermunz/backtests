"""
Small helpers shared by the scripts: reading parquet columns one by one, Globex trade dates, calendar.

Prices are kept in ticks (int32) as in the parquet files. NQ and ES both have a tick of 0.25 point.
Times are int64 nanoseconds, New York wall clock.
"""
import gc

import numpy as np
import pandas as pd
import pyarrow.parquet as pq

TICK = 0.25
SEC = 1_000_000_000
MIN = 60 * SEC
HOUR = 3600 * SEC
DAY = 24 * HOUR

# contract values (micros)
MNQ_PER_POINT = 2.0
MES_PER_POINT = 5.0
MNQ_TICK_USD = MNQ_PER_POINT * TICK     # 0.50 $
MES_TICK_USD = MES_PER_POINT * TICK     # 1.25 $
COMMISSION_RT = 1.50                   # $ per micro, round trip


def read_column(path, name, dtype=None):
    """One column of a parquet file as a numpy array (low memory)."""
    values = pq.read_table(path, columns=[name]).column(name).to_numpy()
    if dtype is not None:
        values = values.astype(dtype, copy=False)
    gc.collect()
    return values


def trade_date_ns(ts_ny_ns):
    """Globex trade date (midnight, ns) of a New York time: 18:00 belongs to the next date."""
    return ((ts_ny_ns + 6 * HOUR) // DAY) * DAY


def nyse_holidays():
    import config
    return pd.to_datetime(config.NYSE_HOLIDAYS)


def us_early_closes():
    from pre_open.multi.sessions import US_EARLY_CLOSES
    return pd.to_datetime(US_EARLY_CLOSES)


def period_of(days, discovery, validation):
    """'disc', 'val' or 'hold' for each day (pandas DatetimeIndex)."""
    out = np.full(len(days), "hold", dtype=object)
    disc = (days >= discovery[0]) & (days <= discovery[1])
    val = (days >= validation[0]) & (days <= validation[1])
    out[np.asarray(disc)] = "disc"
    out[np.asarray(val)] = "val"
    return out
