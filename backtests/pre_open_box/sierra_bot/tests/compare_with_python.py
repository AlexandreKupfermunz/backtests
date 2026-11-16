"""
Compares the C++ engine (the exact code inside the Sierra Chart bot) with the
Python backtest engine, on the same 1-min New York-time bars.

For every session day it checks: same breakout direction, same candle close
time, same box high and low.

Run from the sierra_bot folder:
    g++ -O2 -std=c++17 tests/engine_replay.cpp -o tests/bin/engine_replay
    python3 tests/compare_with_python.py
"""
import os
import subprocess
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
BOT_DIR = os.path.abspath(os.path.join(HERE, ".."))
PROJECT_DIR = os.path.abspath(os.path.join(BOT_DIR, ".."))
sys.path.insert(0, PROJECT_DIR)

import config  # noqa: E402
from pre_open.strategy.sessions import SESSIONS, build_session_days, find_session_breakouts  # noqa: E402

MINUTE_NS = 60 * 1_000_000_000
WORK_DIR = os.path.join(HERE, "work")
RESULTS_DIR = os.path.join(HERE, "results")
REPLAY_BIN = os.path.join(HERE, "bin", "engine_replay")

# Session key in Python -> (C++ name, candle minutes, side traded by the bot)
CASES = [
    ("newyork", "ny", 5, "short"),
    ("china", "china", 2, "both"),
]


def load_bars():
    bars = pd.read_parquet(config.CACHE_FILE_1MIN, columns=["ts_ny", "open", "high", "low", "close"])
    bars = bars.sort_values("ts_ny").reset_index(drop=True)
    ts = bars["ts_ny"].values.astype("datetime64[ns]").astype(np.int64)
    return bars, ts


def write_bars_csv(bars, ts, path):
    minute_number = ts // MINUTE_NS
    table = pd.DataFrame({
        "minute": minute_number,
        "high": bars["high"].values,
        "low": bars["low"].values,
        "close": bars["close"].values,
    })
    table.to_csv(path, index=False, header=False, float_format="%.2f")


def run_cpp(bars_csv, cpp_session, candle_minutes, out_csv):
    holidays = ",".join(str(d)[:10] for d in config.NYSE_HOLIDAYS)
    # The Python backtest has no early-close rule, so the comparison uses none either.
    early_closes = ""
    result = subprocess.run(
        [REPLAY_BIN, bars_csv, cpp_session, str(candle_minutes), holidays, early_closes, out_csv],
        capture_output=True, text=True, check=True)
    print("  C++ engine:", result.stdout.strip())
    cpp = pd.read_csv(out_csv)
    cpp["date"] = pd.to_datetime(cpp["session_day"])
    return cpp


def run_python(bars, ts, session_key, candle_minutes):
    session = None
    for candidate in SESSIONS:
        if candidate.key == session_key:
            session = candidate
    days = build_session_days(ts, session, config.NYSE_HOLIDAYS)
    breakouts = find_session_breakouts(ts, bars["high"].values, bars["low"].values, bars["close"].values,
                                       bars["open"].values, days, candle_minutes, 0.0)
    py = pd.DataFrame({
        "date": pd.to_datetime(days["local_date"].values),
        "direction": breakouts["direction"],
        "candle_end_minute": breakouts["signal_end_ns"] // MINUTE_NS,
        "box_high": breakouts["box_high"],
        "box_low": breakouts["box_low"],
    })
    return py


def compare(py, cpp):
    merged = py.merge(cpp, on="date", how="outer", suffixes=("_py", "_cpp"), indicator=True)
    merged["direction_py"] = merged["direction_py"].fillna(0).astype(int)
    merged["direction_cpp"] = merged["direction_cpp"].fillna(0).astype(int)

    status = []
    for _, row in merged.iterrows():
        if row["_merge"] == "right_only":
            status.append("cpp_signal_on_day_python_dropped")
            continue
        if row["direction_py"] == 0 and row["direction_cpp"] == 0:
            status.append("both_no_signal")
            continue
        if row["direction_py"] != row["direction_cpp"]:
            status.append("DIRECTION_DIFFERS")
            continue
        same_time = int(row["candle_end_minute_py"]) == int(row["candle_end_minute_cpp"])
        same_box = abs(row["box_high_py"] - row["box_high_cpp"]) < 1e-6 and abs(row["box_low_py"] - row["box_low_cpp"]) < 1e-6
        if same_time and same_box:
            status.append("same_signal")
        elif not same_box:
            status.append("BOX_DIFFERS")
        else:
            status.append("TIME_DIFFERS")
    merged["status"] = status
    return merged


def main():
    os.makedirs(WORK_DIR, exist_ok=True)
    os.makedirs(RESULTS_DIR, exist_ok=True)

    bars, ts = load_bars()
    print("1-min bars:", len(bars), "from", bars["ts_ny"].iloc[0], "to", bars["ts_ny"].iloc[-1])
    bars_csv = os.path.join(WORK_DIR, "bars_1min_ny.csv")
    write_bars_csv(bars, ts, bars_csv)

    summary_rows = []
    for session_key, cpp_session, candle_minutes, traded_side in CASES:
        print("\n==", session_key, candle_minutes, "min candles")
        cpp = run_cpp(bars_csv, cpp_session, candle_minutes, os.path.join(WORK_DIR, "cpp_" + session_key + ".csv"))
        py = run_python(bars, ts, session_key, candle_minutes)
        merged = compare(py, cpp)
        merged.to_csv(os.path.join(RESULTS_DIR, "compare_" + session_key + ".csv"), index=False)

        counts = merged["status"].value_counts()
        print(counts.to_string())

        # Trades the bot would take, on days the Python backtest keeps.
        kept = merged[merged["_merge"] != "right_only"]
        if traded_side == "short":
            py_trades = int((kept["direction_py"] == -1).sum())
            cpp_trades = int((kept["direction_cpp"] == -1).sum())
        else:
            py_trades = int((kept["direction_py"] != 0).sum())
            cpp_trades = int((kept["direction_cpp"] != 0).sum())

        signal_days = int((kept["direction_py"] != 0).sum())
        same = int(counts.get("same_signal", 0))
        summary_rows.append({
            "session": session_key,
            "candle_min": candle_minutes,
            "side_traded": traded_side,
            "days_in_backtest": len(kept),
            "breakout_days_python": signal_days,
            "identical_signals": same,
            "identical_pct": round(100.0 * same / max(signal_days, 1), 2),
            "trades_python": py_trades,
            "trades_cpp": cpp_trades,
            "differences": int(len(kept)) - same - int(counts.get("both_no_signal", 0)),
            "cpp_signals_on_days_python_dropped": int(counts.get("cpp_signal_on_day_python_dropped", 0)),
        })

    summary = pd.DataFrame(summary_rows)
    summary.to_csv(os.path.join(RESULTS_DIR, "compare_summary.csv"), index=False)
    print("\nSUMMARY")
    print(summary.to_string(index=False))


if __name__ == "__main__":
    main()
