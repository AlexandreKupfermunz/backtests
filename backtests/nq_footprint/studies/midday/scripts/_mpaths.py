"""
Paths of the midday study (nq_footprint/studies/midday/): signals on the 2 min candles closing from 11:00 to 14:00 (New York).

    nq_footprint/
        lib/                 shared code of the footprint study (footprints, exits, signals)
        scripts/             footprint study f01 ... f11 (we import _paths and a few helpers)
        data_cache/          nq_candles.npz (candles, footprints, ATR)
        studies/midday/
            scripts/         m01 ... (this folder)
            results/         preregistration_midday.json, csv (written report: ../reports/REPORT_MIDDAY.md)

Second prices (path of the trades) come from the NQ / ES spread study:
    nq_es_spread/data_cache/seconds_NQ.npz and minutes.npz (or the NQFP_SECONDS / NQFP_MINUTES variables).
Big files of this study go to WORK/midday.
"""
import os
import sys

sys.dont_write_bytecode = True

M_SCRIPTS = os.path.dirname(os.path.abspath(__file__))
M_DIR = os.path.dirname(M_SCRIPTS)
FP_DIR = os.path.dirname(os.path.dirname(M_DIR))   # nq_footprint/
FP_SCRIPTS = os.path.join(FP_DIR, "scripts")
if FP_SCRIPTS not in sys.path:
    sys.path.insert(0, FP_SCRIPTS)

import _paths  # noqa: E402  (nq_footprint paths, calendar, lib on sys.path)

M_OUT = os.path.join(M_DIR, "results")
M_WORK = os.path.join(_paths.WORK, "midday")
os.makedirs(M_OUT, exist_ok=True)
os.makedirs(M_WORK, exist_ok=True)
if M_SCRIPTS not in sys.path:
    sys.path.insert(0, M_SCRIPTS)

SPREAD_CACHE = os.path.join(_paths.BACKTESTS, "nq_es_spread", "data_cache")
if "NQFP_SECONDS" in os.environ:
    SECONDS_FILE = os.environ["NQFP_SECONDS"]
else:
    SECONDS_FILE = os.path.join(SPREAD_CACHE, "seconds_NQ.npz")
if "NQFP_MINUTES" in os.environ:
    MINUTES_FILE = os.environ["NQFP_MINUTES"]
else:
    MINUTES_FILE = os.path.join(SPREAD_CACHE, "minutes.npz")

# signal window: candle CLOSE from 11:00 (included) to 14:00 (excluded), New York ; half days until 12:55
WIN_START_MIN = 11 * 60
WIN_END_MIN = 14 * 60
EARLY_LAST_MIN = 12 * 60 + 55
