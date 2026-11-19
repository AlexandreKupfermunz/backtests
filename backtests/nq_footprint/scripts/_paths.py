"""
Paths and frozen calendar of the NQ footprint study (results/preregistration.json).

    Backtests/
        pre_open_box/              older studies (we READ its caches and a few helpers)
        nq_footprint/
            scripts/           numbered scripts f01 ... (this folder)
            lib/               shared code (bars, footprints, exits, grid)
            data_cache/        bars with bid / ask volume, footprint features, outcomes
            results/           preregistration, csv, json (written report: reports/REPORT_FOOTPRINT.md)

Big intermediate files go to WORK (default nq_footprint/data_cache, or the NQFP_WORK variable).
"""
import os
import sys

# The connected folder does not allow deleting or replacing files: no .pyc files for later imports.
sys.dont_write_bytecode = True

SCRIPTS = os.path.dirname(os.path.abspath(__file__))
FP_DIR = os.path.dirname(SCRIPTS)
BACKTESTS = os.path.dirname(FP_DIR)
PRE_OPEN = os.path.join(BACKTESTS, "pre_open_box")
if PRE_OPEN not in sys.path:
    sys.path.insert(0, PRE_OPEN)
import config as _pre_open_config  # noqa: E402  (pre_open_box/config.py, DATA_DIR from shared/paths.py)
DATA_DIR = _pre_open_config.DATA_DIR
LIB = os.path.join(FP_DIR, "lib")
OUT = os.path.join(FP_DIR, "results")

if "NQFP_WORK" in os.environ:
    WORK = os.environ["NQFP_WORK"]
else:
    WORK = os.path.join(FP_DIR, "data_cache")
if "NUMBA_CACHE_DIR" not in os.environ:
    os.environ["NUMBA_CACHE_DIR"] = os.path.join(WORK, "numba_cache")

NQ_RAW = os.path.join(PRE_OPEN, "data_cache", "nq_fresh", "raw_NQ_1000D.parquet")    # Brussels clock, with bv / av
NQ_BARS = os.path.join(WORK, "NQ_ny_ba.parquet")
ES_BARS = {"ES_1R": os.path.join(WORK, "ES_1R_ny_ba.parquet"), "ES_4R": os.path.join(WORK, "ES_4R_ny_ba.parquet")}
ES_SOURCES = {"ES_1R": ("1000D_DATA.zip", "1000D_DATA/ES_1R_1000D.txt", "Europe/Brussels"),
              "ES_4R": ("ES_4R_100D.zip", "ES_4R_100D.txt", "America/New_York")}
DAYS_FILE = os.path.join(WORK, "nq_days.csv")
CANDLES_FILE = os.path.join(WORK, "nq_candles.npz")

for p in [PRE_OPEN, LIB, SCRIPTS]:
    if p not in sys.path:
        sys.path.insert(0, p)
os.makedirs(WORK, exist_ok=True)
os.makedirs(OUT, exist_ok=True)

DISCOVERY = ("2024-02-26", "2025-08-25")
VALIDATION = ("2025-08-26", "2026-06-23")
HOLDOUT = ("2026-06-24", "2026-11-18")
