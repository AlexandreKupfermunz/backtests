"""
Glue code: load the data once, then build the candidate trades for one candle size.
Used by the grid search, the single-config backtest and the report.
"""
import numpy as np
import pandas as pd

import config
from pre_open.data.loader import load_bars
from pre_open.data.candles import build_time_candles, add_ema, add_atr
from pre_open.strategy.box import build_daily_context, hhmm_to_minute
from pre_open.strategy.signals import find_first_breakouts
from pre_open.features.filters import FlowArrays, compute_filter_states


class MarketData:
    """Everything that does not depend on the candle size or the exit."""

    def __init__(self, rebuild_cache=False, data_file=None, cache_file=None, data_tz=None, bars=None):
        # Default = the 4-tick range bars. Another file, or ready-made bars (merged data), can be passed.
        if bars is not None:
            self.bars = bars.reset_index(drop=True)
        else:
            if data_file is None:
                data_file = config.DATA_FILE
            if cache_file is None:
                cache_file = config.CACHE_FILE
            if data_tz is None:
                data_tz = config.DATA_TIMEZONE
            self.bars = load_bars(data_file, cache_file, data_tz,
                                  config.EXCHANGE_TIMEZONE, config.SESSION_START_HOUR, rebuild=rebuild_cache)
        self.daily = build_daily_context(self.bars, config.BOX_START, config.NY_OPEN, config.RTH_CLOSE,
                                         config.NYSE_HOLIDAYS)

        needed = set(config.TIMEFRAMES_MIN) | {1, 5, 15}
        self.candles = {}
        for tf in sorted(needed):
            self.candles[tf] = build_time_candles(self.bars, tf)
        for tf in [1, 5, 15]:
            add_ema(self.candles[tf], 20, "ema20")
            add_ema(self.candles[tf], 50, "ema50")
            add_ema(self.candles[tf], 200, "ema200")
        add_atr(self.candles[5], 14, "atr14")

        self.flow = FlowArrays(self.bars)
        self.bar_times = self.bars["ts_ny"].values
        self.price_arrays = (self.bars["open"].values.astype(np.float64),
                             self.bars["high"].values.astype(np.float64),
                             self.bars["low"].values.astype(np.float64),
                             self.bars["close"].values.astype(np.float64))
        self.slip = config.SLIPPAGE_TICKS * config.TICK_SIZE
        self.commission_points = config.COMMISSION_PER_ROUND_TURN / config.POINT_VALUE

    def trading_days(self):
        return self.daily.index

    def split_days(self, holdout_fraction):
        """First part = research (in-sample). Last part = hold-out, never touched by the grid."""
        days = self.trading_days()
        n_holdout = int(round(len(days) * holdout_fraction))
        if n_holdout <= 0:
            return days, days[:0]
        return days[:-n_holdout], days[-n_holdout:]

    def flat_bars(self, days, flat_time):
        minute = hhmm_to_minute(flat_time)
        flat_ts = days.values.astype("datetime64[ns]") + np.timedelta64(minute, "m").astype("timedelta64[ns]")
        return np.searchsorted(self.bar_times, flat_ts, side="left").astype(np.int64)


class Candidates:
    """The first-breakout trade of each day for one candle size, aligned on a list of days."""

    def __init__(self, market, tf, days, entry_mode="market", retest_minutes=0):
        open_minute = hhmm_to_minute(config.NY_OPEN)
        last_minute = hhmm_to_minute(config.LAST_SIGNAL_TIME)
        found = find_first_breakouts(market.candles[tf], market.daily, market.bars, open_minute,
                                     last_minute, config.TICK_SIZE, config.SLIPPAGE_TICKS,
                                     entry_mode, retest_minutes)
        found = found[found.index.isin(days)]
        states, extra = compute_filter_states(found, market.daily, market.flow, market.candles, tf)

        # Align on the full day list. Days without a breakout get direction 0.
        self.tf = tf
        self.days = days
        self.table = found.reindex(days)
        self.states = states.reindex(days).fillna(0).astype(np.int8)
        self.extra = extra.reindex(days)
        self.has_trade = ~self.table["direction"].isna().values
        self.direction = self.table["direction"].fillna(0).values.astype(np.int64)
        self.entry_bar = self.table["entry_bar"].fillna(-1).values.astype(np.int64)
        self.entry_raw = self.table["entry_raw"].values.astype(np.float64)
        self.entry_fill = self.table["entry_fill"].values.astype(np.float64)
        self.last_bar = market.daily.loc[days, "last_bar"].values.astype(np.int64)
        self.flat_bar_cache = {}
        self.market = market

    def flat_bar(self, flat_time):
        if flat_time not in self.flat_bar_cache:
            self.flat_bar_cache[flat_time] = self.market.flat_bars(self.days, flat_time)
        return self.flat_bar_cache[flat_time]

    def mirror(self):
        """Same entry time, opposite direction (used by the null test)."""
        direction = -self.direction
        fill = self.entry_raw + direction * self.market.slip
        return direction, fill
