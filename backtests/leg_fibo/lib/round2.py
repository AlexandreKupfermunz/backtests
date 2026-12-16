"""Round 2: signals 'Fibonacci + value areas of the previous legs'."""
import os

import numpy as np

import config
from lib import grid as GR

AREAS = ["none", "cover2", "cover3", "inside2", "inside3", "two3"]
TRENDS = ["none", "30m", "1h", "4h"]


def load(market):
    d = GR.load(market)
    z = np.load(os.path.join(config.WORK, "previous_%s.npz" % market))
    for k in z.files:
        d[k] = z[k]
    return d


def area_mask(d, name):
    """
    coverN  : the value area of at least one of the last N legs covers at least half of the zone
    insideN : at least half of the value area of one of the last N legs is inside the zone
    two3    : at least two of the last 3 legs have a value area that covers half of the zone
    """
    cover = np.nan_to_num(d["cover"])
    inside = np.nan_to_num(d["inside"])
    if name == "none":
        return np.ones(len(cover), bool)
    if name == "cover2":
        return (cover[:, :2] >= 0.5).any(1)
    if name == "cover3":
        return (cover >= 0.5).any(1)
    if name == "inside2":
        return (inside[:, :2] >= 0.5).any(1)
    if name == "inside3":
        return (inside >= 0.5).any(1)
    return (cover >= 0.5).sum(1) >= 2


def trend_mask(d, name, entry):
    if name == "none":
        return np.ones(len(d["cover"]), bool)
    if entry == "react":
        return d["react_" + name] == 1
    return d["conf_" + name] == 1


def rows_of(d, tf, k, area, trend, entry, exit_index, period):
    """Trades of a setting, one position at a time."""
    en = {"mid": 0, "react": 2}[entry]
    ok = (d["meta"][:, 2] == tf) & (d["meta"][:, 3] == k) & (d["period"] == period)
    ok &= area_mask(d, area) & trend_mask(d, trend, entry) & np.isfinite(d["risk"][:, en, exit_index])
    return GR.one_position(np.flatnonzero(ok), d["t_fill"][:, en], d["t_exit"][:, en, exit_index])
