"""
Signals of the "previous range" study: reference x L x entry mode x minimum distance, per cell (asset x session).
"""
import numpy as np
import pandas as pd

from ranges import L_LIST, MODES, REFS

MIN_DIST = [0.0, 0.1, 0.25]
SEARCH_ASSETS = ["NQ", "ES", "GC", "BTC"]
SESSIONS = ["asia", "europe", "ny"]


def signal_table(assets=None):
    if assets is None:
        assets = SEARCH_ASSETS
    rows = []
    for a in assets:
        for s in SESSIONS:
            for ref in REFS:
                for L in L_LIST:
                    for mode in MODES:
                        for md in MIN_DIST:
                            rows.append({"asset": a, "session": s, "ref": ref, "L": L, "mode": mode, "min_dist_D": md,
                                         "cell": "%s|%s" % (a, s)})
    t = pd.DataFrame(rows)
    t.index.name = "sig"
    return t


def members(ev, row):
    """Rows (positions in ev) of the events of one signal."""
    ok = (ev["session"].values == row["session"]) & (ev["ref"].values == row["ref"]) & (ev["L"].values == row["L"])
    ok = ok & (ev["mode"].values == row["mode"]) & (ev["dist0"].values >= row["min_dist_D"] * ev["D"].values - 1e-9)
    return np.flatnonzero(ok)
