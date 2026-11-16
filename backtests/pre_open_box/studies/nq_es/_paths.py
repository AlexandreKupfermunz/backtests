"""Paths and frozen calendar of the NQ / ES study (results/nq_es/preregistration.json)."""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
PROJECT_DIR = os.path.dirname(os.path.dirname(HERE))   # pre_open_box/
OUT = os.path.join(PROJECT_DIR, "results", "nq_es")
if "NQ_ES_WORK" in os.environ:
    WORK = os.environ["NQ_ES_WORK"]
else:
    WORK = os.path.join(PROJECT_DIR, "data_cache", "nq_es")

# NQ bars in New York time, built by nq_fresh/n02_build_ny.py (read by nq_fresh/fresh_arrays.py)
if "NQ_FRESH_WORK" in os.environ:
    NQ_FRESH_WORK = os.environ["NQ_FRESH_WORK"]
else:
    NQ_FRESH_WORK = os.path.join(PROJECT_DIR, "data_cache", "nq_fresh")
NY_FILE = os.path.join(NQ_FRESH_WORK, "NQ1000D_ny.parquet")

for p in [PROJECT_DIR, os.path.join(PROJECT_DIR, "studies", "nq_fresh"), HERE]:
    if p not in sys.path:
        sys.path.insert(0, p)
os.makedirs(WORK, exist_ok=True)
os.makedirs(OUT, exist_ok=True)

DISCOVERY = ("2024-02-26", "2025-08-25")
VALIDATION = ("2025-08-26", "2026-06-23")
HOLDOUT_START = "2026-06-24"          # closed: no R is computed on these days before the final step
