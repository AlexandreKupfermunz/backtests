"""
Paths, frozen calendar and shared constants of the NQ / ES spread study (results/preregistration.json).

Folder layout (next to pre_open_box):
    Backtests/
        pre_open_box/              older studies (we only READ its parquet caches and a few helpers)
        nq_es_spread/
            scripts/              numbered scripts s01 ... (this folder)
            lib/                  shared code (levels, alignment, signals, simulation)
            data_cache/           aligned arrays (rebuilt by s01 and s02)
            results/              preregistration, csv, json (written report: reports/REPORT_SPREAD.md)

Big intermediate files go to WORK. Default: nq_es_spread/data_cache.
Set the environment variable NQES_WORK to put them somewhere else.
"""
import os
import sys

# The connected folder does not allow deleting or replacing files: Python's .pyc updates would leave
# temporary files in __pycache__. No bytecode files for the modules imported after this one.
sys.dont_write_bytecode = True

SCRIPTS = os.path.dirname(os.path.abspath(__file__))
SPREAD_DIR = os.path.dirname(SCRIPTS)
BACKTESTS = os.path.dirname(SPREAD_DIR)
PRE_OPEN = os.path.join(BACKTESTS, "pre_open_box")
LIB = os.path.join(SPREAD_DIR, "lib")
OUT = os.path.join(SPREAD_DIR, "results")

if "NQES_WORK" in os.environ:
    WORK = os.environ["NQES_WORK"]
else:
    WORK = os.path.join(SPREAD_DIR, "data_cache")

# inputs (read only)
NQ_FILE = os.path.join(PRE_OPEN, "data_cache", "nq_fresh", "NQ1000D_ny.parquet")
ES_FILE = os.path.join(PRE_OPEN, "data_cache", "multi", "ES_ny.parquet")
NQ_1MIN_RAW = os.path.join(PRE_OPEN, "data_cache", "multi", "raw_NQ_1min.parquet")
ES_1R_RAW = os.path.join(PRE_OPEN, "data_cache", "multi", "raw_ES_1R.parquet")
ES_4R_RAW = os.path.join(PRE_OPEN, "data_cache", "multi", "raw_ES_4R.parquet")

# outputs of s01 / s02
OFFSETS_FILE = os.path.join(WORK, "day_offsets.csv")
MINUTES_FILE = os.path.join(WORK, "minutes.npz")
SECONDS_FILE = {"NQ": os.path.join(WORK, "seconds_NQ.npz"), "ES": os.path.join(WORK, "seconds_ES.npz")}

# numba cache in data_cache (the connected folder does not allow deleting files, which leaves
# temporary numba files in lib/__pycache__ otherwise)
if "NUMBA_CACHE_DIR" not in os.environ:
    os.environ["NUMBA_CACHE_DIR"] = os.path.join(WORK, "numba_cache")

for p in [PRE_OPEN, LIB, SCRIPTS]:
    if p not in sys.path:
        sys.path.insert(0, p)
os.makedirs(WORK, exist_ok=True)
os.makedirs(OUT, exist_ok=True)

# frozen calendar (same dates as the earlier NQ / ES studies)
DISCOVERY = ("2024-02-26", "2025-08-25")
VALIDATION = ("2025-08-26", "2026-06-23")
HOLDOUT_START = "2026-06-24"      # closed: nothing is computed on these days before the final step
FIRST_DAY = "2024-02-26"
