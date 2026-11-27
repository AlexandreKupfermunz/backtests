"""p06c (after the fact, for information only): sensitivity of the EV of the RULES (streams B and C)
to the position size. Size 1 mini (eval, phase 1) and 1 micro (phase 2) everywhere.
This is not a selection: without an edge, only the costs change the EV.
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from lib import cases
from lib import config
from lib import grid
from lib import montecarlo

N_SIMS = 20000


def main():
    selection = cases.load_selection()
    rows = []
    for account in ["NQ_US", "NQ_ASIA", "GC_US", "CL_US", "GC_ASIA"]:
        for flux in ["B", "C"]:
            case, pool = cases.build_case(account, "A", flux, selection)
            case.sizes = {"eval": 1, "phase1": 1, "phase2": 1}
            rng = np.random.default_rng(grid.RANDOM_SEED + 500)
            sampler = montecarlo.IndependentBlockSampler(len(pool), N_SIMS, 5, rng)
            s = montecarlo.summarize(montecarlo.simulate(case, sampler, N_SIMS, rng))
            s.update({"account": account, "flux": flux, "sizes": "1 mini / 1 micro"})
            rows.append(s)
            print(account, flux, "EV=%.1f ± %.1f P(eval)=%.3f P(payout)=%.3f"
                  % (s["ev_per_eval"], s["ev_se"], s["p_pass_eval"], s["p_at_least_one_payout"]), flush=True)
    pd.DataFrame(rows).to_csv(config.RESULTS_DIR / "p06c_size_sensitivity.csv", index=False)


if __name__ == "__main__":
    main()
