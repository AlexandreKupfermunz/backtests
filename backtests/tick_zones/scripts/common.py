"""Shared tools: reading the binary files, sessions, rolls, periods."""
import os
import sys
import numpy as np
import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))   # tick_zones/
DATA = os.path.join(ROOT, "data_cache")
BACKTESTS = os.path.dirname(ROOT)
_REPO = os.path.dirname(BACKTESTS)
if _REPO not in sys.path:
    sys.path.insert(0, _REPO)
from shared.paths import DATABENTO_DIR  # noqa: E402
BASE = pd.Timestamp("2023-01-01")

SEC_DT = np.dtype([("t", "<i4"), ("o", "<i4"), ("h", "<i4"), ("l", "<i4"), ("c", "<i4"),
                   ("vol", "<i4"), ("bidv", "<i4"), ("askv", "<i4"), ("norders", "<u2"),
                   ("big_b", "<u2"), ("big_a", "<u2"), ("sweep_b", "u1"), ("sweep_a", "u1"),
                   ("maxorder", "<u2")])
FP_DT = np.dtype([("minute", "<i4"), ("price", "<i4"), ("bidv", "<i4"), ("askv", "<i4")])

# Pre-registered periods (session date = date of the session end, 18:00 -> 17:00)
PERIODS = [
    ("holdoutA", "2023-09-01", "2024-02-23"),
    ("discovery", "2024-02-26", "2025-08-25"),
    ("validation", "2025-08-26", "2026-06-23"),
    ("holdoutB", "2026-06-24", "2026-12-31"),
]


def load_sec(fields):
    parts = []
    for k in range(1, 5):
        m = np.fromfile(os.path.join(DATA, "sec_%d.bin" % k), dtype=SEC_DT)
        parts.append({f: m[f].copy() for f in fields})
        del m
    return {f: np.concatenate([p[f] for p in parts]) for f in fields}


def to_time(t):
    return BASE + pd.to_timedelta(t, unit="s")


def session_day(t):
    """Session day as an integer (days since BASE): a session starts at 18:00 the evening before."""
    return (np.asarray(t, dtype=np.int64) + 6 * 3600) // 86400


def third_friday(y, m):
    d = pd.Timestamp(year=y, month=m, day=1)
    first_fri = d + pd.Timedelta(days=(4 - d.dayofweek) % 7)
    return first_fri + pd.Timedelta(days=14)


def roll_sessions():
    """Monday session of the expiry week (March, June, Sept, Dec): contract roll."""
    out = []
    for y in range(2023, 2027):
        for m in (3, 6, 9, 12):
            out.append(third_friday(y, m) - pd.Timedelta(days=4))
    return out


def contract_id(day_int):
    """Contract number for each session (integer days since BASE)."""
    rolls = np.array([(r - BASE).days for r in roll_sessions()])
    return np.searchsorted(rolls, day_int, side="right")


def period_of(day_int):
    days = BASE + pd.to_timedelta(np.asarray(day_int), unit="D")
    lab = np.full(len(days), "", dtype=object)
    for name, a, b in PERIODS:
        msk = (days >= pd.Timestamp(a)) & (days <= pd.Timestamp(b))
        lab[msk] = name
    return lab
