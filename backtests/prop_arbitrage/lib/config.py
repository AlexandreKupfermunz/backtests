"""Paths and constants shared by all the scripts."""
import sys
from pathlib import Path

# Folder of the prop_arbitrage/ project
PROJECT_DIR = Path(__file__).resolve().parent.parent

# Raw data (read only, never write here)
_REPO = str(PROJECT_DIR.parent.parent)
if _REPO not in sys.path:
    sys.path.insert(0, _REPO)
from shared.paths import DATA_DIR as _DATA_DIR  # noqa: E402
DATA_DIR = Path(_DATA_DIR)
ZIP_1S = DATA_DIR / "Data_1S.zip"

CACHE_DIR = PROJECT_DIR / "data_cache"
RESULTS_DIR = PROJECT_DIR / "results"
REPORTS_DIR = PROJECT_DIR / "reports"

# File name of each asset inside the zip
ZIP_MEMBERS = {
    "NQ": "Data_1S/NQ_1S_1000D.txt",
    "ES": "Data_1S/ES_1S_1000D.txt",
    "GC": "Data_1S/GC_1S_1000D.txt",
    "CL": "Data_1S/CL_1S_180D.txt",
    "NG": "Data_1S/NG_1S_90D.txt",
}

# Tick size and point value (mini / standard contract)
TICK_SIZE = {"NQ": 0.25, "ES": 0.25, "GC": 0.10, "CL": 0.01, "NG": 0.001}
POINT_VALUE = {"NQ": 20.0, "ES": 50.0, "GC": 100.0, "CL": 1000.0, "NG": 10000.0}
