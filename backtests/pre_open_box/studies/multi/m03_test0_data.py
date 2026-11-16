"""
Test 0: data checks (no strategy result).

For every market and every session of table 4.5:
- days kept / dropped (and why), box start in New York time (daylight saving check),
- median box in ticks and the range-bar rule (range bar <= 1/25 of the median box of the calmest open),
- biggest bar-to-bar jumps inside the session windows (rolls / bad prints),
- volume jump at the open (5 min after / 5 min before),
- weekend bars, NYSE holidays, early closes,
- ES 1-tick file vs ES 4-tick file (same prices? same signals on discovery + validation days?),
- NQ: new chain vs the signals of the old Python study (sierra_bot/tests/results/compare_*.csv).

Outputs: results/multi/test0_*.csv and results/multi/test0_summary.json
"""
import json
import os

import numpy as np
import pandas as pd

import _paths  # noqa: F401
import config
from pre_open.multi import design
from pre_open.multi.data import MarketArrays, BAD_INTERVALS, FILE_TIMEZONE, file_clock_to_ny
from pre_open.multi.raw_files import load_raw
from pre_open.multi.markets import MARKETS, MARKET_ORDER
from pre_open.multi.sessions import SESSIONS
from pre_open.multi.study import SessionDays

OUT = os.path.join(_paths.PROJECT_DIR, "results", "multi")
MIN = 60 * 1_000_000_000


class RawArrays:
    pass


def arrays_from_raw(name, key):
    """One file alone, in New York time (to compare two files of the same market)."""
    raw = load_raw(name)
    a = RawArrays()
    a.key = key
    a.ts = file_clock_to_ny(raw["ts"].values.astype(np.int64), FILE_TIMEZONE[name])
    keep = a.ts >= 0
    a.ts = a.ts[keep]
    for col in ["o", "h", "l", "c"]:
        setattr(a, col, raw[col].values[keep].astype(np.float32))
    a.v = raw["v"].values[keep]
    return a


def open_volume_ratio(arr, sd):
    cum = np.concatenate([[0.0], np.cumsum(arr.v.astype(np.float64))])
    t = sd.open_ns
    i0 = np.searchsorted(arr.ts, t - 5 * MIN)
    i1 = np.searchsorted(arr.ts, t)
    i2 = np.searchsorted(arr.ts, t + 5 * MIN)
    before = cum[i1] - cum[i0]
    after = cum[i2] - cum[i1]
    return np.median(after / np.maximum(before, 1.0))


def window_jumps(arr, sd):
    """Biggest |open - previous close| (ticks) between the box start and the flat time, per day."""
    out = np.zeros(len(sd))
    for j in range(len(sd)):
        a = sd.i_box[j] + 1
        b = sd.flat_bar["session"][j]
        if b > a:
            out[j] = np.max(np.abs(arr.o[a:b].astype(np.float64) - arr.c[a - 1:b - 1].astype(np.float64)))
    return out


def main():
    os.makedirs(OUT, exist_ok=True)
    session_rows = []
    jump_rows = []
    market_rows = []
    summary = {}
    last_day = design.HOLDOUT[1]
    for key in MARKET_ORDER:
        m = MARKETS[key]
        arr = MarketArrays(key)
        ny = pd.DatetimeIndex(arr.ts.astype("datetime64[ns]"))
        dow = ny.dayofweek
        weekend = (dow == 5) | ((dow == 6) & (ny.hour < 18)) | ((dow == 4) & (ny.hour >= 17))
        hol_rows = []
        for hday in config.NYSE_HOLIDAYS:
            h0 = pd.Timestamp(hday) + pd.Timedelta(hours=9, minutes=30)
            n = int(np.sum((arr.ts >= h0.value) & (arr.ts < (h0 + pd.Timedelta(minutes=30)).value)))
            if arr.ts[0] <= h0.value <= arr.ts[-1]:
                hol_rows.append(n)
        market_rows.append({
            "market": key, "bars": len(arr.ts), "first NY": str(ny[0]), "last NY": str(ny[-1]),
            "weekend bars": int(weekend.sum()),
            "first weekend bar": str(ny[weekend][0]) if weekend.any() else "",
            "NYSE holidays in data": len(hol_rows),
            "holidays with bars 09:30-10:00": int(np.sum(np.array(hol_rows) > 0)) if hol_rows else 0,
        })
        boxes = {}
        for skey in m.sessions:
            sess = SESSIONS[skey]
            sd = SessionDays(arr, sess, design.FIRST_DAY, last_day)
            alld = sd.all_days
            reasons = alld["status"].value_counts().to_dict()
            box_t = pd.DatetimeIndex(sd.days["box_start_ns"].values.astype("datetime64[ns]"))
            box_clock = pd.Series(box_t.strftime("%H:%M")).value_counts().to_dict()
            br = sd.breakouts(5, m.slip_ticks)
            box = br["box_high"] - br["box_low"]
            boxes[skey] = float(np.nanmedian(box))
            jumps = window_jumps(arr, sd)
            row = {"market": key, "session": skey, "local days": len(alld), "days kept": len(sd),
                   "first kept": str(sd.local[0].date()) if len(sd) else "",
                   "last kept": str(sd.local[-1].date()) if len(sd) else "",
                   "dropped": json.dumps({k: v for k, v in reasons.items() if k != "ok"}),
                   "box start NY": json.dumps(box_clock),
                   "median box ticks": float(np.nanmedian(box)), "p10 box ticks": float(np.nanpercentile(box, 10)),
                   "median bars in box": float(np.median(sd.days["box_bars"])),
                   "median max gap min": float(np.median(sd.days["max_gap_min"])),
                   "open volume jump (median after/before)": float(open_volume_ratio(arr, sd)),
                   "max jump ticks": float(np.max(jumps)) if len(jumps) else np.nan,
                   "days jump > box/2": int(np.sum(jumps > np.nanmedian(box) / 2)),
                   "early-close days kept": int(sd.days["early_close"].sum())}
            session_rows.append(row)
            order = np.argsort(jumps)[::-1][:3]
            for j in order:
                jump_rows.append({"market": key, "session": skey, "local date": str(sd.local[j].date()),
                                  "jump ticks": float(jumps[j]), "median box ticks": float(np.nanmedian(box))})
        calm = min(boxes, key=boxes.get)
        summary[key] = {"calmest open": calm, "its median box (ticks)": boxes[calm],
                        "range bar (ticks)": m.range_ticks,
                        "box / range bar": boxes[calm] / m.range_ticks,
                        "rule 1/25 ok": bool(boxes[calm] / m.range_ticks >= 25)}
        print(key, summary[key], flush=True)
        del arr

    # ---------------- ES 1 tick vs ES 4 ticks (same continuous series? same signals?)
    a1 = arrays_from_raw("ES_1R", "ES")
    a4 = arrays_from_raw("ES_4R", "ES")
    pos = np.minimum(np.searchsorted(a1.ts, a4.ts), len(a1.ts) - 1)
    same_time = a1.ts[pos] == a4.ts
    price_diff = a1.o[pos[same_time]].astype(np.int64) - a4.o[same_time].astype(np.int64)
    summary["ES 1R vs 4R"] = {"4R bars with the same timestamp in 1R": float(np.mean(same_time)),
                              "median price difference (ticks) at the same timestamp": float(np.median(price_diff)),
                              "share |difference| <= 4 ticks": float(np.mean(np.abs(price_diff) <= 4))}
    agree_rows = []
    for skey, tf in [("newyork", 5), ("china", 2)]:
        s1 = SessionDays(a1, SESSIONS[skey], design.FIRST_DAY, design.VALIDATION[1])
        s4 = SessionDays(a4, SESSIONS[skey], design.FIRST_DAY, design.VALIDATION[1])
        b1 = s1.breakouts(tf, 1)
        b4 = s4.breakouts(tf, 1)
        d1 = pd.Series(b1["direction"], index=s1.local)
        d4 = pd.Series(b4["direction"], index=s4.local)
        common = d1.index.intersection(d4.index)
        agree_rows.append({"session": skey, "candle": tf, "common days": len(common),
                           "same direction": float(np.mean(d1[common].values == d4[common].values))})
    summary["ES 1R vs 4R signals (discovery + validation)"] = agree_rows
    es = MarketArrays("ES")
    src_rows = {}
    for skey in MARKETS["ES"].sessions:
        sd = SessionDays(es, SESSIONS[skey], design.FIRST_DAY, design.HOLDOUT[1])
        src = es.src[sd.i_open]
        src_rows[skey] = {"days from ES_1R": int(np.sum(src == 0)), "days from ES_4R": int(np.sum(src == 1))}
    summary["ES days by file"] = src_rows
    del a1, a4, es

    # ---------------- NQ: new chain vs the old Python signals
    nq = MarketArrays("NQ")
    nq_rows = []
    for skey, tf, fname in [("newyork", 5, "compare_newyork.csv"), ("china", 2, "compare_china.csv")]:
        ref = pd.read_csv(os.path.join(_paths.PROJECT_DIR, "sierra_bot", "tests", "results", fname))
        ref = ref.dropna(subset=["direction_py"])
        ref["date"] = pd.to_datetime(ref["date"])
        sd = SessionDays(nq, SESSIONS[skey], "2024-01-01", design.HOLDOUT[1])
        br = sd.breakouts(tf, 1)
        new = pd.DataFrame({"direction": br["direction"], "box_high": br["box_high"] * 0.25,
                            "box_low": br["box_low"] * 0.25}, index=sd.local)
        new["src"] = nq.src[sd.i_open]
        common = new.index.intersection(pd.DatetimeIndex(ref["date"]))
        r = ref.set_index("date").loc[common]
        n = new.loc[common]
        one = (n["src"] == 2).values
        nq_rows.append({"session": skey, "candle": tf, "old days": len(ref), "new days": len(new),
                        "common days": len(common),
                        "same direction": float(np.mean(n["direction"].values == r["direction_py"].values)),
                        "1 min days (same file as the old check)": int(one.sum()),
                        "same box on 1 min days": float(np.mean(((np.abs(n["box_high"].values - r["box_high_py"].values) < 1e-6)
                                                  & (np.abs(n["box_low"].values - r["box_low_py"].values) < 1e-6))[one])),
                        "same direction on 1 min days": float(np.mean((n["direction"].values == r["direction_py"].values)[one]))})
    summary["NQ new vs old signals"] = nq_rows

    pd.DataFrame(session_rows).to_csv(os.path.join(OUT, "test0_sessions.csv"), index=False, float_format="%.3f")
    pd.DataFrame(jump_rows).to_csv(os.path.join(OUT, "test0_jumps.csv"), index=False, float_format="%.1f")
    pd.DataFrame(market_rows).to_csv(os.path.join(OUT, "test0_markets.csv"), index=False)
    summary["bad intervals (dropped)"] = BAD_INTERVALS
    with open(os.path.join(OUT, "test0_summary.json"), "w") as fh:
        json.dump(summary, fh, indent=1)
    pd.set_option("display.width", 250)
    pd.set_option("display.max_colwidth", 80)
    print(pd.DataFrame(market_rows).to_string(index=False))
    print(pd.DataFrame(session_rows).drop(columns=["dropped", "box start NY"]).round(2).to_string(index=False))
    print(pd.DataFrame(session_rows)[["market", "session", "dropped", "box start NY"]].to_string(index=False))
    print(pd.DataFrame(jump_rows).to_string(index=False))
    print(json.dumps({k: v for k, v in summary.items() if k.startswith("ES") or k.startswith("NQ ")}, indent=1))


if __name__ == "__main__":
    main()
