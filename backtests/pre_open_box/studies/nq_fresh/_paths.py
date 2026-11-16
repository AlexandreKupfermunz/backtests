"""
Paths and frozen blocks of the fresh NQ test (results/nq_fresh/preregistration.json).

Big intermediate files (about 1 GB) go to WORK. Default: data_cache/nq_fresh.
Set the environment variable NQ_FRESH_WORK to put them somewhere else.
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
PROJECT_DIR = os.path.dirname(os.path.dirname(HERE))   # pre_open_box/
if PROJECT_DIR not in sys.path:
    sys.path.insert(0, PROJECT_DIR)
import config  # noqa: E402  (pre_open_box/config.py, DATA_DIR from shared/paths.py)
DATA_DIR = config.DATA_DIR

MEMBER = "NQ_4R_1000D.txt"
FILE_TIMEZONE = "Europe/Brussels"        # checked in n03_timezone.py

ZIP_FILE = os.path.join(DATA_DIR, "NQ_4R_1000D.zip")

if "NQ_FRESH_WORK" in os.environ:
    WORK = os.environ["NQ_FRESH_WORK"]
else:
    WORK = os.path.join(PROJECT_DIR, "data_cache", "nq_fresh")
OUT = os.path.join(PROJECT_DIR, "results", "nq_fresh")

RAW_FILE = os.path.join(WORK, "raw_NQ_1000D.parquet")
NY_FILE = os.path.join(WORK, "NQ1000D_ny.parquet")
OLD_NY_FILE = os.path.join(PROJECT_DIR, "data_cache", "multi", "NQ_ny.parquet")

for p in [PROJECT_DIR, os.path.join(PROJECT_DIR, "studies", "multi"), HERE]:
    if p not in sys.path:
        sys.path.insert(0, p)
os.makedirs(WORK, exist_ok=True)
os.makedirs(OUT, exist_ok=True)

# Blocks of the pre-registration (local date of the session)
SEEN = [("2024-01-02", "2026-04-10"), ("2026-09-14", "2026-11-16")]
BLOCK_B = ("2026-04-13", "2026-07-31")
BLOCK_C = ("2026-08-03", "2026-09-11")
BLOCK_D = ("2026-11-17", "2099-12-31")


def in_ranges(dates, ranges):
    """dates: pandas DatetimeIndex or Series. Returns a numpy bool array."""
    import numpy as np
    mask = np.zeros(len(dates), dtype=bool)
    for start, end in ranges:
        inside = (dates >= start) & (dates <= end)
        mask = mask | np.asarray(inside)
    return mask
