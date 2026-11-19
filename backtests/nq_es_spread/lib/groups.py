"""
Loading the inputs of the simulation for one (horizon, version, W) group, and running it.
Used by s04 (grid on discovery days), s06 (validation) and s07 (robustness).
"""
import numpy as np

import _paths
import signals as sgn
import sim


class SecondData:
    """Second grid of both markets (s02) and the min / max of each minute (for the dollar stop)."""

    def __init__(self):
        z = np.load(_paths.SECONDS_FILE["NQ"])
        self.sl_nq = z["last"]
        self.sn_nq = z["next"]
        z = np.load(_paths.SECONDS_FILE["ES"])
        self.sl_es = z["last"]
        self.sn_es = z["next"]
        self.lo_nq, self.hi_nq = sim.minute_extremes(self.sl_nq)
        self.lo_es, self.hi_es = sim.minute_extremes(self.sl_es)


def group_arrays(mn, horizon, version, w, betas30, cache):
    sg = sgn.build_signal(mn, horizon, version, w, betas30, cache)
    arrays = {
        "z": np.ascontiguousarray(sg["z"]),
        "beta": np.ascontiguousarray(sg["beta"]),
        "sigma": np.ascontiguousarray(sg["sigma"]),
        "a_nq": np.ascontiguousarray(sg["a_nq"]),
        "a_es": np.ascontiguousarray(sg["a_es"]),
        "t_nq": np.ascontiguousarray(sg["t_nq"]),
        "t_es": np.ascontiguousarray(sg["t_es"]),
        "b": np.ascontiguousarray(sg["b"]),
        "pnq": np.ascontiguousarray(sg["pnq"]),
        "leader": np.ascontiguousarray(sg["leader_nq"]),
    }
    return arrays, sg


def day_rows(mn, start, end):
    mask = (mn.days >= start) & (mn.days <= end)
    return np.flatnonzero(np.asarray(mask)).astype(np.int64)


def run(mn, sec, arrays, day_list, delay=1, slip=1.0):
    n_use = len(day_list)
    out = np.zeros((sim.N_CFG, n_use, 6), dtype=np.float64)
    extra2 = np.zeros((sim.N_CFG, n_use), dtype=np.float64)
    nq_w = np.ascontiguousarray(mn.window("nq"))
    es_w = np.ascontiguousarray(mn.window("es"))
    sim.run_group(arrays["z"], arrays["beta"], arrays["sigma"], arrays["a_nq"], arrays["a_es"],
                  arrays["t_nq"], arrays["t_es"], arrays["b"], arrays["pnq"], arrays["leader"],
                  nq_w, es_w, sec.sl_nq, sec.sn_nq, sec.sl_es, sec.sn_es, sec.lo_nq, sec.hi_nq, sec.lo_es,
                  sec.hi_es, mn.flat_j, mn.last_entry_j, day_list, int(delay), float(slip), out, extra2)
    return out, extra2


def trades(mn, sec, arrays, day_list, ki, si, w, tg, st, hi, typ, mode=0, delay_nq=1, delay_es=1, slip=1.0,
           pts=False):
    nq_w = np.ascontiguousarray(mn.window("nq"))
    es_w = np.ascontiguousarray(mn.window("es"))
    res = sim.trades_one_config(arrays["z"], arrays["beta"], arrays["sigma"], arrays["a_nq"], arrays["a_es"],
                                arrays["t_nq"], arrays["t_es"], arrays["b"], arrays["pnq"], arrays["leader"],
                                nq_w, es_w, sec.sl_nq, sec.sn_nq, sec.sl_es, sec.sn_es, sec.lo_nq, sec.hi_nq,
                                sec.lo_es, sec.hi_es, mn.flat_j, mn.last_entry_j, day_list,
                                int(ki), int(si), int(w), int(tg), int(st), int(hi), int(typ), int(mode),
                                int(delay_nq), int(delay_es), float(slip), bool(pts))
    import pandas as pd
    cols = ["d", "j0", "entry_nq", "entry_es", "decision_sec", "exit_min", "pnl", "extra_cost_2ticks", "b",
            "leader_nq", "z", "exit_nq", "exit_es"]
    return pd.DataFrame(res, columns=cols)
