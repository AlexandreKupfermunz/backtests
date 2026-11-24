"""
Settings of the volume gap study (paths, calendar, costs, footprint rules).

    Backtests/
        nq_footprint/data_cache/NQ_ny_ba.parquet   NQ 4 tick range bars, bid / ask volume, New York time
        nq_footprint/data_cache/ES_1R_ny_ba.parquet ES 1 tick range bars (almost the true footprint)
        volume_gap/                                 this study
            lib/          shared code
            scripts/      numbered scripts v01 ... (run them in order)
            data_cache/   big intermediate files (can be rebuilt)
            results/      csv, json, png, report

The data folder can be changed with the VG_DATA environment variable.
"""
import os
import sys

sys.dont_write_bytecode = True     # the connected folder does not allow replacing files

VG_DIR = os.path.dirname(os.path.abspath(__file__))
BACKTESTS = os.path.dirname(VG_DIR)
if "VG_DATA" in os.environ:
    DATA = os.environ["VG_DATA"]
else:
    DATA = os.path.join(BACKTESTS, "nq_footprint", "data_cache")
WORK = os.path.join(VG_DIR, "data_cache")
OUT = os.path.join(VG_DIR, "results")
if "NUMBA_CACHE_DIR" not in os.environ:
    os.environ["NUMBA_CACHE_DIR"] = os.path.join(WORK, "numba_cache")
os.makedirs(WORK, exist_ok=True)
os.makedirs(OUT, exist_ok=True)

MARKETS = {
    # name: (bar file, tick size, reconstruction method, point value $, commission round trip in points)
    "NQ": ("NQ_ny_ba.parquet", 0.25, "M2", 2.0, 0.75),     # traded as MNQ: 2 $ per point, 1.50 $ round trip
    "ES": ("ES_1R_ny_ba.parquet", 0.25, "REF", 5.0, 0.30),  # traded as MES: 5 $ per point, 1.50 $ round trip
}

# Same calendar as nq_footprint (the hold-out is never opened here)
DISCOVERY = ("2024-02-26", "2025-08-25")
VALIDATION = ("2025-08-26", "2026-06-23")
HOLDOUT = ("2026-06-24", "2026-11-18")

# Session, New York time, in minutes after midnight
SESSION_START = 7 * 60          # candles are built from 07:00 (ATR warm up)
SIGNAL_START = 8 * 60           # the gap candle must start at 08:00 or later
SETUP_END = 15 * 60 + 45        # the gap must be confirmed (close of candle i + m) before 15:45
FLAT = 15 * 60 + 55             # every position is closed at 15:55
SESSION_END = 16 * 60

TIMEFRAMES = [1, 2, 3, 5]        # t, candle length in minutes
ATR_LEN = 14

# Diagonal imbalances, as on your Sierra Chart screenshots (checked by hand on the example of 21:35)
#   sell at row p : bid(p) >= R x ask(p + 1 tick) and bid(p) >= IMB_MIN_VOL
#   buy  at row p : ask(p) >= R x bid(p - 1 tick) and ask(p) >= IMB_MIN_VOL
IMB_RATIO = 4.0
IMB_MIN_VOL = 5.0

# Fills and costs
SLIP_TICKS_STOP = 1              # stop and market exits lose 1 tick
LIMIT_THROUGH_TICKS = 1          # a limit order is filled only if price trades 1 tick through it
