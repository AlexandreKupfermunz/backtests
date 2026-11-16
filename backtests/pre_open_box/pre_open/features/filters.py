"""
Filters for the breakout trade.

Every filter is computed at the signal time (close of the breakout candle)
with data that is already known at that time.

Two kinds of filters:
- DIRECTIONAL: the value is +1 (bullish), -1 (bearish) or 0 (no opinion).
  The trade passes if value == trade direction.
  Example: EMA50 > EMA200 gives +1, so only longs pass.
  "_against" filters are the opposite idea (fade the context).
- PLAIN: the value is 1 (pass) or 0 (fail), for both directions.
  Example: the box is smaller than its 20-day median.

Keeping the filter as a state (and not as pass/fail) lets the null test
flip the trade direction and re-check the filter correctly.
"""
from dataclasses import dataclass

import numpy as np
import pandas as pd

from pre_open.data.candles import value_at_time


@dataclass(frozen=True)
class FilterSpec:
    name: str
    directional: bool
    description: str


FILTERS = [
    # ---- trend (EMAs, computed on the full Globex session)
    FilterSpec("ema20_50_5m", True, "EMA20 > EMA50 on 5 min candles for longs (opposite for shorts)"),
    FilterSpec("ema50_200_5m", True, "EMA50 > EMA200 on 5 min candles for longs"),
    FilterSpec("ema50_200_1m", True, "EMA50 > EMA200 on 1 min candles for longs"),
    FilterSpec("ema50_200_15m", True, "EMA50 > EMA200 on 15 min candles for longs"),
    FilterSpec("close_vs_ema200_5m", True, "Signal close above EMA200 (5 min) for longs"),
    # ---- order flow (delta = ask volume - bid volume)
    FilterSpec("delta_5m", True, "Delta of the 5 min before the signal > 0 for longs"),
    FilterSpec("delta_15m", True, "Delta of the 15 min before the signal > 0 for longs"),
    FilterSpec("delta_30m", True, "Delta of the 30 min before the signal > 0 for longs"),
    FilterSpec("delta_60m", True, "Delta of the 60 min before the signal > 0 for longs"),
    FilterSpec("delta_15m_strong", True, "Delta 15 min / volume 15 min > +5% for longs"),
    FilterSpec("delta_signal_candle", True, "Delta of the breakout candle itself > 0 for longs"),
    FilterSpec("delta_box", True, "Delta inside the box (09:00-09:30) > 0 for longs"),
    FilterSpec("delta_since_open", True, "Delta from 09:30 to the signal > 0 for longs"),
    FilterSpec("delta_overnight", True, "Delta from 18:00 to 09:30 > 0 for longs"),
    # ---- VWAP
    FilterSpec("vwap_eth", True, "Signal close above Globex VWAP (since 18:00) for longs"),
    FilterSpec("vwap_rth", True, "Signal close above RTH VWAP (since 09:30) for longs"),
    # ---- daily context
    FilterSpec("gap", True, "RTH open above previous RTH close (gap up) for longs"),
    FilterSpec("gap_against", True, "Gap DOWN for longs (fade the gap)"),
    FilterSpec("prev_day_dir", True, "Previous RTH session closed up for longs"),
    FilterSpec("prev_day_against", True, "Previous RTH session closed DOWN for longs"),
    FilterSpec("overnight_dir", True, "Price at 09:30 above the 18:00 open for longs"),
    FilterSpec("overnight_against", True, "Price at 09:30 BELOW the 18:00 open for longs"),
    FilterSpec("close_vs_prev_close", True, "Signal close above previous RTH close for longs"),
    FilterSpec("close_vs_on_mid", True, "Signal close above overnight range midpoint for longs"),
    FilterSpec("box_dir", True, "Box closed up (09:30 price > 09:00 price) for longs"),
    FilterSpec("beyond_on_extreme", True, "Signal close above overnight high for longs (below overnight low for shorts)"),
    FilterSpec("beyond_prev_day_extreme", True, "Signal close above previous RTH high for longs"),
    FilterSpec("strong_body", True, "Breakout candle body >= 50% of its range, in the trade direction"),
    # ---- new filters (final study), defined from a market reason before testing
    FilterSpec("preopen_trend", True, "Price at 09:30 above the 08:00 price for longs (momentum into the open)"),
    FilterSpec("box_vs_on_mid", True, "Box middle above the overnight middle for longs (below for shorts)"),
    FilterSpec("daily_trend_sma20", True, "Previous close above its 20-day average for longs (daily trend)"),
    FilterSpec("prev_close_strength", True, "Previous day closed in its top third for longs (bottom third for shorts)"),
    # ---- side (constant state: +1 = longs only, -1 = shorts only)
    FilterSpec("long_only", True, "Take only long breakouts"),
    FilterSpec("short_only", True, "Take only short breakouts"),
    # ---- plain filters (same for longs and shorts)
    FilterSpec("box_small", False, "Box size < median of the last 20 boxes"),
    FilterSpec("box_large", False, "Box size >= median of the last 20 boxes"),
    FilterSpec("box_rel_small", False, "Box / ADR20 < its 60-day median"),
    FilterSpec("box_rel_large", False, "Box / ADR20 >= its 60-day median"),
    FilterSpec("vol_regime_high", False, "ADR20 > its 60-day median (volatile regime)"),
    FilterSpec("vol_regime_low", False, "ADR20 <= its 60-day median (calm regime)"),
    FilterSpec("breakout_by_0945", False, "Breakout candle closes by 09:45"),
    FilterSpec("breakout_by_1000", False, "Breakout candle closes by 10:00"),
    FilterSpec("breakout_by_1030", False, "Breakout candle closes by 10:30"),
    FilterSpec("breakout_after_0945", False, "Breakout candle closes after 09:45"),
    FilterSpec("ext_small", False, "Close beyond the box by < 25% of box size"),
    FilterSpec("ext_large", False, "Close beyond the box by >= 25% of box size"),
    FilterSpec("volume_surge", False, "Breakout candle volume/min > 1.5x box volume/min"),
    FilterSpec("news_0830", False, "08:30-08:45 volume > 2x its 20-day median (macro data day)"),
    FilterSpec("no_news_0830", False, "08:30-08:45 volume <= 2x its 20-day median"),
    FilterSpec("gap_large", False, "Open gap / ADR20 >= its 60-day median"),
    FilterSpec("gap_small", False, "Open gap / ADR20 < its 60-day median"),
    FilterSpec("on_range_small", False, "Overnight range / ADR20 < its 60-day median (quiet night)"),
    FilterSpec("on_range_large", False, "Overnight range / ADR20 >= its 60-day median"),
]

FILTER_NAMES = [f.name for f in FILTERS]
FILTER_IS_DIRECTIONAL = np.array([f.directional for f in FILTERS])


def _sign(values):
    values = np.asarray(values, dtype=np.float64)
    out = np.sign(values)
    out[np.isnan(out)] = 0.0
    return out.astype(np.int8)


def _flag(condition):
    """True -> 1, False or NaN -> 0."""
    return np.asarray(condition, dtype=bool).astype(np.int8)


def _window_sum(cumulative, bar_times, start_times, end_times):
    """Sum over bars with start time in [start, end). cumulative has a leading 0."""
    i_end = np.searchsorted(bar_times, end_times, side="left")
    i_start = np.searchsorted(bar_times, start_times, side="left")
    return cumulative[i_end] - cumulative[i_start]


class FlowArrays:
    """Cumulative sums on range bars, built once and reused for every candle size."""

    def __init__(self, bars):
        self.bar_times = bars["ts_ny"].values
        delta = np.nan_to_num(bars["delta"].values.astype(np.float64))
        volume = bars["volume"].values.astype(np.float64)
        typical = (bars["high"].values + bars["low"].values + bars["close"].values) / 3.0
        self.cum_delta = np.concatenate([[0.0], np.cumsum(delta)])
        self.cum_volume = np.concatenate([[0.0], np.cumsum(volume)])
        self.cum_pv = np.concatenate([[0.0], np.cumsum(typical * volume)])


def compute_filter_states(cands, daily, flow, candles_by_tf, tf_minutes):
    """
    Returns (states, extra):
    - states: DataFrame (one row per candidate day, one column per filter)
    - extra: values needed later (ATR at signal time for ATR stops)
    """
    day = daily.loc[cands.index]
    direction = cands["direction"].values
    close = cands["signal_close"].values
    t_sig = cands["signal_time"].values.astype("datetime64[ns]")
    minute_ns = np.timedelta64(60, "s").astype("timedelta64[ns]")

    states = pd.DataFrame(index=cands.index)

    # ---- EMAs (value of the last fully closed candle)
    c1 = candles_by_tf[1]
    c5 = candles_by_tf[5]
    c15 = candles_by_tf[15]
    ema20_5 = value_at_time(c5, "ema20", t_sig)
    ema50_5 = value_at_time(c5, "ema50", t_sig)
    ema200_5 = value_at_time(c5, "ema200", t_sig)
    ema50_1 = value_at_time(c1, "ema50", t_sig)
    ema200_1 = value_at_time(c1, "ema200", t_sig)
    ema50_15 = value_at_time(c15, "ema50", t_sig)
    ema200_15 = value_at_time(c15, "ema200", t_sig)
    states["ema20_50_5m"] = _sign(ema20_5 - ema50_5)
    states["ema50_200_5m"] = _sign(ema50_5 - ema200_5)
    states["ema50_200_1m"] = _sign(ema50_1 - ema200_1)
    states["ema50_200_15m"] = _sign(ema50_15 - ema200_15)
    states["close_vs_ema200_5m"] = _sign(close - ema200_5)

    # ---- delta windows before the signal
    for minutes in [5, 15, 30, 60]:
        start = t_sig - minutes * minute_ns
        d = _window_sum(flow.cum_delta, flow.bar_times, start, t_sig)
        states["delta_" + str(minutes) + "m"] = _sign(d)
    start15 = t_sig - 15 * minute_ns
    d15 = _window_sum(flow.cum_delta, flow.bar_times, start15, t_sig)
    v15 = _window_sum(flow.cum_volume, flow.bar_times, start15, t_sig)
    ratio = np.where(v15 > 0, d15 / np.where(v15 > 0, v15, 1.0), 0.0)
    strong = np.zeros(len(ratio), dtype=np.int8)
    strong[ratio >= 0.05] = 1
    strong[ratio <= -0.05] = -1
    states["delta_15m_strong"] = strong
    states["delta_signal_candle"] = _sign(cands["signal_delta"].values)
    states["delta_box"] = _sign(day["box_delta"].values)
    open_times = (cands.index.values.astype("datetime64[ns]")
                  + np.timedelta64(9 * 60 + 30, "m").astype("timedelta64[ns]"))
    states["delta_since_open"] = _sign(_window_sum(flow.cum_delta, flow.bar_times, open_times, t_sig))
    states["delta_overnight"] = _sign(day["on_delta"].values)

    # ---- VWAPs
    i_sig = np.searchsorted(flow.bar_times, t_sig, side="left")
    i_eth = day["first_bar"].values.astype(np.int64)
    i_rth = day["rth_first_bar"].values.astype(np.int64)
    vol_eth = flow.cum_volume[i_sig] - flow.cum_volume[i_eth]
    pv_eth = flow.cum_pv[i_sig] - flow.cum_pv[i_eth]
    vol_rth = flow.cum_volume[i_sig] - flow.cum_volume[i_rth]
    pv_rth = flow.cum_pv[i_sig] - flow.cum_pv[i_rth]
    vwap_eth = np.where(vol_eth > 0, pv_eth / np.where(vol_eth > 0, vol_eth, 1.0), np.nan)
    vwap_rth = np.where(vol_rth > 0, pv_rth / np.where(vol_rth > 0, vol_rth, 1.0), np.nan)
    states["vwap_eth"] = _sign(close - vwap_eth)
    states["vwap_rth"] = _sign(close - vwap_rth)

    # ---- daily context
    gap = _sign(day["rth_open"].values - day["prev_rth_close"].values)
    prev_dir = _sign(day["prev_rth_close"].values - day["prev_rth_open"].values)
    on_dir = _sign(day["on_close"].values - day["globex_open"].values)
    states["gap"] = gap
    states["gap_against"] = -gap
    states["prev_day_dir"] = prev_dir
    states["prev_day_against"] = -prev_dir
    states["overnight_dir"] = on_dir
    states["overnight_against"] = -on_dir
    states["close_vs_prev_close"] = _sign(close - day["prev_rth_close"].values)
    on_mid = (day["on_high"].values + day["on_low"].values) / 2.0
    states["close_vs_on_mid"] = _sign(close - on_mid)
    states["box_dir"] = _sign(day["box_close"].values - day["box_open"].values)

    beyond_on = np.zeros(len(close), dtype=np.int8)
    beyond_on[close > day["on_high"].values] = 1
    beyond_on[close < day["on_low"].values] = -1
    states["beyond_on_extreme"] = beyond_on

    beyond_prev = np.zeros(len(close), dtype=np.int8)
    beyond_prev[close > day["prev_rth_high"].values] = 1
    beyond_prev[close < day["prev_rth_low"].values] = -1
    states["beyond_prev_day_extreme"] = beyond_prev

    body = cands["signal_close"].values - cands["signal_open"].values
    candle_range = cands["signal_high"].values - cands["signal_low"].values
    strong_body = np.zeros(len(close), dtype=np.int8)
    is_strong = np.abs(body) >= 0.5 * candle_range
    strong_body[is_strong & (body > 0)] = 1
    strong_body[is_strong & (body < 0)] = -1
    states["strong_body"] = strong_body

    states["preopen_trend"] = _sign(day["on_close"].values - day["close_0800"].values)
    states["box_vs_on_mid"] = _sign(day["box_mid"].values - on_mid)
    states["daily_trend_sma20"] = _sign(day["prev_rth_close"].values - day["sma20_prev_close"].values)
    prev_range = day["prev_rth_high"].values - day["prev_rth_low"].values
    prev_pos = (day["prev_rth_close"].values - day["prev_rth_low"].values) / np.where(prev_range > 0, prev_range, np.nan)
    strength = np.zeros(len(close), dtype=np.int8)
    strength[prev_pos >= 2.0 / 3.0] = 1
    strength[prev_pos <= 1.0 / 3.0] = -1
    states["prev_close_strength"] = strength

    states["long_only"] = np.ones(len(close), dtype=np.int8)
    states["short_only"] = -np.ones(len(close), dtype=np.int8)

    # ---- plain filters
    box_size = day["box_size"].values
    box_med = day["box_median20"].values
    states["box_small"] = _flag(box_size < box_med)
    states["box_large"] = _flag(box_size >= box_med)
    box_rel = day["box_rel"].values
    box_rel_med = day["box_rel_median60"].values
    states["box_rel_small"] = _flag(box_rel < box_rel_med)
    states["box_rel_large"] = _flag(box_rel >= box_rel_med)
    adr = day["adr20"].values
    adr_med = day["adr20_median60"].values
    states["vol_regime_high"] = _flag(adr > adr_med)
    states["vol_regime_low"] = _flag(adr <= adr_med)

    sig_min = cands["signal_minute"].values
    states["breakout_by_0945"] = _flag(sig_min <= 9 * 60 + 45)
    states["breakout_by_1000"] = _flag(sig_min <= 10 * 60)
    states["breakout_by_1030"] = _flag(sig_min <= 10 * 60 + 30)
    states["breakout_after_0945"] = _flag(sig_min > 9 * 60 + 45)

    beyond = np.where(direction > 0, close - day["box_high"].values, day["box_low"].values - close)
    extension = beyond / np.where(box_size > 0, box_size, np.nan)
    states["ext_small"] = _flag(extension < 0.25)
    states["ext_large"] = _flag(extension >= 0.25)

    vol_rate_signal = cands["signal_volume"].values / tf_minutes
    vol_rate_box = day["box_volume"].values / 30.0
    states["volume_surge"] = _flag(vol_rate_signal > 1.5 * vol_rate_box)

    vol_news = day["vol_0830"].values
    vol_news_med = day["vol_0830_median20"].values
    states["news_0830"] = _flag(vol_news > 2.0 * vol_news_med)
    states["no_news_0830"] = _flag(vol_news <= 2.0 * vol_news_med)
    states["gap_large"] = _flag(day["gap_rel"].values >= day["gap_rel_median60"].values)
    states["gap_small"] = _flag(day["gap_rel"].values < day["gap_rel_median60"].values)
    states["on_range_small"] = _flag(day["on_rel"].values < day["on_rel_median60"].values)
    states["on_range_large"] = _flag(day["on_rel"].values >= day["on_rel_median60"].values)

    states = states[FILTER_NAMES]

    extra = pd.DataFrame(index=cands.index)
    extra["atr5"] = value_at_time(c5, "atr14", t_sig)
    extra["box_high"] = day["box_high"].values
    extra["box_low"] = day["box_low"].values
    extra["box_mid"] = day["box_mid"].values
    extra["box_size"] = box_size
    extra["first_bar"] = day["first_bar"].values
    extra["last_bar"] = day["last_bar"].values
    return states, extra
