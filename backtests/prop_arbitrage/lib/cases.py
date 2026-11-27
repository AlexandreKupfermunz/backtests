"""Builds the Monte Carlo cases (account x strategy x stream)."""
import json

import numpy as np

from lib import accounts
from lib import config
from lib import evaluate
from lib import montecarlo


def load_selection():
    with open(config.RESULTS_DIR / "selection.json") as handle:
        return json.load(handle)


def sizes_for(account, selection):
    brackets = selection["accounts"][account]["brackets"]
    return {"eval": brackets["eval"]["count"], "phase1": brackets["phase1"]["count"],
            "phase2": brackets["phase2"]["count"]}


def pool_for(account, strategy, flux):
    """Days of the pool: validation for A (CL: all), discovery + validation for B and C."""
    days = evaluate.load_days(account, strategy)
    acc = accounts.ACCOUNTS[account]
    if not acc["split"]:
        pool = days
    elif flux == "A":
        pool = days[days["period"] == "validation"]
    else:
        pool = days[days["period"].isin(["discovery", "validation"])]
    return pool.reset_index(drop=True)


def build_case(account, strategy, flux, selection):
    acc = accounts.ACCOUNTS[account]
    pool = pool_for(account, strategy, flux)
    book = evaluate.load_book(account, strategy)
    long_row = pool["book_row_long"].to_numpy().astype(np.int64)
    side = pool["side"].to_numpy().astype(np.int64)
    case = montecarlo.Case(acc["symbol"], book, long_row, side, sizes_for(account, selection), flux)
    return case, pool
