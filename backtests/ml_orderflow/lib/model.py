"""
LightGBM models (frozen in results/preregistration_etape2.json).
One regression per target exit and per side. Target = gross ticks, winsorized on the training data.
Each training day has the same total weight (so a crazy day with 3 000 events does not dominate).
"""
import numpy as np
import lightgbm as lgb

import common as C

if C.HORIZON == "60min":
    MIN_CHILD = 300
else:
    MIN_CHILD = 2000

PARAMS = {"objective": "regression", "n_estimators": 250, "learning_rate": 0.03, "num_leaves": 31,
          "min_child_samples": MIN_CHILD, "colsample_bytree": 0.7, "subsample": 0.7, "subsample_freq": 1,
          "reg_lambda": 10.0, "max_bin": 63, "random_state": 1, "n_jobs": 2, "verbose": -1}

# target exits, by name as in exits.config_name
TARGETS_3MIN = {
    "NQ": {"T1": "F1 TP24 SL24", "T2": "F3 TR24", "T3": "F2 TP48 TR24", "T4": "F6 T180"},
    "ES": {"T1": "F1 TP6 SL6", "T2": "F3 TR6", "T3": "F2 TP12 TR6", "T4": "F6 T180"},
}
TARGETS_60MIN = {
    "NQ": {"T1": "F1 TP80 SL80", "T2": "F3 TR80", "T3": "F2 TP160 TR80", "T4": "F6 T3600"},
    "ES": {"T1": "F1 TP24 SL24", "T2": "F3 TR24", "T3": "F2 TP48 TR24", "T4": "F6 T3600"},
}
if C.HORIZON == "60min":
    TARGETS = TARGETS_60MIN
else:
    TARGETS = TARGETS_3MIN
N_BLOCKS = 6


def day_weights(day):
    """Weight 1 / (events of that day): every day has total weight 1."""
    uniq, inv, counts = np.unique(day, return_inverse=True, return_counts=True)
    return 1.0 / counts[inv]


def fit_predict(X_train, y_train, day_train, X_test):
    lo = np.percentile(y_train, 1)
    hi = np.percentile(y_train, 99)
    y = np.clip(y_train, lo, hi)
    m = lgb.LGBMRegressor(**PARAMS)
    m.fit(X_train, y, sample_weight=day_weights(day_train))
    return m.predict(X_test), m


def blocks_of_days(days_sorted):
    """Split the sorted list of days into N_BLOCKS consecutive blocks of (almost) equal size."""
    return np.array_split(np.asarray(days_sorted), N_BLOCKS)
