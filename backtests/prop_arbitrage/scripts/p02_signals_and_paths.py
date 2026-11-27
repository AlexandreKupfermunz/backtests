"""p02: trading days, box/range, ATR, signals A and B, trade paths.

For each account and each strategy, we save in data_cache/:
- a table of the days (signal, entry, range of the window, ATR);
- a TradeBook with, for each day with a signal, the buy AND the sell path
  (row 2k = buy, 2k+1 = sell), for the mirror test and the random test.
Hold-out days are NEVER read beyond their date.

Usage: python3 scripts/p02_signals_and_paths.py [ACCOUNT ...]
"""
import json
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from lib import accounts
from lib import bracket
from lib import config
from lib import sessions
from lib import signals

SPLIT_FILE = config.RESULTS_DIR / "split.json"
ATR_DAYS = 14
MIN_WINDOW_MINUTES = 30


def days_table_path(account, strategy):
    return config.CACHE_DIR / ("days_%s_%s.csv" % (account, strategy))


def book_path(account, strategy):
    return config.CACHE_DIR / ("book_%s_%s.npz" % (account, strategy))


def build_calendar():
    """NY trading days (NQ), US holidays and split. Cached."""
    if SPLIT_FILE.exists():
        with open(SPLIT_FILE) as handle:
            return json.load(handle)
    nq = sessions.load_ticks("NQ")
    ts = nq["ts"]
    holidays = sessions.us_holidays_from_nq(ts)
    trading = []
    for day in sessions.candidate_days(ts, "America/New_York"):
        if day in holidays:
            continue
        if day >= sessions.LAST_DAY_EXCLUDED:
            continue
        open_sec = sessions.to_file_seconds(day, "09:30", "America/New_York")
        first = np.searchsorted(ts, open_sec, side="left")
        if first >= len(ts):
            continue
        if ts[first] - open_sec > 60:
            continue
        trading.append(day)
    split = sessions.split_dates(trading)
    split["us_holidays"] = sorted(d.isoformat() for d in holidays)
    split["ny_trading_days"] = [d.isoformat() for d in trading]
    with open(SPLIT_FILE, "w") as handle:
        json.dump(split, handle, indent=1)
    return split


def effective_cut(ts, open_sec, cut_sec):
    """Real cut: 5 min before the end of a half session, else nominal."""
    last = np.searchsorted(ts, cut_sec, side="left")
    if last == 0:
        return cut_sec, False
    last_ts = int(ts[last - 1])
    if cut_sec - last_ts > 60 * sessions.EARLY_CLOSE_GAP_MIN and last_ts > open_sec:
        end_minute = (last_ts // 60) * 60 + 60
        return end_minute - 60 * sessions.EARLY_CLOSE_MARGIN_MIN, True
    return cut_sec, False


def valid_days(account, data, split):
    """List (day, period, open_sec, cut_sec, early) of the usable days, hold-out excluded."""
    acc = accounts.ACCOUNTS[account]
    ts = data["ts"]
    ny_days = set(split["ny_trading_days"])
    holidays = set(split["us_holidays"])
    out = []
    for day in sessions.candidate_days(ts, acc["open_tz"]):
        if day >= sessions.LAST_DAY_EXCLUDED:
            continue
        period = sessions.period_of(day, split, acc["split"])
        if period == "holdout":
            continue
        if acc["calendar"] == "NY":
            if day.isoformat() in holidays:
                continue
            if acc["symbol"] != "CL" and day.isoformat() not in ny_days:
                continue
        open_sec, cut_sec = sessions.session_bounds(day, account)
        first = np.searchsorted(ts, open_sec - 1800, side="left")
        last = np.searchsorted(ts, cut_sec, side="left")
        if last - first < 60 * MIN_WINDOW_MINUTES / 6:
            continue
        cut_used, early = effective_cut(ts, open_sec, cut_sec)
        if cut_used <= open_sec + 60 * 30:
            continue
        out.append((day, period, open_sec, cut_used, early))
    return out


def process_account(account, split):
    acc = accounts.ACCOUNTS[account]
    data = sessions.load_ticks(acc["symbol"])
    ts = data["ts"]
    days = valid_days(account, data, split)
    print("%s : %d usable days" % (account, len(days)), flush=True)
    for strategy in ["A", "B"]:
        rows = []
        trades = []
        for (day, period, open_sec, cut_sec, early) in days:
            first = np.searchsorted(ts, open_sec - 1800, side="left")
            last = np.searchsorted(ts, cut_sec, side="left")
            w_ts = ts[first:last]
            w_o = data["open"][first:last]
            w_h = data["high"][first:last]
            w_l = data["low"][first:last]
            w_c = data["close"][first:last]
            in_session = w_ts >= open_sec
            if in_session.sum() > 0:
                window_range = int(w_h[in_session].max() - w_l[in_session].min())
            else:
                window_range = 0
            sig = signals.find_signal(w_ts, w_o, w_h, w_l, w_c, open_sec, cut_sec, strategy)
            row = {"day": day.isoformat(), "period": period, "early_close": early,
                   "open_sec": open_sec, "cut_sec": cut_sec, "window_range_ticks": window_range,
                   "level_high": sig["level_high"], "level_low": sig["level_low"],
                   "side": sig["side"], "reason": sig["reason"], "entry_sec": sig["entry_sec"],
                   "entry_raw": None, "n_bars": 0, "book_row_long": -1}
            if sig["side"] != 0:
                k = sig["entry_index"]
                row["entry_raw"] = int(w_o[k])
                row["n_bars"] = int(len(w_ts) - k)
                row["book_row_long"] = len(trades)
                trades.append(bracket.build_trade(w_o[k:], w_h[k:], w_l[k:], w_c[k:], 1))
                trades.append(bracket.build_trade(w_o[k:], w_h[k:], w_l[k:], w_c[k:], -1))
            rows.append(row)
        table = pd.DataFrame(rows)
        # ATR = mean of the window ranges of the 14 previous days (not the same day)
        table["atr_ticks"] = table["window_range_ticks"].shift(1).rolling(ATR_DAYS).mean()
        table.to_csv(days_table_path(account, strategy), index=False)
        book = bracket.TradeBook(trades)
        np.savez_compressed(book_path(account, strategy), **book.to_arrays())
        n_sig = int((table["side"] != 0).sum())
        print("  %s : %d signals over %d days (%.1f %% without trade)"
              % (strategy, n_sig, len(table), 100 * (1 - n_sig / max(len(table), 1))), flush=True)


def main():
    split = build_calendar()
    print("split:", {k: v for k, v in split.items() if not isinstance(v, list)}, flush=True)
    targets = sys.argv[1:]
    if len(targets) == 0:
        targets = accounts.ALL_ACCOUNTS
    for account in targets:
        done = days_table_path(account, "B").exists() and book_path(account, "B").exists()
        if done:
            print("%s : already cached" % account)
            continue
        start = time.time()
        process_account(account, split)
        print("  (%.0f s)" % (time.time() - start), flush=True)


if __name__ == "__main__":
    main()
