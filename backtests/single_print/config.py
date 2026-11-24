"""
All the settings of the single prints backtest, in one place.
Change the paths here if your data is somewhere else.
"""
import os
import sys
from pathlib import Path

# ----------------------------------------------------------------------
# Chemins
# ----------------------------------------------------------------------
ROOT = Path(__file__).resolve().parent            # Backtest/single_print
BACKTEST_DIR = ROOT.parent                        # Backtests/backtests
# shared/paths.py: where the raw data lives (repo root = two levels above this backtest)
_REPO = os.path.dirname(os.path.dirname(str(ROOT)))
if _REPO not in sys.path:
    sys.path.insert(0, _REPO)
from shared.paths import DATA_DIR  # noqa: E402

# Data source:
#   "pre_open_cache" : the cache already converted by pre_open_box
#                      (1000 NQ days, 4 tick range bars, bid/ask, prices in ticks,
#                       New York time). This is the default.
#   "sierra_txt"     : a raw Sierra export (RAW_FILE), prices in points.
SOURCE = "pre_open_cache"
PRE_OPEN_PARTS = [
    BACKTEST_DIR / "pre_open_box" / "data_cache" / "nq_imbalance" / "part0.parquet",
    BACKTEST_DIR / "pre_open_box" / "data_cache" / "nq_imbalance" / "part1.parquet",
]
PRE_OPEN_TIMEZONE = "America/New_York"

RAW_FILE = Path(DATA_DIR) / "NQ_4R.txt"
RAW_TIMEZONE = "Europe/Brussels"

CACHE_DIR = ROOT / "data_cache"
RESULTS_DIR = ROOT / os.environ.get("SP_RESULTS", "results")

# ----------------------------------------------------------------------
# Contrat
# ----------------------------------------------------------------------
TICK_SIZE = 0.25
TICK_VALUE = 5.0                 # NQ mini: 5 $ per tick (MNQ: 0.50 $)
COMMISSION_RT = 4.40             # $ aller-retour (MNQ : 1.58)
STOP_SLIPPAGE_TICKS = 1          # slippage on a stop or a market exit

# ----------------------------------------------------------------------
# Session and TPO profile
# ----------------------------------------------------------------------
# "ETH" = full Globex session 18:00 -> 17:00 New York time
#         (= 00:00 -> 23:00 in Brussels most of the year).
# "RTH" = only 09:30 -> 16:00 New York.
PROFILE_MODE = os.environ.get("SP_PROFILE_MODE", "ETH")
BRACKET_MINUTES = 30             # one TPO letter = 30 minutes
ROW_TICKS = int(os.environ.get("SP_ROW_TICKS", "1"))  # height of one profile row, in ticks
MIN_SP_TICKS = 4                 # minimum size of a single print zone
INCLUDE_TAILS = False            # True = also keep the tails (session extremes)

# ----------------------------------------------------------------------
# Touches and entries
# ----------------------------------------------------------------------
FILL_THROUGH_TICKS = 1           # the limit order is filled if price trades through the level by 1 tick
REARM_TICKS = 16                 # the level "re-arms" when price moves 16 ticks (4 points) away
MAX_FILLS_PER_SESSION = 3        # at most 3 trades per level and per session
MAX_AGE_SESSIONS = 60            # an SP is kept in memory for at most 60 sessions
FLAT_BEFORE_END_MIN = 5          # exit everything 5 min before the end of the session

# ----------------------------------------------------------------------
# Calendar (like the other projects)
# ----------------------------------------------------------------------
DISCOVERY_FRACTION = 0.60        # 60 % of the sessions to search
VALIDATION_FRACTION = 0.20       # 20 % to validate only once
# the last 20 % = hold-out, never computed while COMPUTE_HOLDOUT is False
COMPUTE_HOLDOUT = False

# ----------------------------------------------------------------------
# Placebo: copies of the SPs shifted at random (same shape, other price)
# ----------------------------------------------------------------------
PLACEBO_MIN_SHIFT_TICKS = 40
PLACEBO_MAX_SHIFT_TICKS = 160
PLACEBO_COPIES = 2
RANDOM_SEED = 7

# ----------------------------------------------------------------------
# Path table
# ----------------------------------------------------------------------
PATH_MAX_TICKS = 320             # excursions are measured up to 80 points
TIME_HORIZONS_MIN = [5, 15, 30, 60, 120, 240]
