"""
Statistics of the multi-market grid: sums per config, null test (random direction), smoothing, PBO input.

Arrays: r (n_tf, n_exits, n_days) float32 R per day (NaN = no trade), direction (n_tf, n_days).
A cell keeps one side: side = +1 (longs) or -1 (shorts).
"""
import numpy as np
from numba import njit

from pre_open.multi import design


@njit(cache=True)
def cell_sums(r, r_mirror, direction, side, day_mask, flip):
    """count, sum, sum of squares per (tf, exit). If flip[d] is True the day uses the mirror trade."""
    n_tf, n_ex, n_d = r.shape
    cnt = np.zeros((n_tf, n_ex))
    s = np.zeros((n_tf, n_ex))
    q = np.zeros((n_tf, n_ex))
    for i in range(n_tf):
        for d in range(n_d):
            if not day_mask[d]:
                continue
            dirn = direction[i, d]
            if flip[d]:
                dirn = -dirn
            if dirn != side:
                continue
            for e in range(n_ex):
                if flip[d]:
                    x = r_mirror[i, e, d]
                else:
                    x = r[i, e, d]
                if x == x:
                    cnt[i, e] += 1.0
                    s[i, e] += x
                    q[i, e] += x * x
    return cnt, s, q


def t_from_sums(cnt, s, q):
    with np.errstate(divide="ignore", invalid="ignore"):
        mean = s / cnt
        var = (q - cnt * mean * mean) / (cnt - 1)
        t = mean / np.sqrt(np.maximum(var, 1e-12)) * np.sqrt(cnt)
    t = np.where(cnt >= 2, t, np.nan)
    mean = np.where(cnt >= 1, mean, np.nan)
    return mean, t


def side_sign(side):
    if side == "long":
        return 1
    return -1


def grid_stats(r, r_mirror, direction, side, day_mask, flip=None):
    if flip is None:
        flip = np.zeros(direction.shape[1], dtype=np.bool_)
    cnt, s, q = cell_sums(r, r_mirror, direction, side_sign(side), day_mask, flip)
    mean, t = t_from_sums(cnt, s, q)
    return cnt, mean, t


def summary_numbers(cnt, mean, t):
    ok = cnt >= design.MIN_TRADES_CONFIG
    n_ok = int(ok.sum())
    out = {"evaluable configs": n_ok}
    if n_ok == 0:
        out.update({"share > 0": np.nan, "best t": np.nan, "configs t > 2": 0})
        return out
    out["share > 0"] = float(np.mean(mean[ok] > 0))
    out["best t"] = float(np.nanmax(np.where(ok, t, np.nan)))
    out["configs t > 2"] = int(np.sum(ok & (t > 2)))
    return out


def null_test(r, r_mirror, direction, day_mask, n_runs, seed):
    """Same coin per day for both sides and every config. Returns dict side -> (best t array, count t>2 array)."""
    rng = np.random.default_rng(seed)
    n_d = direction.shape[1]
    out = {"long": ([], []), "short": ([], [])}
    for _ in range(n_runs):
        flip = rng.random(n_d) < 0.5
        for side in ["long", "short"]:
            cnt, mean, t = grid_stats(r, r_mirror, direction, side, day_mask, flip)
            num = summary_numbers(cnt, mean, t)
            out[side][0].append(num["best t"])
            out[side][1].append(num["configs t > 2"])
    return {k: (np.array(v[0]), np.array(v[1])) for k, v in out.items()}


def smooth(mat):
    """Mean of the 3x3 neighbourhood (NaN ignored). mat: (tf, targets)."""
    n_a, n_b = mat.shape
    out = np.full(mat.shape, np.nan)
    for a in range(n_a):
        for b in range(n_b):
            block = mat[max(a - 1, 0):a + 2, max(b - 1, 0):b + 2]
            if np.isfinite(mat[a, b]) and np.isfinite(block).any():
                out[a, b] = np.nanmean(block)
    return out


def exit_slice(stop_i, flat_i):
    n_t = len(design.TARGETS) + 1
    e0 = (stop_i * len(design.FLATS) + flat_i) * n_t
    return e0, e0 + n_t


def best_smoothed(t, cnt, stop_i):
    """Best point of the smoothed t map (tf x target) for one stop, over both flats."""
    best = (-np.inf, None)
    maps = {}
    for fi in range(len(design.FLATS)):
        e0, e1 = exit_slice(stop_i, fi)
        mat = np.where(cnt[:, e0:e1] >= design.MIN_TRADES_CONFIG, t[:, e0:e1], np.nan)
        sm = smooth(mat)
        maps[design.FLATS[fi]] = (mat, sm)
        if np.isfinite(sm).any():
            a, b = np.unravel_index(np.nanargmax(sm), sm.shape)
            if sm[a, b] > best[0]:
                best = (float(sm[a, b]), (int(a), int(fi), int(b)))
    return best, maps


def bh_adjust(pvalues, family_size):
    """Benjamini-Hochberg adjusted p-values; untested members of the family count as p = 1."""
    p = np.asarray(pvalues, dtype=np.float64)
    m = family_size
    full = np.concatenate([p, np.ones(max(m - len(p), 0))])
    order = np.argsort(full)
    ranked = full[order] * m / (np.arange(m) + 1)
    adj = np.minimum.accumulate(ranked[::-1])[::-1]
    adj = np.minimum(adj, 1.0)
    out = np.empty(m)
    out[order] = adj
    return out[:len(p)]
