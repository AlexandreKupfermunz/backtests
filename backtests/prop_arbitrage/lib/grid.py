"""Pre-registered grid: brackets of the plan and position sizes."""

# The 3 bracket shapes of the plan, in $ (stop = stop distance, without costs)
BRACKETS = {
    "eval": {"stop": 2000.0, "target": 1200.0, "kind": "mini", "sizes": [1, 2, 4]},
    "phase1": {"stop": 1950.0, "target": 5100.0, "kind": "mini", "sizes": [1, 2, 4]},
    "phase2": {"stop": 300.0, "target": 300.0, "kind": "micro", "sizes": [1, 2, 4]},
}
STRATEGY_NAMES = ["A", "B"]

# Accounts tested for the edge (CL too short, ES = separate control)
EDGE_ACCOUNTS = ["NQ_US", "NQ_ASIA", "GC_US", "GC_ASIA"]
CONTROL_ACCOUNTS = ["ES_US"]

# Rule for choosing the size (not based on the P&L):
# the stop distance in points must be the closest to
# NOISE_FRACTION x median range of the window over the discovery period.
NOISE_FRACTION = 0.50

RANDOM_DRAWS = 2000
RANDOM_SEED = 20261127
BH_ALPHA = 0.10
