"""Evaluation of fixed bracket trades (P&L in $ per trade)."""
import numpy as np
import pandas as pd

from lib import accounts
from lib import bracket
from lib import config
from lib import contracts


def load_days(account, strategy):
    path = config.CACHE_DIR / ("days_%s_%s.csv" % (account, strategy))
    return pd.read_csv(path)


def load_book(account, strategy):
    path = config.CACHE_DIR / ("book_%s_%s.npz" % (account, strategy))
    with np.load(path) as arrays:
        data = {}
        for name in arrays.files:
            data[name] = arrays[name]
    return bracket.TradeBook.from_arrays(data)


def bracket_ticks(symbol, kind, count, stop_dollars, target_dollars):
    """Stop and target in whole ticks (rounded down)."""
    stop_ticks = contracts.dollars_to_ticks_floor(stop_dollars, symbol, kind, count)
    target_ticks = contracts.dollars_to_ticks_floor(target_dollars, symbol, kind, count)
    return stop_ticks, target_ticks


def trades_for_period(days, period):
    """Days with a signal in the period ('all' = every period except the hold-out)."""
    has_signal = days["side"] != 0
    if period == "all":
        return days[has_signal].reset_index(drop=True)
    return days[has_signal & (days["period"] == period)].reset_index(drop=True)


def both_sides_pnl(account, strategy, period, kind, count, stop_dollars, target_dollars, with_costs=True):
    """P&L in $ for the buy and the sell of each day with a signal.

    Returns a dict with long_pnl, short_pnl, long_outcome, short_outcome, side, days.
    """
    acc = accounts.ACCOUNTS[account]
    symbol = acc["symbol"]
    days = load_days(account, strategy)
    trades = trades_for_period(days, period)
    book = load_book(account, strategy)
    stop_ticks, target_ticks = bracket_ticks(symbol, kind, count, stop_dollars, target_dollars)
    if stop_ticks < 1 or target_ticks < 1:
        return None
    one_tick = contracts.tick_value(symbol, kind) * count
    if with_costs:
        commission = contracts.commission_round_trip(symbol, kind, count)
    else:
        commission = 0.0
    long_rows = trades["book_row_long"].to_numpy().astype(np.int64)
    short_rows = long_rows + 1
    out_l, ticks_l, bar_l = book.query(long_rows, stop_ticks, target_ticks, with_costs)
    out_s, ticks_s, bar_s = book.query(short_rows, stop_ticks, target_ticks, with_costs)
    result = {
        "days": trades["day"].to_numpy(), "side": trades["side"].to_numpy(),
        "period": trades["period"].to_numpy(),
        "long_pnl": ticks_l * one_tick - commission, "short_pnl": ticks_s * one_tick - commission,
        "long_outcome": out_l, "short_outcome": out_s,
        "long_exit_bar": bar_l, "short_exit_bar": bar_s,
        "entry_sec": trades["entry_sec"].to_numpy(), "n_bars": trades["n_bars"].to_numpy(),
        "stop_ticks": stop_ticks, "target_ticks": target_ticks, "one_tick": one_tick,
        "commission": commission,
    }
    return result


def pick(result, which):
    """P&L and result for 'signal', 'mirror'."""
    is_long = result["side"] == 1
    if which == "signal":
        pnl = np.where(is_long, result["long_pnl"], result["short_pnl"])
        outcome = np.where(is_long, result["long_outcome"], result["short_outcome"])
    else:
        pnl = np.where(is_long, result["short_pnl"], result["long_pnl"])
        outcome = np.where(is_long, result["short_outcome"], result["long_outcome"])
    return pnl, outcome
