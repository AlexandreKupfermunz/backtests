"""
Paths shared by every backtest.

Layout on disk:

    Quant/
        Data/                  raw exports (Sierra Chart txt / zip files). Not in git.
        Databendo/             Databento files (options definitions). Not in git.
        Backtests/             this repository
            shared/            this module
            backtests/<name>/  one folder per backtest

The raw data folder can be moved: set the environment variable QUANT_DATA
(and QUANT_DATABENTO for the Databento folder).
"""
import os

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BACKTESTS_DIR = os.path.join(REPO_ROOT, "backtests")
QUANT_DIR = os.path.dirname(REPO_ROOT)

if "QUANT_DATA" in os.environ:
    DATA_DIR = os.environ["QUANT_DATA"]
else:
    DATA_DIR = os.path.join(QUANT_DIR, "Data")

if "QUANT_DATABENTO" in os.environ:
    DATABENTO_DIR = os.environ["QUANT_DATABENTO"]
else:
    DATABENTO_DIR = os.path.join(QUANT_DIR, "Databendo")


def backtest_dir(name):
    """Folder of one backtest, for example backtest_dir("pre_open_box")."""
    return os.path.join(BACKTESTS_DIR, name)
