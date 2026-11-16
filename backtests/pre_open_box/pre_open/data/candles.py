"""
Rebuild time candles (1, 5, 10 min...) from the 4-tick range bars.

A range bar belongs to the candle where the bar STARTS.
The candle close is the close of the last range bar that started inside it.
A 4-tick bar is 1 point, so the error versus a true time candle is at most
about 1 point and a few seconds. We never enter on that bar: the entry is
the open of the NEXT range bar, which starts after the candle end.
"""
import numpy as np
import pandas as pd


def build_time_candles(bars, minutes):
    bucket = bars["ts_ny"].dt.floor(str(minutes) + "min")
    work = pd.DataFrame({
        "bucket": bucket,
        "open": bars["open"].values,
        "high": bars["high"].values,
        "low": bars["low"].values,
        "close": bars["close"].values,
        "volume": bars["volume"].values,
        "delta": bars["delta"].values,
        "bar_index": np.arange(len(bars)),
        "trade_date": bars["trade_date"].values,
    })
    grouped = work.groupby("bucket", sort=True)

    candles = pd.DataFrame({
        "open": grouped["open"].first(),
        "high": grouped["high"].max(),
        "low": grouped["low"].min(),
        "close": grouped["close"].last(),
        "volume": grouped["volume"].sum(),
        "delta": grouped["delta"].sum(),
        "first_bar": grouped["bar_index"].first(),
        "last_bar": grouped["bar_index"].last(),
        "trade_date": grouped["trade_date"].first(),
    })
    candles.index.name = "start"
    candles = candles.reset_index()
    candles["end"] = candles["start"] + pd.Timedelta(minutes=minutes)
    candles["start_minute"] = (candles["start"].dt.hour * 60 + candles["start"].dt.minute).astype(np.int32)
    candles["end_minute"] = candles["start_minute"] + minutes
    return candles


def add_ema(candles, span, column_name):
    candles[column_name] = candles["close"].ewm(span=span, adjust=False).mean()


def add_atr(candles, length, column_name):
    """Wilder ATR."""
    prev_close = candles["close"].shift(1)
    range_hl = candles["high"] - candles["low"]
    range_hc = (candles["high"] - prev_close).abs()
    range_lc = (candles["low"] - prev_close).abs()
    true_range = pd.concat([range_hl, range_hc, range_lc], axis=1).max(axis=1)
    candles[column_name] = true_range.ewm(alpha=1.0 / length, adjust=False).mean()


def value_at_time(candles, column, times):
    """
    Value of `column` from the last candle that is fully closed at `times`
    (candle end <= time). No look-ahead. Returns NaN when there is none.
    """
    ends = candles["end"].values
    positions = np.searchsorted(ends, np.asarray(times, dtype="datetime64[ns]"), side="right") - 1
    values = candles[column].values
    result = np.full(len(positions), np.nan)
    ok = positions >= 0
    result[ok] = values[positions[ok]]
    return result
