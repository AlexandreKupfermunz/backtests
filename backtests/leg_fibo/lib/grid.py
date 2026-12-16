"""Filters of the grid and fast statistics."""
import itertools
import os

import numpy as np

import config
from lib import engine as E
from lib import trend as T

VP = ["none", "poc_zone", "poc_5", "va", "near"]
DP = ["none", "zone_buy", "dpoc"]
TPO = ["none", "tpoc", "no_single", "single"]
OF = ["none", "delta_pos", "absorb", "imb2", "volume"]


def load(market):
    z = np.load(os.path.join(config.WORK, "events_%s.npz" % market))
    d = {k: z[k] for k in z.files}
    com = config.MARKETS[market]["commission"]
    d["R"] = (d["pnl"] - com) / d["risk"]           # net R of the trade
    d["Rm"] = (d["mir"] - com) / d["risk"]          # net R of the mirror
    d["net"] = d["pnl"] - com
    return d


def in_zone(r):
    return (r >= config.ZONE_LO) & (r <= config.ZONE_HI)


def masks(d, entry):
    """Dict of dicts: family -> option -> boolean mask over the events."""
    e = d["ev"]
    n = len(e)
    yes = np.ones(n, bool)
    poc, val, vah = e[:, 6], e[:, 7], e[:, 8]
    in_va = (vah <= config.ZONE_MID) & (config.ZONE_MID <= val)
    if entry == "react":
        near = in_zone(poc) & (e[:, 21] == 1) & (e[:, 22] == 1)
        when = "htf_react_"
    else:
        near = in_zone(poc) & in_va
        when = "htf_conf_"
    out = {"htf": {"none": yes}}
    for name in T.NAMES[1:]:
        out["htf"][name] = d[when + name] == 1
    out["vp"] = {"none": yes, "poc_zone": in_zone(poc), "poc_5": np.abs(poc - config.ZONE_MID) <= 0.05,
                 "va": in_va, "near": near}
    out["dp"] = {"none": yes, "zone_buy": e[:, 9] > 0, "dpoc": in_zone(e[:, 10])}
    out["tpo"] = {"none": yes, "tpoc": in_zone(e[:, 11]), "no_single": e[:, 12] >= 2, "single": e[:, 12] <= 1}
    out["of"] = {"none": yes}
    if entry == "react":
        bar_up = e[:, 18]
        out["of"]["delta_pos"] = bar_up > 0
        out["of"]["absorb"] = bar_up < 0
        out["of"]["imb2"] = e[:, 20] >= 2
        out["of"]["volume"] = e[:, 19] >= 1.5
    return out


def settings(m):
    return list(itertools.product(m["htf"], m["vp"], m["dp"], m["tpo"], m["of"]))


def matrix(m, rows, sets):
    W = np.zeros((len(sets), len(rows)), np.float32)
    for i, s in enumerate(sets):
        w = np.ones(len(rows), bool)
        for fam, opt in zip(["htf", "vp", "dp", "tpo", "of"], s):
            w &= m[fam][opt][rows]
        W[i] = w
    return W


def stats(W, R):
    """count, mean, t for each (setting, exit). nan = no trade."""
    ok = np.isfinite(R).astype(np.float32)
    x = np.nan_to_num(R).astype(np.float32)
    n = W @ ok
    s = W @ x
    q = W @ (x * x)
    with np.errstate(all="ignore"):
        mean = s / n
        sd = np.sqrt(np.maximum((q - n * mean * mean) / (n - 1), 1e-12))
        t = mean / (sd / np.sqrt(n))
    return n, mean, t


def one_position(rows, t_fill, t_exit):
    """Keep the trades that start after the exit of the previous one."""
    order = rows[np.argsort(t_fill[rows], kind="stable")]
    keep = []
    free = -1
    for r in order:
        if t_fill[r] >= free:
            keep.append(r)
            free = t_exit[r]
    return np.array(keep, int)


def day_t(x, day):
    """mean and t-stat with errors grouped by day."""
    ok = np.isfinite(x)
    x = x[ok]
    day = day[ok]
    if len(x) < 10:
        return len(x), np.nan, np.nan
    mean = x.mean()
    _, inv = np.unique(day, return_inverse=True)
    s = np.bincount(inv, weights=x - mean)
    se = np.sqrt((s ** 2).sum()) / len(x)
    return len(x), mean, mean / se
