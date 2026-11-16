"""
Find the first breakout of the box on each day, for one candle size.

Rule: after the NY open, the FIRST candle that closes above the box high
gives a long, the first that closes below the box low gives a short.
One candidate trade per day. The filters decide later if we take it.
If the first breakout is rejected by a filter, there is no trade that day
(we do not wait for a second breakout). This keeps the signal simple and
the filter test clean.

Entry = open of the first range bar after the candle end, plus slippage.
"""
import numpy as np
import pandas as pd


def find_first_breakouts(candles, daily, bars, open_minute, last_signal_minute, tick_size, slippage_ticks,
                         entry_mode="market", retest_minutes=0):
    after_open = candles["start_minute"] >= open_minute
    before_cutoff = candles["end_minute"] <= last_signal_minute
    window = candles[after_open & before_cutoff]

    day_info = daily[["box_high", "box_low", "last_bar"]].rename(columns={"last_bar": "day_last_bar"})
    window = window.merge(day_info, left_on="trade_date", right_index=True, how="inner")
    is_up = window["close"] > window["box_high"]
    is_down = window["close"] < window["box_low"]
    breakouts = window[is_up | is_down]
    first = breakouts.groupby("trade_date", sort=True).head(1).copy()

    direction = np.where(first["close"].values > first["box_high"].values, 1, -1)
    # last_bar = last range bar inside the signal candle; we enter on the next one
    entry_bar = first["last_bar"].values + 1
    day_last_bar = first["day_last_bar"].values

    result = pd.DataFrame(index=first["trade_date"].values)
    result.index.name = "trade_date"
    result["direction"] = direction.astype(np.int8)
    result["signal_time"] = first["end"].values
    result["signal_minute"] = first["end_minute"].values
    result["signal_open"] = first["open"].values
    result["signal_high"] = first["high"].values
    result["signal_low"] = first["low"].values
    result["signal_close"] = first["close"].values
    result["signal_volume"] = first["volume"].values
    result["signal_delta"] = first["delta"].values
    result["entry_bar"] = entry_bar.astype(np.int64)

    # The entry bar must be inside the same trading day.
    valid = result["entry_bar"].values <= day_last_bar
    result = result[valid].copy()

    open_prices = bars["open"].values
    slip = slippage_ticks * tick_size
    result["entry_raw"] = open_prices[result["entry_bar"].values]
    result["entry_fill"] = result["entry_raw"] + result["direction"] * slip
    if entry_mode == "market":
        return result
    elif entry_mode == "retest":
        box = daily.loc[result.index, ["box_high", "box_low", "last_bar"]]
        return _retest_entries(result, box, bars, retest_minutes)
    else:
        raise ValueError("unknown entry mode " + entry_mode)


def _retest_entries(result, box, bars, retest_minutes):
    """
    Retest entry: after the breakout candle, wait for price to come BACK to the box edge
    (box low for a short, box high for a long) and fill a limit order there.
    Wait at most `retest_minutes`. No retest = no trade that day.
    A limit order has no slippage. The risk with a box stop is then exactly the box size.
    """
    high = bars["high"].values
    low = bars["low"].values
    times = bars["ts_ny"].values
    wait = np.timedelta64(retest_minutes, "m").astype("timedelta64[ns]")
    keep = np.zeros(len(result), dtype=bool)
    new_bar = result["entry_bar"].values.copy()
    new_price = np.full(len(result), np.nan)
    directions = result["direction"].values
    signal_times = result["signal_time"].values.astype("datetime64[ns]")
    box_high = box["box_high"].values
    box_low = box["box_low"].values
    last_bars = box["last_bar"].values
    for k in range(len(result)):
        start = int(new_bar[k])
        end = int(np.searchsorted(times, signal_times[k] + wait, side="left"))
        if end > last_bars[k] + 1:
            end = int(last_bars[k] + 1)
        if start >= end:
            continue
        if directions[k] < 0:
            level = box_low[k]
            hits = np.nonzero(high[start:end] >= level)[0]
        else:
            level = box_high[k]
            hits = np.nonzero(low[start:end] <= level)[0]
        if len(hits) == 0:
            continue
        keep[k] = True
        new_bar[k] = start + hits[0]
        new_price[k] = level
    out = result.copy()
    out["entry_bar"] = new_bar
    out["entry_raw"] = new_price
    out["entry_fill"] = new_price
    return out[keep].copy()
