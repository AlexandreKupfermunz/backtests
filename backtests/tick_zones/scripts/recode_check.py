"""Independent recode (Python, simple loop) of 300 random events: race and trades."""
import sys
import os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from analyze_events import *

s = load_sec(["t", "h", "l", "c"])
T, H, L, C = s["t"], s["h"], s["l"], s["c"]
rng = np.random.default_rng(7)
bad = 0; checked = 0
for fn in ["ev_round.bin", "ev_prior.bin", "ev_abs10.bin"]:
    E = load(fn)
    for k in rng.choice(len(E), 100, replace=False):
        e = E[k]
        i = np.searchsorted(T, e["t"])
        fade_dir = 1
        if e["from_above"] == 0:
            fade_dir = -1
        flat = (e["t"] + 6 * 3600) // 86400 * 86400 + 15 * 3600 + 55 * 60
        t_end = min(e["t"] + 3600, flat)
        # fade trade stop 8 points, target 16 points
        entry = e["price"]; stop = entry - fade_dir * 32; tgt = entry + fade_dir * 64
        j = i + 1; res = None; last = entry
        while j < len(T) and T[j] < t_end:
            if fade_dir == 1:
                if L[j] <= stop:
                    res = -33 / 4; break
                if H[j] >= tgt + 1:
                    res = 16.0; break
            else:
                if H[j] >= stop:
                    res = -33 / 4; break
                if L[j] <= tgt - 1:
                    res = 16.0; break
            last = C[j]; j += 1
        if res is None:
            res = (fade_dir * (last - entry) - 1) / 4
        checked += 1
        if abs(res - e["fade"][1 * 5 + 2]) > 1e-4:
            bad += 1
print("evenements recodes :", checked, " differences :", bad)
