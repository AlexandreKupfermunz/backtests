"""
Paths and frozen calendar of the "previous range" study (results/preregistration.json).

    Backtests/
        pre_open_box/          older studies (we READ its converted bar files)
        previous_range/
            scripts/           numbered scripts p00 ... (this folder)
            lib/               shared code (markets, sessions, ranges, exits)
            data_cache/        slim bar files, events, outcomes, grid
            results/           preregistration, csv, json (written report: reports/REPORT_PREVIOUS_RANGE.md)

Big intermediate files go to WORK (default previous_range/data_cache, or the PR_WORK variable).
"""
import os
import sys

# The connected folder does not allow deleting or replacing files: no .pyc files for later imports.
sys.dont_write_bytecode = True

SCRIPTS = os.path.dirname(os.path.abspath(__file__))
PR_DIR = os.path.dirname(SCRIPTS)
BACKTESTS = os.path.dirname(PR_DIR)
PRE_OPEN = os.path.join(BACKTESTS, "pre_open_box")
LIB = os.path.join(PR_DIR, "lib")
OUT = os.path.join(PR_DIR, "results")

if "PR_WORK" in os.environ:
    WORK = os.environ["PR_WORK"]
else:
    WORK = os.path.join(PR_DIR, "data_cache")
if "NUMBA_CACHE_DIR" not in os.environ:
    os.environ["NUMBA_CACHE_DIR"] = os.path.join(WORK, "numba_cache")

for p in [LIB, SCRIPTS]:
    if p not in sys.path:
        sys.path.insert(0, p)
os.makedirs(WORK, exist_ok=True)
os.makedirs(OUT, exist_ok=True)

# Source bar files (New York clock, prices in ticks), converted by pre_open_box/studies/multi/m00
SOURCES = {
    "NQ": os.path.join(PRE_OPEN, "data_cache", "nq_fresh", "NQ1000D_ny.parquet"),
    "ES": os.path.join(PRE_OPEN, "data_cache", "multi", "ES_ny.parquet"),
    "GC": os.path.join(PRE_OPEN, "data_cache", "multi", "GC_ny.parquet"),
    "BTC": os.path.join(PRE_OPEN, "data_cache", "multi", "BTC_ny.parquet"),
    "CL": os.path.join(PRE_OPEN, "data_cache", "multi", "CL_ny.parquet"),
    "6E": os.path.join(PRE_OPEN, "data_cache", "multi", "6E_ny.parquet"),
    "RTY": os.path.join(PRE_OPEN, "data_cache", "multi", "RTY_ny.parquet"),
}


def bars_file(asset):
    return os.path.join(WORK, "bars_%s.parquet" % asset)


DISCOVERY = ("2024-02-26", "2025-08-25")
VALIDATION = ("2025-08-26", "2026-06-23")
HOLDOUT = ("2026-06-24", "2026-11-17")
