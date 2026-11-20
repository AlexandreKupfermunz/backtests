"""
Paths and frozen calendar of the box_us_open study (results/preregistration.json).

    Backtests/box_us_open/
        scripts/      p00 ... (this folder)
        lib/          markets, days, engine, grid_def
        results/      preregistration, csv, json (written report: reports/REPORT_BOX_US_OPEN.md)
        data_cache/   bar files (copied from previous_range/data_cache), days, grid outputs
"""
import os
import sys

sys.dont_write_bytecode = True

SCRIPTS = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(SCRIPTS)
LIB = os.path.join(ROOT, "lib")
OUT = os.path.join(ROOT, "results")
if "BOX_WORK" in os.environ:
    WORK = os.environ["BOX_WORK"]
else:
    WORK = os.path.join(ROOT, "data_cache")
if "NUMBA_CACHE_DIR" not in os.environ:
    os.environ["NUMBA_CACHE_DIR"] = os.path.join(WORK, "numba_cache")
for p in [LIB, SCRIPTS]:
    if p not in sys.path:
        sys.path.insert(0, p)
os.makedirs(WORK, exist_ok=True)
os.makedirs(OUT, exist_ok=True)

DISCOVERY = ("2024-02-26", "2025-08-25")
VALIDATION = ("2025-08-26", "2026-06-23")
HOLDOUT = ("2026-06-24", "2026-11-17")


def bars_file(asset):
    return os.path.join(WORK, "bars_%s.parquet" % asset)


def period_of(date):
    if DISCOVERY[0] <= date <= DISCOVERY[1]:
        return "disc"
    if VALIDATION[0] <= date <= VALIDATION[1]:
        return "val"
    if HOLDOUT[0] <= date <= HOLDOUT[1]:
        return "hold"
    return "none"
