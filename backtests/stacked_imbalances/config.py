"""
Settings of the "3 in a row" study (stacked diagonal imbalances used as support / resistance).

Reuses the footprint reconstruction of volume_gap (candles of t minutes, volume bid / ask per tick).
    Backtests/volume_gap/data_cache/   bars_<MKT>.npz, candles_<MKT>_<t>.npz  (made by volume_gap/scripts/v01_candles.py)
    Backtests/stacked_imbalances/        this study
"""
import os
import sys

sys.dont_write_bytecode = True

TS_DIR = os.path.dirname(os.path.abspath(__file__))
BACKTESTS = os.path.dirname(TS_DIR)
VG_DIR = os.path.join(BACKTESTS, "volume_gap")
VG_CACHE = os.path.join(VG_DIR, "data_cache")
WORK = os.path.join(TS_DIR, "data_cache")
OUT = os.path.join(TS_DIR, "results")
if "NUMBA_CACHE_DIR" not in os.environ:
    os.environ["NUMBA_CACHE_DIR"] = os.path.join(WORK, "numba_cache")
os.makedirs(WORK, exist_ok=True)
os.makedirs(OUT, exist_ok=True)

# market: tick size, row size in ticks, commission round trip (points), point value $ (micro), scale of fixed
# distances (NQ points -> ES points)
MARKETS = {
    "NQ": {"tick": 0.25, "row": 4, "comm": 0.75, "pv": 2.0, "scale": 1.0},
    "ES": {"tick": 0.25, "row": 1, "comm": 0.30, "pv": 5.0, "scale": 0.25},
}

DISCOVERY = ("2024-02-26", "2025-08-25")
VALIDATION = ("2025-08-26", "2026-06-23")
HOLDOUT = ("2026-06-24", "2026-11-18")

TIMEFRAMES = [1, 2, 3, 5]
RATIOS = [3.0, 4.0, 5.0]          # imbalance threshold x (300 %, 400 %, 500 %)
IMB_MIN_VOL = 5.0
STACK_MIN = [2, 3, 4]             # imbalances in a row

STACK_START = 8 * 60              # stack candle starts at 08:00 or later (New York)
STACK_END = 15 * 60 + 30          # and closes at 15:30 or earlier
CANCEL = 15 * 60 + 50             # orders cancelled at 15:50
FLAT = 15 * 60 + 55
MAX_LIFE_MIN = 120                # a level lives at most 120 minutes after the stack candle closes
EXPIRIES = [30, 120]              # order valid 30 or 120 minutes after the stack candle closes

# Distances in NQ points (multiplied by "scale" for the ES), converted to ticks in the code
CLEAR_PTS = 2.0                   # the level is "armed" once price trades 2 points away from it
NEAR_PTS = [1.0, 2.0]             # D: "price came close to the level" = within D points of its near edge
REACT_PTS = 3.0                   # ... and then moved away by 3 more points without touching -> level dead
DWELL_SEC = 60                    # ... or stayed within D points for 60 s without touching -> level dead

THROUGH = 1                       # a limit is filled only if price trades 1 tick through it
SLIP = 1                          # stops and time exits lose 1 tick
