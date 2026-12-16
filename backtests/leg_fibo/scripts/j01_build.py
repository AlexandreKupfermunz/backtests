"""
Step j01: legs, features and all trade outcomes, day by day -> data_cache/events_<MKT>.npz
Run:  python j01_build.py NQ ES
"""
import os
import sys
import time

import numpy as np

import _paths  # noqa: F401
import config
from lib import bars as B
from lib import engine as E
from lib import legs as G
from lib import trend as T

LEVELS = np.array([0.30, 0.382, 0.45, 0.50, 0.55, 0.62, 0.705, 0.79, 0.85, 0.90])


def one_day(day, bars, cfg, store):
    t0 = day * B.DAY_NS
    flat = t0 + config.FLAT * B.MIN_NS
    last = t0 + config.SETUP_END * B.MIN_NS
    wait = config.MAX_WAIT_MIN * B.MIN_NS
    for side in [1, -1]:
        b = bars
        if side == -1:
            b = B.flip(bars)
        x = [b[c] for c in ["ts", "o", "h", "l", "c", "bv", "av"]]
        for tf in config.TIMEFRAMES:
            cd = G.candles(*x, tf * B.MIN_NS)
            atr = G.atr_per_bar(b["ts"], cd, config.ATR_LEN)
            for k in config.K_LIST:
                legs = G.up_legs(b["h"], b["l"], atr, k)
                if len(legs) == 0:
                    continue
                ev = G.events(*x, cd, atr, legs, cfg["row"], cfg["method"], tf * B.MIN_NS, config.ZONE_LO,
                              config.ZONE_HI, config.ZONE_MID, config.INVALID, config.VA_SHARE, config.IMB_RATIO,
                              cfg["imb_min"], wait, config.REACTION_CANDLES,
                              t0 + config.SIGNAL_START * B.MIN_NS, last)
                ev = ev[~np.isnan(ev[:, 4])]
                if len(ev) == 0:
                    continue
                pnl, mir, risk, iex, ifill = E.trades(b["ts"], b["o"], b["h"], b["l"], ev, flat, wait, last,
                                                      config.ENTRY_DELAY_MS * 1_000_000, config.ZONE_LO,
                                                      config.ZONE_HI, config.ZONE_MID, config.INVALID)
                gain, won, itou = E.first_passage(b["ts"], b["o"], b["h"], b["l"], ev, flat, LEVELS)
                n = len(ev)
                meta = np.column_stack([np.full(n, day), np.full(n, side), np.full(n, tf), np.full(n, k)])
                store["meta"].append(meta)
                store["ev"].append(ev)
                store["pnl"].append(pnl.astype(np.float32))
                store["mir"].append(mir.astype(np.float32))
                store["risk"].append(risk.astype(np.float32))
                store["t_fill"].append(np.where(ifill >= 0, b["ts"][ifill], -1))
                store["t_exit"].append(np.where(iex >= 0, b["ts"][iex], -1))
                store["t_conf"].append(b["ts"][ev[:, 4].astype(int)])
                store["t_low"].append(b["ts"][ev[:, 2].astype(int)])
                store["t_high"].append(b["ts"][ev[:, 3].astype(int)])
                store["gain"].append(gain.astype(np.float32))
                store["won"].append(won.astype(np.float32))
                store["t_touch"].append(np.where(itou >= 0, b["ts"][itou], -1))


def main():
    for market in sys.argv[1:]:
        start = time.time()
        cfg = config.MARKETS[market]
        keys = ["meta", "ev", "pnl", "mir", "risk", "t_fill", "t_exit", "t_conf", "t_low", "t_high", "gain", "won",
                "t_touch"]
        store = {key: [] for key in keys}
        days = []
        for day, bars in B.iter_days(market):
            if B.period_of(day) < 0:
                continue
            days.append(day)
            one_day(day, bars, cfg, store)
        out = {}
        for key in keys:
            out[key] = np.concatenate(store[key])
        # trend of the higher time frame, in the direction of the trade, when the order is placed
        tr = T.Trend(os.path.join(config.WORK, "minutes_%s.npz" % market))
        side = out["meta"][:, 1]
        react_ts = np.where(np.isnan(out["ev"][:, 24]), 0, out["ev"][:, 24]).astype(np.int64)
        for name in T.NAMES[1:]:
            out["htf_conf_" + name] = (side * tr.at(name, out["t_conf"])).astype(np.int8)
            out["htf_react_" + name] = (side * tr.at(name, react_ts)).astype(np.int8)
        out["days"] = np.array(days)
        out["period"] = np.array([B.period_of(int(d)) for d in out["meta"][:, 0]], dtype=np.int8)
        np.savez(os.path.join(config.WORK, "events_%s.npz" % market), **out)
        per = np.array([B.period_of(d) for d in days])
        print(market, "days", (per == 0).sum(), (per == 1).sum(), "legs", len(out["meta"]), round(time.time() - start), "s")


if __name__ == "__main__":
    main()
