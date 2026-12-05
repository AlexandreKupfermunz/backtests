"""
Paths of the VWAP regimes study. Import it first in every script.

The scripts use paths relative to the vwap_regimes/ folder ("data_cache/...", "results/...").
This module puts vwap_regimes/ on sys.path (for "from lib ...") and makes it the working folder,
so a script can be started from anywhere:  python scripts/r02_build.py ...
File arguments (sys.argv) are read AFTER this import, so relative ones are relative to vwap_regimes/.
"""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))   # vwap_regimes/
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)
os.chdir(ROOT)
os.makedirs("data_cache", exist_ok=True)
os.makedirs("results", exist_ok=True)
