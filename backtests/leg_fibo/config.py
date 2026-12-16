"""
Settings of the leg + Fibonacci + volume profile study (paths, calendar, costs, rules).

    leg_fibo/
        lib/          shared code
        scripts/      numbered scripts j00 ... (run them in order)
        data_cache/   intermediate files (can be rebuilt)
        results/      csv, json, png, report
"""
import os
import sys

sys.dont_write_bytecode = True

ROOT = os.path.dirname(os.path.abspath(__file__))
BACKTESTS = os.path.dirname(ROOT)
DATA = os.path.join(BACKTESTS, "nq_footprint", "data_cache")
WORK = os.path.join(ROOT, "data_cache")
OUT = os.path.join(ROOT, "results")
os.environ.setdefault("NUMBA_CACHE_DIR", "/tmp/numba_leg_fibo")

MARKETS = {
    # name: bar file, ticks per profile row, footprint method (1 = M2 path, 3 = true 1 tick bars),
    #       commission round trip in ticks, minimum volume of an imbalance
    "NQ": {"file": "NQ_ny_ba.parquet", "row": 4, "method": 1, "commission": 3.0, "imb_min": 5.0},   # MNQ 1.50 $
    "ES": {"file": "ES_1R_ny_ba.parquet", "row": 1, "method": 3, "commission": 1.2, "imb_min": 5.0},  # MES 1.50 $
}

DISCOVERY = ("2024-02-26", "2025-08-25")
VALIDATION = ("2025-08-26", "2026-06-23")      # days after this date are the hold-out: never loaded

# New York time, minutes after midnight
SESSION_START = 7 * 60
SIGNAL_START = 8 * 60
SETUP_END = 15 * 60 + 30
FLAT = 15 * 60 + 55
SESSION_END = 16 * 60

TIMEFRAMES = [1, 2, 3]          # minutes: ATR scale, reaction candle, TPO brackets
K_LIST = [2.0, 3.0, 5.0]        # a leg has turned when price comes back k x ATR
ATR_LEN = 14

ZONE_LO = 0.62
ZONE_HI = 0.79
ZONE_MID = 0.705
INVALID = 0.886                 # price trades beyond: setup cancelled
VA_SHARE = 0.70
IMB_RATIO = 4.0

MAX_WAIT_MIN = 60               # from the confirmation of the leg to the touch of the zone
REACTION_CANDLES = 15           # candles after the touch in which the reaction must come
ENTRY_DELAY_MS = 100
