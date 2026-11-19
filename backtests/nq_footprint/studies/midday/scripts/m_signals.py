"""
Signals of the midday study (preregistration_midday.json, 'signals').

A signal = event (up / down) x logic (continuation / reversal) x imbalance condition x speed condition.
    trade side: continuation -> side of the event ; reversal -> opposite side
    imbalance condition: footprint measure (imb1_3, imb1_4, imb4_3, net1_3) or exact (dpct) >= threshold, or none
    speed condition: body, move3, act >= threshold, or none
    "none / none" is left out: it is every candle, i.e. the reference.
"""
import json
import os

import numpy as np
import pandas as pd

import _mpaths

FOOTPRINT_MEASURES = ["imb1_3", "imb1_4", "imb4_3", "net1_3"]
EXACT_MEASURES = ["dpct"]
SPEEDS = ["body", "move3", "act"]


def load_thresholds():
    return json.load(open(os.path.join(_mpaths.M_OUT, "thresholds.json")))


def signal_table():
    thr = load_thresholds()
    rows = []
    for event in ["up", "down"]:
        for logic in ["continuation", "reversal"]:
            side = 1
            if event == "down":
                side = -1
            if logic == "reversal":
                side = -side
            imb_opts = []
            for m in FOOTPRINT_MEASURES:
                for i, v in enumerate(thr[m]):
                    imb_opts.append(("footprint", m, i, float(v)))
            for m in EXACT_MEASURES:
                for i, v in enumerate(thr[m]):
                    imb_opts.append(("exact", m, i, float(v)))
            imb_opts.append(("exact", "none", -1, np.nan))
            spd_opts = [("none", -1, np.nan)]
            for sp in SPEEDS:
                for i, v in enumerate(thr[sp]):
                    spd_opts.append((sp, i, float(v)))
            for group, m, mi, mv in imb_opts:
                for sp, si, sv in spd_opts:
                    if m == "none" and sp == "none":
                        continue
                    ri = 0
                    if m == "imb4_3":
                        ri = 1
                    rows.append({"event": event, "logic": logic, "side": side, "group": group, "measure": m,
                                 "measure_level": mi, "measure_thr": mv, "speed": sp, "speed_level": si,
                                 "speed_thr": sv, "ri": ri, "cell": "%s|%s|%s" % (event, logic, group)})
    t = pd.DataFrame(rows)
    t.index.name = "sig"
    return t


class CandMeasures:
    """Measures of the candle of each candidate (outcome line), in the direction of each event."""

    def __init__(self, cand):
        mc = np.load(os.path.join(_mpaths.M_WORK, "midday_candles.npz"))
        key = mc["d"] * 1000 + mc["k"]
        order = np.argsort(key)
        pos = np.searchsorted(key[order], cand[:, 0] * 1000 + cand[:, 1])
        idx = order[pos]
        if not np.all(key[idx] == cand[:, 0] * 1000 + cand[:, 1]):
            raise RuntimeError("candidate without measures")
        self.side = cand[:, 2]
        self.m = {}
        for name in mc.files:
            if name.endswith("_up") or name.endswith("_dn"):
                self.m[name] = mc[name][idx]

    def get(self, name, event):
        if event == "up":
            return self.m[name + "_up"]
        return self.m[name + "_dn"]


def mask(cm, row):
    ok = cm.side == int(row["side"])
    if row["measure"] != "none":
        x = cm.get(row["measure"], row["event"])
        ok = ok & (x >= row["measure_thr"] - 1e-9)
    if row["speed"] != "none":
        x = cm.get(row["speed"], row["event"])
        ok = ok & (x >= row["speed_thr"] - 1e-9)
    return ok
