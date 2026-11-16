"""
Paths and frozen periods of the imbalance study (results/nq_imbalance/preregistration.json).

Big files go to data_cache/nq_imbalance (set NQ_IMB_WORK to change it).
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
FILE_TIMEZONE = "Europe/Brussels"        # checked in nq_fresh/n03_timezone.py

ZIP_FILE = os.path.join(DATA_DIR, "NQ_4R_1000D.zip")

if "NQ_IMB_WORK" in os.environ:
    WORK = os.environ["NQ_IMB_WORK"]
else:
    WORK = os.path.join(PROJECT_DIR, "data_cache", "nq_imbalance")
OUT = os.path.join(PROJECT_DIR, "results", "nq_imbalance")

NY_FILE = os.path.join(WORK, "NQ1000D_ny_bidask.parquet")   # all bars, New York clock
SESSION_FILE = os.path.join(WORK, "session_bars.npz")       # bars 03:00-15:55 of the kept days
DAYS_FILE = os.path.join(OUT, "days.csv")

for p in [PROJECT_DIR, os.path.join(PROJECT_DIR, "studies", "multi"), HERE]:
    if p not in sys.path:
        sys.path.insert(0, p)
os.makedirs(WORK, exist_ok=True)
os.makedirs(OUT, exist_ok=True)

# Periods (New York trading date)
DISCOVERY = ("2024-02-26", "2025-08-25")
VALIDATION = ("2025-08-26", "2026-06-23")
HOLDOUT = ("2026-06-24", "2099-12-31")

TICK = 0.25
MNQ_TICK_USD = 0.50
NQ_TICK_USD = 5.00
MNQ_COMMISSION_USD = 1.50
NQ_COMMISSION_USD = 4.00
