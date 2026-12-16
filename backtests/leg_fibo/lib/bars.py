"""Range bars with bid / ask volume: one day at a time (New York time, prices in ticks)."""
import os

import numpy as np
import pyarrow.parquet as pq

import config

MIN_NS = 60 * 1_000_000_000
DAY_NS = 1440 * MIN_NS
COLS = ["ts", "o", "h", "l", "c", "bv", "av"]


def day_number(text):
    return int(np.datetime64(text, "D").astype(np.int64))


LAST_DAY = day_number(config.VALIDATION[1])


def period_of(day):
    """0 = discovery, 1 = validation, -1 = outside."""
    if day_number(config.DISCOVERY[0]) <= day <= day_number(config.DISCOVERY[1]):
        return 0
    if day_number(config.VALIDATION[0]) <= day <= day_number(config.VALIDATION[1]):
        return 1
    return -1


def is_good_day(day, ts):
    """Weekday, starts before 08:05, ends after 15:50, no hole above 30 minutes (same rule as volume_gap)."""
    if (day + 3) % 7 >= 5:
        return False
    mod = (ts % DAY_NS) // MIN_NS
    inside = (mod >= 480) & (mod < config.FLAT)
    if not inside.any():
        return False
    if mod[inside][0] > 485 or mod[-1] < 950:
        return False
    if np.diff(ts[inside]).max() > 30 * MIN_NS:
        return False
    return True


def iter_row_groups(market):
    """All bars up to the end of the validation. The hold-out is dropped here."""
    path = os.path.join(config.DATA, config.MARKETS[market]["file"])
    pf = pq.ParquetFile(path)
    for g in range(pf.num_row_groups):
        table = pf.read_row_group(g, columns=COLS)
        out = {}
        for c in COLS:
            out[c] = table.column(c).to_numpy()
        keep = (out["ts"] > 0) & (out["ts"] // DAY_NS <= LAST_DAY)
        for c in COLS:
            out[c] = out[c][keep]
        if len(out["ts"]) > 0:
            yield out


def iter_days(market):
    """Yield (day, bars) for every good day, bars from 07:00 to 16:00."""
    rest = None
    for block in iter_row_groups(market):
        mod = (block["ts"] % DAY_NS) // MIN_NS
        keep = (mod >= config.SESSION_START) & (mod < config.SESSION_END)
        for c in COLS:
            block[c] = block[c][keep]
            if rest is not None:
                block[c] = np.concatenate([rest[c], block[c]])
        day = block["ts"] // DAY_NS
        if len(day) == 0:
            rest = None
            continue
        edges = np.concatenate([[0], np.flatnonzero(np.diff(day)) + 1, [len(day)]])
        for a, b in zip(edges[:-2], edges[1:-1]):
            one = _cut(block, a, b)
            if is_good_day(day[a], one["ts"]):
                yield int(day[a]), one
        rest = _cut(block, edges[-2], edges[-1])
    if rest is not None and len(rest["ts"]) > 0:
        d = int(rest["ts"][0] // DAY_NS)
        if is_good_day(d, rest["ts"]):
            yield d, rest


def _cut(block, a, b):
    out = {}
    for c in COLS:
        out[c] = block[c][a:b].copy()
    order = np.argsort(out["ts"], kind="stable")
    for c in COLS:
        if c == "ts":
            out[c] = out[c][order]
        else:
            out[c] = out[c][order].astype(np.int64)
    return out


def flip(b):
    """Mirror image of the market: a short becomes a long (prices x -1, bid and ask swapped)."""
    return {"ts": b["ts"], "o": -b["o"], "h": -b["l"], "l": -b["h"], "c": -b["c"], "bv": b["av"], "av": b["bv"]}
