"""
All settings of the pre-open box backtest live here.

Times are New York wall-clock times. The raw file is in Brussels time.
The loader converts it, so the box is always 09:00-09:30 New York time,
even in the weeks where the US and EU daylight saving dates differ.
"""
import os
import sys

PROJECT_DIR = os.path.dirname(os.path.abspath(__file__))
# shared/paths.py: where the raw data lives (repo root = two levels above this backtest)
_REPO = os.path.dirname(os.path.dirname(PROJECT_DIR))
if _REPO not in sys.path:
    sys.path.insert(0, _REPO)
from shared.paths import DATA_DIR  # noqa: E402

# ---------------------------------------------------------------- data
DATA_FILE = os.path.join(DATA_DIR, "NQ_4R.txt")
CACHE_DIR = os.path.join(PROJECT_DIR, "data_cache")
CACHE_FILE = os.path.join(CACHE_DIR, "nq_4r_bars.parquet")
RESULTS_DIR = os.path.join(PROJECT_DIR, "results")

# 1 min bars (Jan 2024 -> Oct 2026, also Brussels time, with bid/ask volume).
# Only used for an extra out-of-sample check on the period BEFORE the
# range bar file starts (step4). Never on the hold-out period.
DATA_FILE_1MIN = os.path.join(DATA_DIR, "NQ_1min.txt")
CACHE_FILE_1MIN = os.path.join(CACHE_DIR, "nq_1min_bars.parquet")

# New range bar file for the final test (Aug -> Nov 2026).
# WARNING: this export is in NEW YORK time, not Brussels (checked: the activity
# jump is at 09:30 when read as New York time, on 92% of days).
DATA_FILE_TEST = os.path.join(DATA_DIR, "NQ_4R_test.txt")
CACHE_FILE_TEST = os.path.join(CACHE_DIR, "nq_4r_test_bars.parquet")
DATA_TIMEZONE_TEST = "America/New_York"

# All files merged (range bars first, 1 min bars only for missing days). See pre_open/data/merge.py.
COMBINED_CACHE_FILE = os.path.join(CACHE_DIR, "combined_bars.parquet")

# Final study (step 8): new ideas are searched on DISCOVERY days only, then the
# few frozen candidates are checked on VALIDATION days, which no new idea has seen.
DISCOVERY_END = "2025-12-11"
VALIDATION_START = "2025-12-12"

DATA_TIMEZONE = "Europe/Brussels"
EXCHANGE_TIMEZONE = "America/New_York"

# ---------------------------------------------------------------- contract and costs
TICK_SIZE = 0.25
POINT_VALUE = 20.0             # NQ = 20 $ per point (MNQ = 2 $)
SLIPPAGE_TICKS = 1             # per market order: entry, stop exit, time exit
COMMISSION_PER_ROUND_TURN = 4.5  # dollars, NQ

# ---------------------------------------------------------------- session (New York time)
BOX_START = "09:00"            # box = high/low from BOX_START to NY_OPEN
NY_OPEN = "09:30"
RTH_CLOSE = "16:00"
LAST_SIGNAL_TIME = "15:00"     # the breakout candle must close before this
SESSION_START_HOUR = 18        # CME Globex day starts 18:00 New York

# NYSE full holidays. NQ trades a short session on some of them, but there is
# no 09:30 cash open, so the strategy has no "NY open" that day.
# (Checked in the data: 09:30-10:30 volume is < 25% of normal on these days.)
# Half days (early close) are kept: they have a normal 09:30 open.
NYSE_HOLIDAYS = [
    "2024-01-01", "2024-01-15", "2024-02-19", "2024-03-29", "2024-05-27", "2024-06-19",
    "2024-07-04", "2024-09-02", "2024-11-28", "2024-12-25",
    "2025-01-01", "2025-01-09", "2025-01-20", "2025-02-17", "2025-04-18", "2025-05-26",
    "2025-06-19", "2025-07-04", "2025-09-01", "2025-11-27", "2025-12-25",
    "2026-01-01", "2026-01-19", "2026-02-16", "2026-04-03", "2026-05-25", "2026-06-19",
    "2026-07-03", "2026-09-07", "2026-11-26", "2026-12-25",
]

# ---------------------------------------------------------------- research design
# Candle sizes (minutes) used to confirm the breakout.
TIMEFRAMES_MIN = [1, 2, 3, 5, 10, 15]

# The last part of the data is never used in the grid search.
# It stays unseen for the final test after walk-forward.
HOLDOUT_FRACTION = 0.25

# A config needs at least this many trades to be ranked.
# The grid script raises it if the in-sample period is long.
MIN_TRADES = 40

# Number of random-direction runs for the data-mining (null) test.
NULL_RUNS = 500
RANDOM_SEED = 7
