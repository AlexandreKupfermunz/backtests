"""Levels known in advance: round numbers (family 1) and previous day / overnight levels (family 2).
Each level has shifted placebos (kind + 100)."""
import sys
import os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import *

LEVEL_DT = np.dtype([("day", "<i4"), ("price", "<i4"), ("t_from", "<i4"), ("t_to", "<i4"),
                     ("family", "<i4"), ("kind", "<i4"), ("side", "<i4"), ("id", "<i4")])
S = pd.read_csv(os.path.join(DATA, "sessions.csv"), index_col=0)
out = []
nid = 0


def add(day, price_tick, kind, family):
    global nid
    t0 = day * 86400 + 9 * 3600 + 1800
    t1 = day * 86400 + 15 * 3600 + 1800
    out.append((day, price_tick, t0, t1, family, kind, 0, nid))
    nid += 1


ok = S[S.ok]
for day, r in ok.iterrows():
    lo = int((r.rth_low / 4 - 20) // 1)
    hi = int((r.rth_high / 4 + 20) // 1)
    for p in range(lo, hi + 1):
        m = p % 100
        kind = 0
        if p % 500 == 0:
            kind = 1
        elif m == 0:
            kind = 2
        elif m == 50:
            kind = 3
        elif m == 25 or m == 75:
            kind = 4
        elif m in (13, 37, 63, 87):
            kind = 109
        if kind > 0:
            add(day, p * 4, kind, 1)

prev = None
days = list(ok.index)
for i, day in enumerate(days):
    r = ok.loc[day]
    if i == 0:
        continue
    p = ok.loc[days[i - 1]]
    if p.contract != r.contract or day - days[i - 1] > 5:
        continue
    lv = {10: p.rth_high, 11: p.rth_low, 12: p.rth_close, 13: p.poc, 14: p.vah, 15: p.val,
          16: r.on_high, 17: r.on_low}
    # naked POCs of sessions -2 to -5 (same contract, never crossed again since)
    for back in range(2, 6):
        if i - back < 0:
            break
        q = ok.loc[days[i - back]]
        if q.contract != r.contract:
            break
        touched = False
        for j in range(i - back + 1, i):
            z = ok.loc[days[j]]
            if z.sess_low <= q.poc <= z.sess_high:
                touched = True
        if not touched:
            lv[20 + back] = q.poc
    for kind, px in lv.items():
        if pd.isna(px):
            continue
        add(day, int(px), kind, 2)
        for off in (-41, -17, 17, 41):
            add(day, int(px) + off * 4, kind + 100, 2)

arr = np.array(out, dtype=LEVEL_DT)
arr.tofile(os.path.join(DATA, "levels_static.bin"))
print(len(arr), pd.Series(arr["kind"]).value_counts().sort_index().to_dict())
