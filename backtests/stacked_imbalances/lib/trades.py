"""Trade list of one setting (one position at a time) and its summary."""
import numpy as np
import pandas as pd

import config
from lib import engine as E
from lib import grid as G

MIN_NS = 60 * 1_000_000_000


def trade_list(z, setting, thr, period):
    """DataFrame of the trades of one setting in one period (0 discovery, 1 validation), one position at a time."""
    lv = E.LEVELS.index(setting["level"])
    m = E.MODES.index(setting["mode"])
    e = [x[0] for x in E.EXITS].index(setting["exit"])
    per = G.period_of_days(z["day"])
    fill = z["fill_ts"][:, lv]
    ok = (per == period) & (z["length"] >= setting["k"]) & (fill > 0) & z["valid"][:, lv, m]
    ok &= fill - z["form_ts"] <= int(setting["expiry"]) * MIN_NS
    vol = setting["vol"]
    if vol.startswith("appr"):
        ok &= z["approach"][:, lv] <= thr[vol]
    elif vol.startswith("atr"):
        with np.errstate(invalid="ignore"):
            ok &= z["atr_ratio"][:, lv] <= thr[vol]
    idx = np.flatnonzero(ok)
    idx = idx[np.argsort(fill[idx], kind="stable")]
    keep = []
    last_exit = -1
    for i in idx:
        if fill[i] > last_exit:
            keep.append(i)
            last_exit = z["exit_ts"][i, lv, e]
    keep = np.array(keep, dtype=np.int64)
    return pd.DataFrame({
        "stack_candle": pd.to_datetime(z["cand_start"][keep]), "side": z["side"][keep], "stack_len": z["length"][keep],
        "fill": pd.to_datetime(fill[keep]), "exit_time": pd.to_datetime(z["exit_ts"][keep, lv, e]),
        "entry_price": z["prices"][keep, lv] * 0.25, "pnl_pts": z["pnl"][keep, lv, e],
        "mirror_pts": z["mir"][keep, lv, e]})


def summary(tr, n_days, pv):
    p = tr["pnl_pts"].values.astype(float)
    out = {"trades": len(p)}
    if len(p) < 2:
        return out
    out["mean_pts"] = p.mean()
    out["tstat"] = p.mean() / (p.std(ddof=1) / np.sqrt(len(p)))
    out["win_rate"] = (p > 0).mean()
    eq = np.cumsum(p)
    out["max_dd_pts"] = float((eq - np.maximum.accumulate(np.concatenate([[0], eq]))[1:]).min())
    out["total_usd_1_micro"] = p.sum() * pv
    out["trades_per_day"] = len(p) / n_days
    out["mirror_mean_pts"] = float(tr["mirror_pts"].mean())
    return out
