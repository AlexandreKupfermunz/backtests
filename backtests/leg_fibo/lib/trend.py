"""Higher time frame trend, from 24 h candles. Only closed candles are used."""
import numpy as np

MIN_NS = 60 * 1_000_000_000
NAMES = ["none", "ema10", "ema15", "str10", "str15"]


def resample(m, minutes):
    key = m["start"] // (minutes * MIN_NS)
    first = np.concatenate([[0], np.flatnonzero(np.diff(key)) + 1])
    last = np.concatenate([first[1:], [len(key)]]) - 1
    return {"end": (key[first] + 1) * minutes * MIN_NS,
            "h": np.maximum.reduceat(m["h"], first), "l": np.minimum.reduceat(m["l"], first),
            "c": m["c"][last]}


def ema(x, n):
    out = np.empty(len(x))
    a = 2.0 / (n + 1)
    out[0] = x[0]
    for i in range(1, len(x)):
        out[i] = out[i - 1] + a * (x[i] - out[i - 1])
    return out


def trend_ema(cd, n=20):
    """+1: close above a rising EMA(20). -1: close below a falling EMA(20). 0: no trend."""
    e = ema(cd["c"].astype(float), n)
    slope = np.concatenate([[0.0], np.diff(e)])
    out = np.zeros(len(e), np.int8)
    out[(cd["c"] > e) & (slope > 0)] = 1
    out[(cd["c"] < e) & (slope < 0)] = -1
    return out


def trend_structure(cd, w=4):
    """+1: last 4 candles make a higher high AND a higher low than the 4 candles before. -1: the opposite."""
    n = len(cd["c"])
    out = np.zeros(n, np.int8)
    for i in range(2 * w - 1, n):
        h1 = cd["h"][i - w + 1:i + 1].max()
        h0 = cd["h"][i - 2 * w + 1:i - w + 1].max()
        l1 = cd["l"][i - w + 1:i + 1].min()
        l0 = cd["l"][i - 2 * w + 1:i - w + 1].min()
        if h1 > h0 and l1 > l0:
            out[i] = 1
        elif h1 < h0 and l1 < l0:
            out[i] = -1
    return out


class Trend:
    def __init__(self, minutes_file):
        z = np.load(minutes_file)
        m = {"start": z["start"], "h": z["h"], "l": z["l"], "c": z["c"]}
        self.series = {}
        for tf in [10, 15]:
            cd = resample(m, tf)
            self.series["ema%d" % tf] = (cd["end"], trend_ema(cd))
            self.series["str%d" % tf] = (cd["end"], trend_structure(cd))

    def at(self, name, when):
        """Trend of the last candle closed at or before `when` (array of ns)."""
        end, val = self.series[name]
        i = np.searchsorted(end, when, side="right") - 1
        return np.where(i >= 0, val[np.maximum(i, 0)], 0).astype(np.int8)
