"""p06b: is the EV of stream A better than the one of random strategies
on THE SAME validation days?

The Monte Carlo standard error only measures the noise of the draws, not the luck
of having had these 200 days. Here we create 200 random 'strategies': same day,
same entry time, a direction drawn once for each day, then kept.
We run the same Monte Carlo (2 000 accounts each).
p = share of random strategies whose EV >= the EV of the real strategy.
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

N_RANDOM = 200
N_SIMS = 2000


def main():
    selection = cases.load_selection()
    mc = pd.read_csv(config.RESULTS_DIR / "p06_montecarlo.csv")
    rows = []
    for account in ["NQ_US", "NQ_ASIA", "GC_US", "CL_US", "GC_ASIA"]:
        for strategy in ["A", "B"]:
            case, pool = cases.build_case(account, strategy, "A", selection)
            real_side = case.pool_side.copy()
            rng = np.random.default_rng(grid.RANDOM_SEED + 77)
            evs = []
            for k in range(N_RANDOM):
                case.pool_side = np.where(rng.random(len(real_side)) < 0.5, 1, -1)
                sampler = montecarlo.IndependentBlockSampler(len(pool), N_SIMS, 5, rng)
                res = montecarlo.simulate(case, sampler, N_SIMS, rng)
                evs.append(montecarlo.summarize(res)["ev_per_eval"])
            evs = np.array(evs)
            ev_a = float(mc[(mc.account == account) & (mc.strategy == strategy) & (mc.flux == "A")]["ev_per_eval"].iloc[0])
            p_value = (1 + (evs >= ev_a).sum()) / (1 + N_RANDOM)
            rows.append({"account": account, "strategy": strategy, "ev_flux_A": ev_a,
                         "ev_random_mean": evs.mean(), "ev_random_p05": np.percentile(evs, 5),
                         "ev_random_p95": np.percentile(evs, 95), "p_value": p_value})
            print(rows[-1], flush=True)
    pd.DataFrame(rows).to_csv(config.RESULTS_DIR / "p06b_random_strategies.csv", index=False)


if __name__ == "__main__":
    main()
