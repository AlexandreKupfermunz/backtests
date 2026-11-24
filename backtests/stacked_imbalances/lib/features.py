"""Volatility measured at the fill (to test "only if the volatility is not too large")."""
import numpy as np

DAY_NS = 86_400 * 1_000_000_000
MIN_NS = 60 * 1_000_000_000


def approach_move(bars_ts, bars_c, fill_ts, price, minutes=3):
    """Points travelled by price in the `minutes` before the fill: |entry price - last close before fill - minutes|."""
    out = np.full(fill_ts.shape, np.nan)
    ok = fill_ts > 0
    idx = np.searchsorted(bars_ts, fill_ts[ok] - minutes * MIN_NS, side="right") - 1
    idx = np.maximum(idx, 0)
    out[ok] = np.abs(price[ok] - bars_c[idx])
    return out


def atr_ratio(c1, fill_ts):
    """
    ATR(14) of the 1 min candles at the last closed candle before the fill, divided by the median of the daily
    average 1 min ATR over the 20 previous days. > 1 means the market is faster than usual.
    """
    days = np.unique(c1["day"])
    day_mean = np.array([np.nanmean(c1["atr"][c1["day"] == d]) for d in days])
    ref = np.full(len(days), np.nan)
    for i in range(len(days)):
        if i >= 5:
            ref[i] = np.median(day_mean[max(0, i - 20):i])
    out = np.full(fill_ts.shape, np.nan)
    ok = fill_ts > 0
    close_ts = c1["start"] + MIN_NS
    k = np.searchsorted(close_ts, fill_ts[ok], side="right") - 1
    k = np.maximum(k, 0)
    di = np.searchsorted(days, c1["day"][k])
    out[ok] = c1["atr"][k] / ref[di]
    return out
