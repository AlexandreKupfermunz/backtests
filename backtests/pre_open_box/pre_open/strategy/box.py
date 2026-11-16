"""
Daily context: the pre-open box and other levels of each trading day.

Everything is in New York time. One row per trading day.
Columns that use other days (rolling medians, ADR) only look at
PREVIOUS days, so there is no look-ahead.
"""
import numpy as np
import pandas as pd


def hhmm_to_minute(text):
    parts = text.split(":")
    return int(parts[0]) * 60 + int(parts[1])


def build_daily_context(bars, box_start, ny_open, rth_close, holidays=()):
    box_start_min = hhmm_to_minute(box_start)
    open_min = hhmm_to_minute(ny_open)
    close_min = hhmm_to_minute(rth_close)

    minute = bars["minute"].values
    # Bars after 18:00 belong to the next trading day; their minute is >= 18*60.
    is_evening = minute >= 18 * 60
    in_box = (minute >= box_start_min) & (minute < open_min) & (~is_evening)
    in_rth = (minute >= open_min) & (minute < close_min) & (~is_evening)
    before_open = ((minute < open_min) | is_evening)

    bars = bars.assign(bar_index=np.arange(len(bars)))
    by_day = bars.groupby("trade_date", sort=True)

    daily = pd.DataFrame({
        "first_bar": by_day["bar_index"].first(),
        "last_bar": by_day["bar_index"].last(),
        "globex_open": by_day["open"].first(),
    })

    box = bars[in_box].groupby("trade_date")
    daily["box_high"] = box["high"].max()
    daily["box_low"] = box["low"].min()
    daily["box_open"] = box["open"].first()
    daily["box_close"] = box["close"].last()
    daily["box_volume"] = box["volume"].sum()
    daily["box_delta"] = box["delta"].sum()
    daily["box_bars"] = box["open"].count()

    overnight = bars[before_open].groupby("trade_date")
    daily["on_high"] = overnight["high"].max()
    daily["on_low"] = overnight["low"].min()
    daily["on_delta"] = overnight["delta"].sum()
    daily["on_close"] = overnight["close"].last()

    # 08:30-08:45 activity (US macro data releases) and the price at 08:00
    in_news = (minute >= 8 * 60 + 30) & (minute < 8 * 60 + 45) & (~is_evening)
    daily["vol_0830"] = bars[in_news].groupby("trade_date")["volume"].sum()
    before_0800 = ((minute < 8 * 60) | is_evening)
    daily["close_0800"] = bars[before_0800].groupby("trade_date")["close"].last()

    rth = bars[in_rth].groupby("trade_date")
    daily["rth_open"] = rth["open"].first()
    daily["rth_close"] = rth["close"].last()
    daily["rth_high"] = rth["high"].max()
    daily["rth_low"] = rth["low"].min()
    daily["rth_first_bar"] = rth["bar_index"].first()

    daily = daily.dropna(subset=["box_high", "box_low", "rth_open"])
    # Drop holidays BEFORE the "previous day" columns, so that the previous
    # day is always a real cash session.
    holiday_dates = pd.to_datetime(list(holidays))
    daily = daily[~daily.index.isin(holiday_dates)]

    daily["box_size"] = daily["box_high"] - daily["box_low"]
    daily["box_mid"] = (daily["box_high"] + daily["box_low"]) / 2.0

    # Previous day values (shift by one trading day)
    daily["prev_rth_close"] = daily["rth_close"].shift(1)
    daily["prev_rth_open"] = daily["rth_open"].shift(1)
    daily["prev_rth_high"] = daily["rth_high"].shift(1)
    daily["prev_rth_low"] = daily["rth_low"].shift(1)

    # Rolling statistics from PREVIOUS days only
    rth_range = daily["rth_high"] - daily["rth_low"]
    daily["adr20"] = rth_range.shift(1).rolling(20, min_periods=20).mean()
    daily["box_median20"] = daily["box_size"].shift(1).rolling(20, min_periods=20).median()
    daily["box_rel"] = daily["box_size"] / daily["adr20"]
    daily["box_rel_median60"] = daily["box_rel"].shift(1).rolling(60, min_periods=40).median()
    daily["adr20_median60"] = daily["adr20"].shift(1).rolling(60, min_periods=40).median()

    # New context (all known before 09:30 or at the open)
    daily["vol_0830_median20"] = daily["vol_0830"].shift(1).rolling(20, min_periods=15).median()
    daily["sma20_prev_close"] = daily["rth_close"].shift(1).rolling(20, min_periods=20).mean()
    gap_rel = (daily["rth_open"] - daily["prev_rth_close"]).abs() / daily["adr20"]
    daily["gap_rel"] = gap_rel
    daily["gap_rel_median60"] = gap_rel.shift(1).rolling(60, min_periods=40).median()
    on_rel = (daily["on_high"] - daily["on_low"]) / daily["adr20"]
    daily["on_rel"] = on_rel
    daily["on_rel_median60"] = on_rel.shift(1).rolling(60, min_periods=40).median()
    return daily
