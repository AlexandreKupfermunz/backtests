"""
Step m02: write results/multi/preregistration.json BEFORE any strategy result.

It refuses to overwrite an existing file. To change something later, run with --amend "text":
the change is appended with its date, and the original stays readable.
"""
import json
import os
import sys
from datetime import datetime

import _paths  # noqa: F401
import config
from pre_open.multi import design
from pre_open.multi.data import FILE_TIMEZONE, MARKET_FILES
from pre_open.multi.markets import MARKETS, MARKET_ORDER
from pre_open.multi.sessions import SESSIONS, US_EARLY_CLOSES, MAX_GAP_MIN, EARLY_LAST_SIGNAL, EARLY_FLAT

OUT = os.path.join(_paths.PROJECT_DIR, "results", "multi", "preregistration.json")

STATUS = {
    "NQ": "CODE CHECK ONLY. All dates 2024-01 -> 2026-11 were already seen (steps 1-23). "
          "No new days downloaded (nothing before 2024, nothing in the gap 2026-04-10 -> 2026-08-02). "
          "Its results do not count as evidence.",
    "ES": "OK: 2024-02-21 -> 2026-11-17 (1 tick range bars).",
    "GC": "OK: 2024-02-21 -> 2026-11-17 (1 tick range bars). Data gap 2026-11-04 05:20 -> 2026-11-06 11:57 NY.",
    "BTC": "OK: 2024-02-21 -> 2026-11-17 (1 tick range bars). Trades 24/7 since 2026-05-30.",
    "CL": "WAITING FOR DATA: the file starts on 2026-06-15 (NY). Almost everything falls in the hold-out: "
          "no strategy result is computed before we have data since 2024.",
    "6E": "WAITING FOR DATA: the file starts on 2026-06-11 (NY). Same as CL.",
    "RTY": "WAITING FOR DATA: the file starts on 2026-09-13 (NY), fully inside the hold-out. Same as CL.",
}


def build():
    markets = {}
    for key in MARKET_ORDER:
        m = MARKETS[key]
        markets[key] = {
            "files": {f: FILE_TIMEZONE[f] for f in MARKET_FILES[key]},
            "tick": m.tick, "point_value": m.point_value, "micro": m.micro,
            "micro_point_value": m.micro_point_value, "micro_tick": m.micro_tick,
            "commission_micro_round_turn_usd": m.commission_micro_rt,
            "slippage_ticks_of_data": m.slip_ticks,
            "commission_in_data_ticks": round(m.commission_ticks(), 4),
            "min_risk_ticks_grid": round(design.min_risk_ticks(m), 2),
            "range_bar_ticks": m.range_ticks,
            "sessions": list(m.sessions), "status": STATUS[key],
            "independent_of_us_indices": m.independent,
        }
    sessions = {}
    for k, s in SESSIONS.items():
        sessions[k] = {"name": s.name, "time_zone": s.tz, "box": s.box_start + "-" + s.open, "open": s.open,
                       "last_signal": s.last_signal, "flat": s.flat_session, "flat_early": s.flat_early,
                       "us_calendar": s.us_calendar}
    cells = design.all_cells(MARKETS)
    prereg = {
        "written_at": datetime.now().isoformat(timespec="seconds"),
        "rule": "Written before any strategy result (only data and time zone checks were done). "
                "Change nothing after seeing a result: add a dated amendment.",
        "data": {
            "time_zones_checked_by": "studies/multi/m01_timezones.py -> results/multi/test0_timezones.csv "
                                     "(CME reopen at 18:00 NY, US/EU mismatch weeks, volume jump at the open)",
            "markets": markets,
        },
        "calendar": {
            "reference": "NYSE days from 2024-02-22 to 2026-11-17 (688 days): 55 % / 30 % / 15 %",
            "discovery": list(design.DISCOVERY), "validation": list(design.VALIDATION),
            "holdout": list(design.HOLDOUT),
            "day_assignment": "by LOCAL date of the session (China: Beijing date)",
            "holdout_rule": "Closed for everything (test 1 included) until test 9, opened only once "
                            "(results/multi/holdout_opened.json).",
            "nq_note": "For the NQ, validation and hold-out were already seen: no value as evidence.",
        },
        "sessions": sessions,
        "session_rules": {
            "us_holidays_skipped": config.NYSE_HOLIDAYS,
            "us_early_closes": US_EARLY_CLOSES,
            "early_close_rule": "US sessions: signals until " + EARLY_LAST_SIGNAL + ", flat " + EARLY_FLAT + " NY",
            "day_kept_if": "box >= 5 bars, one bar less than 30 min after the box start, >= 10 bars in the "
                           "first 30 min, data until the flat, no hole > " + str(MAX_GAP_MIN)
                           + " min between the box start and the flat",
            "candles": "anchored at the open; a range bar belongs to the candle where it starts",
        },
        "engine": {
            "signal": "first candle that closes outside the box, only one try per day and per open",
            "entry": "at market, open of the next bar, + 1 micro tick of slippage; R measured from the fill "
                     "price",
            "order_in_bar": "time exit, then stop, then target; stop and target in the same bar = stop; "
                            "bar that opens beyond the stop = filled at the open",
            "slippage": "1 MICRO tick on entry, stop, time exit (6E: 1 M6E tick = 2 6E ticks); "
                        "no slippage on the target",
            "commission": "MICRO round-trip commission (assumptions, to check with the prop firm): "
                          "1.50 $ (MNQ, MES, M2K, MGC, MCL, M6E), 3.50 $ (MBT)",
            "r_unit": "R = (profit in ticks - commission in ticks) / risk in ticks",
        },
        "test1_transfer": {
            "rules": ["NY shorts: New York 09:30, 5 min candle, box stop, 3R target, flat 15:55",
                      "China 2 min, box stop, 5R, flat 14:55 Beijing: longs, shorts, and both"],
            "markets": "ES, GC, BTC (+ NQ as a code check; CL, 6E, RTY when the data is there)",
            "hours": "same clock hours as the NQ for every market (NY 09:30 and China 09:30 Beijing)",
            "days": "discovery + validation (the hold-out stays closed; these rules will be reported on it at test 9)",
            "no_min_risk": "exact rules: no minimum risk (the number of trades it would remove is reported)",
            "criteria": {
                "positive": "mean R > 0",
                "halves": "same sign in the first and second half of the days (discovery+validation cut in 2)",
                "drift": "the breakout does better than 'always long' (longs) / 'always short' (shorts) / both "
                         "(both sides), same hour and same risk",
                "verdict": "t > 2 and the 3 criteria = it works; t between 1 and 2 and the 3 criteria = watch it; "
                           "else = does not transfer",
            },
        },
        "test2_grid": {
            "cells": [c[0] + "|" + c[1] + "|" + c[2] for c in cells],
            "n_cells": len(cells),
            "timeframes_min": design.TIMEFRAMES,
            "targets_r": design.TARGET_LABELS,
            "stops": design.STOP_LABELS,
            "atr": "Wilder ATR(14) on clock candles of the signal candle size; value of the "
                   "last CLOSED candle at the time of the signal",
            "flats": "end of session or short exit (table of hours)",
            "configs_per_cell": design.N_CONFIGS_PER_CELL,
            "min_risk": "no trade if risk < 4 x (commission + 2 slippages), in ticks",
            "evaluable_config": "at least " + str(design.MIN_TRADES_CONFIG) + " trades in discovery",
            "per_cell_outputs": "share of settings > 0, best t, number of settings with t > 2, candle x R:R maps per stop",
            "no_validation_look": True,
        },
        "test3_overfitting": {
            "null": str(design.N_NULL_RUNS) + " random direction draws (seed " + str(design.NULL_SEED)
                    + "), same coin for every setting of a day; p of the best t and p of the number of t > 2",
            "bh": "Benjamini-Hochberg q = " + str(design.BH_Q) + " on the p 'number of t > 2', family of "
                  + str(design.N_CELLS_FAMILY) + " cells (untested cells: p = 1)",
            "pbo": "CSCV " + str(design.PBO_BLOCKS) + " blocks (information)",
            "drift_fade": "chosen setting: breakout vs always the same side at the same hour, and vs the opposite (fade)",
            "placebo": "same rule with the box and the open shifted by +90 and +210 min (information)",
            "stability": "chosen setting: mean R per block (4 equal blocks of the discovery)",
            "box_length": "15 and 60 min boxes with the chosen setting (information, not used to choose)",
        },
        "test4_decision": {
            "retained_if_all": [
                "at least 100 trades in discovery (chosen setting)",
                "at least 70 % of the 132 evaluable 'box stop' settings with mean R > 0",
                "number of settings with t > 2 beats chance after Benjamini-Hochberg",
                "the breakout beats the drift AND the fade (mean R, chosen setting)",
                "at least 3 blocks out of 4 positive (chosen setting)",
            ],
            "choice": "box stop; discovery t map (candle x target) smoothed by the mean of the 3x3 neighbours "
                      "(no target = neighbour of 10R), for each flat; we take the maximum of the smoothed map. "
                      "Another stop replaces the box stop only if the maximum of its smoothed map is higher "
                      "AND it does better trade by trade on validation (paired mean R > 0).",
            "validation": "frozen setting: mean R > 0 and t > 1 = confirmed; t > 2 = strong; else the cell is dropped",
        },
        "test5_rr_stability": "rolling windows of 2, 3, 4 months (1 month step) on discovery+validation, like "
                              "step21; information only: the frozen target is not changed before the hold-out",
        "test6_nq_ideas": "retained cells only: breakeven 1R, 1R staircase, lock +1R at +2R, trailing per candle, "
                          "limit entry (3 levels), partial exit 2 contracts; adopted only if paired t > 2 in "
                          "discovery AND difference > 0 in validation",
        "test7_8_portfolio": "correlations of the daily R; same $ per trade, half the risk on a cell whose "
                             "correlation with another retained cell is above 0.5; frozen before test 9",
        "test9_holdout": "only once (results/multi/holdout_opened.json), cells and portfolio frozen",
        "test10_prop": "Tradeify Select 50K and Bulenox 50K Option 2, only the markets allowed by each firm",
        "test11_bot": "only for the retained cells",
    }
    return prereg


def main():
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    if "--amend" in sys.argv:
        text = sys.argv[sys.argv.index("--amend") + 1]
        with open(OUT) as fh:
            prereg = json.load(fh)
        prereg.setdefault("amendments", []).append({"written_at": datetime.now().isoformat(timespec="seconds"),
                                                    "change": text})
        with open(OUT, "w") as fh:
            json.dump(prereg, fh, indent=1, ensure_ascii=False)
        print("amendment added")
        return
    if os.path.exists(OUT):
        print("preregistration.json already exists. Use --amend \"text\" to add a dated change.")
        return
    with open(OUT, "w") as fh:
        json.dump(build(), fh, indent=1, ensure_ascii=False)
    print("written", OUT)


if __name__ == "__main__":
    main()
