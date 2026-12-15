"""
Settings for the trend + noise band strategy backtest.
All times are New York time. All prices are in index points.
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
CACHE_DIR = ROOT / "data_cache"
RESULTS_DIR = ROOT / "results"

# Raw Sierra Chart 1-second exports: Quant/Data/Data_1S (see shared/paths.py)
_REPO = str(ROOT.parent.parent)
if _REPO not in sys.path:
    sys.path.insert(0, _REPO)
from shared.paths import DATA_DIR as _DATA_DIR  # noqa: E402
DATA_DIR = Path(_DATA_DIR) / "Data_1S"
RAW_FILES = {
    "NQ": "NQ_1S_1000D.txt",
    "ES": "ES_1S_1000D.txt",
}

# Time zone of the timestamps in the Sierra export.
# The earlier studies converted Brussels -> New York, so this is the default.
# s01_build_bars.py checks it (the volume jump must land on 09:30 NY).
SOURCE_TZ = "Europe/Brussels"
TARGET_TZ = "America/New_York"

# Contract specs: tick size, point value in $, round-trip commission in $.
MARKETS = {
    "NQ": {"tick": 0.25, "point_value": 20.0, "commission_rt": 4.50},
    "ES": {"tick": 0.25, "point_value": 50.0, "commission_rt": 4.50},
}

BAR_MINUTES = 5

# The published rules (base case).
BASE_PARAMS = {
    "ma_len": 16,            # rising simple moving average of the close
    "breakout_len": 8,       # close above the high of the previous N bars
    "er_len": 20,            # Kaufman efficiency ratio window
    "er_min": 0.40,
    "noise_days": 14,        # days used for the noise band
    "noise_gap_adjust": True,  # Zarattini et al.: max(open, prev close) for the upper band
    "atr_len": 14,
    "stop_atr": 2.0,
    "trail_atr": 3.5,        # 0 = no trailing stop
    "first_entry": "09:40",
    "last_entry": "15:00",
    "flat_time": "15:55",
    "slippage_ticks": 1.0,   # per fill (entry and exit)
}

# Grid of 80 settings: 4 x 4 x 5.
GRID = {
    "ma_len": [12, 16, 20, 24],
    "breakout_len": [6, 8, 10, 12],
    "er_min": [0.30, 0.35, 0.40, 0.45, 0.50],
}

N_RANDOM_RUNS = 2000
RANDOM_SEED = 12345
