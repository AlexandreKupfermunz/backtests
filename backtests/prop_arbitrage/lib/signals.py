"""Entry signals A (30 min pre-open box) and B (15 min opening range).

Everything is in seconds of 'file time' and in whole ticks.
5 min candles aligned on the time of the open.
"""
import numpy as np

from lib import accounts


def level_box(ts, highs, lows, start_sec, end_sec):
    """High and low of the bars in [start, end). None if empty."""
    first = np.searchsorted(ts, start_sec, side="left")
    last = np.searchsorted(ts, end_sec, side="left")
    if last <= first:
        return None
    return int(highs[first:last].max()), int(lows[first:last].min())


def find_signal(ts, opens, highs, lows, closes, open_sec, cut_sec, strategy):
    """First signal of the day. Returns a dict (side=0 if no trade)."""
    params = accounts.STRATEGIES[strategy]
    start_sec = open_sec + 60 * params["level_start"]
    end_sec = open_sec + 60 * params["level_end"]
    result = {"side": 0, "reason": "", "level_high": None, "level_low": None,
              "signal_candle_end": None, "entry_index": None, "entry_sec": None}

    box = level_box(ts, highs, lows, start_sec, end_sec)
    if box is None:
        result["reason"] = "no_level_data"
        return result
    level_high, level_low = box
    result["level_high"] = level_high
    result["level_low"] = level_low

    candle_sec = 60 * accounts.CANDLE_MINUTES
    limit_sec = open_sec + 60 * accounts.ENTRY_LIMIT_MINUTES
    candle_start = open_sec + 60 * params["first_candle"]
    while candle_start + candle_sec <= limit_sec:
        candle_end = candle_start + candle_sec
        first = np.searchsorted(ts, candle_start, side="left")
        last = np.searchsorted(ts, candle_end, side="left")
        if last > first:
            close = int(closes[last - 1])
            side = 0
            if close > level_high:
                side = 1
            elif close < level_low:
                side = -1
            if side != 0:
                entry_index = last
                if entry_index >= len(ts):
                    result["reason"] = "no_entry_bar"
                    return result
                if ts[entry_index] >= cut_sec:
                    result["reason"] = "entry_after_cut"
                    return result
                result["side"] = side
                result["reason"] = "signal"
                result["signal_candle_end"] = candle_end
                result["entry_index"] = int(entry_index)
                result["entry_sec"] = int(ts[entry_index])
                return result
        candle_start = candle_end
    result["reason"] = "no_breakout"
    return result
