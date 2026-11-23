"""
Shared constants and paths of the ML order flow project (ml_orderflow/).

    ml_orderflow/
        lib/          shared code (this folder)
        scripts/      numbered scripts m01, m02, ...
        data_cache/   big intermediate files (not for git)
        results/      csv, json, reports

Everything is in ticks and in New York wall clock (int64 nanoseconds, no time zone).
One model per market: NQ (4 tick range bars) and ES (1 tick range bars).
"""
import os
import sys

sys.dont_write_bytecode = True

LIB = os.path.dirname(os.path.abspath(__file__))
PROJECT = os.path.dirname(LIB)
if "MLOF_WORK" in os.environ:
    WORK = os.environ["MLOF_WORK"]
else:
    WORK = os.path.join(PROJECT, "data_cache")
RESULTS = os.path.join(PROJECT, "results")
os.makedirs(WORK, exist_ok=True)
os.makedirs(RESULTS, exist_ok=True)
if "NUMBA_CACHE_DIR" not in os.environ:
    os.environ["NUMBA_CACHE_DIR"] = os.path.join(WORK, "numba_cache")

SEC = 1_000_000_000
MIN = 60 * SEC
HOUR = 60 * MIN
DAY = 24 * HOUR

# Raw bars (outputs of m01 for ES, of nq_imbalance/i01 for NQ, copied here)
BARS_FILE = {"NQ": os.path.join(WORK, "NQ4R_ny.parquet"),
             "ES": os.path.join(WORK, "ES1R_ny.parquet")}

# Same calendar as the other studies (New York trading date)
DISCOVERY = ("2024-02-26", "2025-08-25")
VALIDATION = ("2025-08-26", "2026-06-23")
HOLDOUT = ("2026-06-24", "2099-12-31")

# Daily window
LOOKBACK_START = 2 * HOUR + 30 * MIN     # bars kept from 02:30 (for feature lookback)
FIRST_EVENT = 3 * HOUR + 10 * MIN        # first possible event 03:10
LAST_ENTRY = 15 * HOUR + 52 * MIN        # no entry after 15:52
FLAT = 15 * HOUR + 55 * MIN              # every position is closed at 15:55
MAX_HOLD = 180 * SEC                     # 3 minutes max per trade

# Day filter (written before looking at any label)
DAY_MIN_LAST_BAR = 15 * HOUR + 50 * MIN  # the day must have bars until at least 15:50
DAY_MAX_GAP = 20 * MIN                   # no hole longer than 20 minutes between 03:00 and 15:55

# Costs, in ticks of the traded contract, per round trip
# slippage: 1 tick per market order (entry, stop, time exit). TP is a limit order (no slippage,
# but the price must trade 1 tick through the level).
TICK_USD = {"NQ": 5.00, "MNQ": 0.50, "ES": 12.50, "MES": 1.25}
COMMISSION_USD = {"NQ": 4.00, "MNQ": 1.50, "ES": 4.00, "MES": 1.50}
CONTRACTS = {"NQ": ["NQ", "MNQ"], "ES": ["ES", "MES"]}


def commission_ticks(contract):
    return COMMISSION_USD[contract] / TICK_USD[contract]


# Barrier levels stored in the path table: 1 .. N_LEVELS ticks from the entry bar open
N_LEVELS = 64


# Entry delay (step 2 v2, amendment 2): the order reaches the market this many ms after the event.
# 0 = step 2 v1 (invalid entry, kept for the record). Files of a run with a delay get the suffix _d<ms>.
ENTRY_DELAY_MS = int(os.environ.get("MLOF_ENTRY_DELAY_MS", "0"))
if ENTRY_DELAY_MS == 0:
    SUFFIX = ""
else:
    SUFFIX = "_d" + str(ENTRY_DELAY_MS)


# ----------------------------------------------------------------------------- horizon switch
# MLOF_HORIZON = "3min" (default, first study) or "60min" (second study, results/h60, data_cache/h60).
# The raw bar files (BARS_FILE) stay in the main data_cache.
HORIZON = os.environ.get("MLOF_HORIZON", "3min")
CUSUM_TARGET_PER_DAY = 300
PATH_HORIZONS_S = [30, 60, 120, 180]
BAR_WINDOWS = [3, 5, 10, 20, 50]
TIME_WINDOWS = [30, 60, 300]
DIVERGENCE_WINDOWS = [20, 50]
MIN_TRADES_SELECTION = 300
if HORIZON == "60min":
    WORK = os.path.join(WORK, "h60")
    RESULTS = os.path.join(RESULTS, "h60")
    os.makedirs(WORK, exist_ok=True)
    os.makedirs(RESULTS, exist_ok=True)
    LOOKBACK_START = 2 * HOUR
    LAST_ENTRY = 14 * HOUR + 55 * MIN
    MAX_HOLD = 3600 * SEC
    CUSUM_TARGET_PER_DAY = 100
    PATH_HORIZONS_S = [900, 1800, 2700, 3600]
    BAR_WINDOWS = [20, 100, 500, 1500]
    TIME_WINDOWS = [300, 900, 1800, 3600]
    DIVERGENCE_WINDOWS = [100, 500]
    MIN_TRADES_SELECTION = 100
    if "MLOF_ENTRY_DELAY_MS" not in os.environ:
        ENTRY_DELAY_MS = 100
    SUFFIX = ""          # the 60-minute study only exists with the valid entry (100 ms)
elif HORIZON != "3min":
    raise ValueError("MLOF_HORIZON must be 3min or 60min")
