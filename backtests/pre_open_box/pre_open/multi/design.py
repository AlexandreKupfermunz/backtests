"""
Frozen design of the multi-market study. Written BEFORE any strategy result
(copied into results/multi/preregistration.json by multi/m02_preregistration.py).
Change nothing here after the first result; add an amendment instead.
"""
import numpy as np

# Markets whose data covers the calendar. CL, 6E and RTY: add them here once their files start in Feb 2024
# (today they start in June / September 2026, inside the hold-out).
MARKETS_READY = ["NQ", "ES", "GC", "BTC"]

# ---------------------------------------------------------------- calendar (NYSE days, 55 / 30 / 15 %)
FIRST_DAY = "2024-02-22"
DISCOVERY = ("2024-02-22", "2025-08-25")
VALIDATION = ("2025-08-26", "2026-06-23")
HOLDOUT = ("2026-06-24", "2026-11-17")
N_DISCOVERY_BLOCKS = 4            # stability: at least 3 of 4 consecutive discovery blocks positive

# ---------------------------------------------------------------- grid (one cell = market x session x side)
TIMEFRAMES = [1, 2, 3, 5, 10, 15]
TARGETS = [1.0, 1.5, 2.0, 2.5, 3.0, 4.0, 5.0, 6.0, 8.0, 10.0]      # + "no target" (last column)
TARGET_LABELS = ["1", "1.5", "2", "2.5", "3", "4", "5", "6", "8", "10", "none"]
STOPS = ["box", "box_mid", "candle", "atr1", "atr2", "atr3"]
STOP_LABELS = {"box": "other side of the box", "box_mid": "middle of the box",
               "candle": "extreme of the signal candle", "atr1": "ATR(14) x 1", "atr2": "ATR(14) x 2",
               "atr3": "ATR(14) x 3"}
ATR_MULT = {"atr1": 1.0, "atr2": 2.0, "atr3": 3.0}
FLATS = ["session", "early"]
SIDES = ["long", "short"]
N_CONFIGS_PER_CELL = len(TIMEFRAMES) * (len(TARGETS) + 1) * len(STOPS) * len(FLATS)   # 792

# ---------------------------------------------------------------- statistics
MIN_TRADES_CONFIG = 100      # a config is "evaluable" with at least this many discovery trades
MIN_TRADES_CELL = 100        # decision rule 1
SHARE_BOX_POSITIVE = 0.70    # decision rule 2
N_NULL_RUNS = 2000           # sign flips (500 cannot pass Benjamini-Hochberg with 38 cells: min p = 0.002)
NULL_SEED = 7
BH_Q = 0.05
N_CELLS_FAMILY = 38          # BH family size; cells not tested count as p = 1
PBO_BLOCKS = 10
PLACEBO_SHIFTS_MIN = [90, 210]
BOX_CHECK_MINUTES = [15, 60]

# ---------------------------------------------------------------- cost rule for the grid
MIN_RISK_COST_MULT = 4.0     # no trade if the risk is below 4 x (commission + 2 slippages), all in ticks


def min_risk_ticks(market):
    return MIN_RISK_COST_MULT * (market.commission_ticks() + 2 * market.slip_ticks)


# ---------------------------------------------------------------- the 38 cells (table 4.5)
def all_cells(markets):
    cells = []
    for key in ["NQ", "ES", "RTY", "GC", "CL", "6E", "BTC"]:
        for sess in markets[key].sessions:
            for side in SIDES:
                cells.append((key, sess, side))
    return cells


def config_index(tf_i, stop_i, flat_i, target_i):
    n_t = len(TARGETS) + 1
    return ((tf_i * len(STOPS) + stop_i) * len(FLATS) + flat_i) * n_t + target_i


def config_name(tf_i, stop_i, flat_i, target_i):
    return (str(TIMEFRAMES[tf_i]) + "min|" + STOPS[stop_i] + "|tp" + TARGET_LABELS[target_i]
            + "|flat_" + FLATS[flat_i])


def all_config_names():
    names = []
    for a in range(len(TIMEFRAMES)):
        for b in range(len(STOPS)):
            for c in range(len(FLATS)):
                for d in range(len(TARGETS) + 1):
                    names.append(config_name(a, b, c, d))
    return names
