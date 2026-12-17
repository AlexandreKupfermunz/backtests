"""Absorption zones (family 3), detected live on the 1T footprint.
Support (aggressive sellers absorbed at the bottom of the 5 min window): kinds 30/31/32 depending on the threshold.
Resistance (aggressive buyers absorbed at the top): kinds 40/41/42.
Threshold: volume at this price over 5 min / mean volume per minute (median of the 20 previous sessions).
Zone active from the next minute until 15:30. Placebos: +-17, +-41 points (kind + 100)."""
import sys
import os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import *
from make_levels_static import LEVEL_DT

THR = [0.03, 0.05, 0.08]
X = pd.read_parquet(os.path.join(DATA, "absorption_cells.parquet"))
X = X.sort_values(["day", "minute"])
out = []
nid = 1000000
for (day, side), g in X.groupby(["day", "side"]):
    for ti, thr in enumerate(THR):
        zones = []
        for r in g[g.ratio >= thr].itertuples():
            near = False
            for zp in zones:
                if abs(zp - r.price) <= 8:
                    near = True
            if near:
                continue
            zones.append(r.price)
            kind = 30 + ti
            sd = 1
            if side == -1:
                kind = 40 + ti
                sd = -1
            t0 = int(r.minute + 1) * 60
            t1 = int(day) * 86400 + 15 * 3600 + 1800
            out.append((day, r.price, t0, t1, 3, kind, sd, nid)); nid += 1
            for off in (-41, -17, 17, 41):
                out.append((day, r.price + off * 4, t0, t1, 3, kind + 100, sd, nid)); nid += 1
arr = np.array(out, dtype=LEVEL_DT)
arr.tofile(os.path.join(DATA, "levels_abs.bin"))
print(len(arr), pd.Series(arr["kind"]).value_counts().sort_index().to_dict())
