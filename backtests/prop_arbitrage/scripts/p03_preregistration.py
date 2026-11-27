"""p03: pre-registration, written BEFORE any P&L result on the real data."""
import datetime as dt
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from lib import accounts
from lib import config
from lib import grid
from lib import lucid_rules

OUT = config.RESULTS_DIR / "preregistration.json"


def main():
    if OUT.exists():
        print("preregistration.json already exists: it is not written again.")
        return
    with open(config.RESULTS_DIR / "split.json") as handle:
        split = json.load(handle)
    prereg = {
        "written_at": dt.datetime.now().isoformat(timespec="seconds"),
        "written_before": "p04 (no P&L computed on the real data at that time)",
        "hypotheses": {
            "H0_strategy": "For each account, strategy and bracket, the mean P&L per trade "
                           "is not better than the one of the same trade with a random direction.",
            "H1_strategy": "The mean P&L per trade is better than chance (one-sided test).",
            "expectation": "Edge close to zero (REPORT_BOX_US_OPEN: no edge on the 09:00-09:30 box).",
            "rules": "A possible positive EV comes from the Lucid rules (streams B and C), not from the strategy.",
        },
        "accounts": accounts.ACCOUNTS,
        "strategies": accounts.STRATEGIES,
        "candle_minutes": accounts.CANDLE_MINUTES,
        "entry_limit_minutes": accounts.ENTRY_LIMIT_MINUTES,
        "execution": "entry at the open of the next candle +1 tick; stop/target in the same 1 s bar = stop; "
                     "stop possible in the entry bar, target only from the next bar; "
                     "stop filled at the worse of the stop and the open (gap) +1 tick; limit target without slippage; "
                     "cut at the close +1 tick; half sessions cut 5 min before the end; US holidays excluded.",
        "grid": {
            "brackets": grid.BRACKETS,
            "strategies": grid.STRATEGY_NAMES,
            "edge_accounts": grid.EDGE_ACCOUNTS,
            "control_accounts": grid.CONTROL_ACCOUNTS,
            "n_tests_main_family": len(grid.EDGE_ACCOUNTS) * 2 * 3 * 3,
            "CL": "no edge test (about 114 sessions): volatility, unresolved trades, Monte Carlo only",
        },
        "size_selection_rule": "For each account and bracket: the size whose stop distance in points "
                               "is the closest to %.2f x the median range of the window in discovery. "
                               "Rule without P&L. Same size for A and B. Written in selection.json."
                               % grid.NOISE_FRACTION,
        "split": {k: v for k, v in split.items() if not isinstance(v, list)},
        "split_rule": "NQ, ES, GC (US and Asia): 50 % discovery, 30 % validation, 20 % hold-out "
                      "(most recent dates, NY trading days). Asia accounts: same dates (Shanghai date). "
                      "Hold-out never computed in this mission. CL: all its dates, no split.",
        "tests": {
            "fair_win_rate": "(stop + costs) / (stop + target), on the resolved trades",
            "pnl_per_trade": "mean in $ with t-stat (unresolved included, cut at the close)",
            "mirror": "same trade, opposite direction",
            "random": "%d draws, same entry time, random direction (seed %d); "
                      "one-sided p = share of draws >= real mean"
                      % (grid.RANDOM_DRAWS, grid.RANDOM_SEED),
            "multiple_testing": "Benjamini-Hochberg on the p of the random test, alpha = %.2f, "
                                "family = 72 tests (4 accounts x 2 strategies x 3 brackets x 3 sizes)"
                                % grid.BH_ALPHA,
        },
        "success_criteria": {
            "edge_discovery": "q_BH < 0.10 AND mean > 0 AND mirror < 0",
            "edge_confirmed": "edge in discovery AND, in validation with the frozen size: "
                              "mean > 0 and p of the random test < 0.05",
            "strategy_useful_for_lucid": "EV per eval of stream A > EV of stream B by more than 2 Monte Carlo "
                                         "standard errors, AND edge confirmed",
            "best_strategy": "the one with the most 'edge confirmed' cells; if none: 'none'",
        },
        "monte_carlo": {
            "accounts_per_case": 20000, "block_days": 5, "seed": grid.RANDOM_SEED,
            "flux_A": "real signal, validation days (CL: all its days)",
            "flux_B": "same entry time, random direction, costs kept, discovery + validation days",
            "flux_C": "like B but without commission or slippage",
            "policy": "section 7 of the plan; the $ stop = risk budget - stop slippage - commissions",
            "lucid_constants": {k: getattr(lucid_rules, k) for k in dir(lucid_rules) if k.isupper()},
        },
    }
    with open(OUT, "w") as handle:
        json.dump(prereg, handle, indent=1, ensure_ascii=False)
    print("written:", OUT)


if __name__ == "__main__":
    main()
