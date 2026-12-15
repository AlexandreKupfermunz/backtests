"""
Step 4: pre-registration of the second round (mean reversion, partial exits, combination).
Written and saved BEFORE any of these results is computed.

Usage: python scripts/s04_preregistration.py
"""
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import config

PREREG = {
    "written_at": None,
    "market": "NQ (ES only as information)",
    "periods": {
        "discovery": ["2024-03-04", "2025-08-25"],
        "validation": ["2025-08-26", "2026-06-23"],
        "holdout": ["2026-06-24", "2026-11-27", "NOT OPENED in this round"],
    },
    "definitions": {
        "z": "signed move since the 09:30 open divided by the noise band sigma at that time of day: (close/open - 1) / sigma. sigma = mean |move| at that time over the 14 previous days.",
        "inside_band": "lower < close < upper with the gap-adjusted band of round 1.",
        "er": "Kaufman efficiency ratio over 20 five-minute bars.",
        "trend_early": "round-1 rules, entries 09:40-09:55 only.",
        "quiet_day": "a day with NO trend_early entry. Known at 09:55, so usable in real time from 10:00.",
    },
    "part1_deciles": {
        "what": "For every 5-min bar closing between 09:40 and 15:00: forward move from the next bar open to the close k bars later (k = 3, 6, 12 = 15, 30, 60 min, capped at the 15:55 bar), divided by ATR(14).",
        "groups": "deciles of z (cut points from discovery), split by ER below / above its discovery median. Also only bars after 09:55 on quiet days.",
        "standard_errors": "clustered by day (sum per day).",
        "reading": "Mean reversion exists if the forward move has the opposite sign of z in the outer deciles, with |t| > 2, in discovery AND in validation. If not: no reversion, and part 3 is expected to fail.",
    },
    "part2_partial_exits": {
        "base": "trend_early trades (round 1 rules).",
        "variants": "half the position exits at +T R with a limit order (filled if price trades 1 tick through), T in {1, 1.5, 2, 3}; the other half keeps the round-1 trailing stop; with and without moving the stop of the second half to breakeven after the partial. 8 variants + base.",
        "if both stop and target are inside the same bar": "stop first (worst case).",
        "reading": "Exploratory, no verdict. We report mean R, t, win rate, max drawdown and total without the best 5 % of trades, discovery and validation.",
    },
    "part3_mean_reversion": {
        "signal_bar_close": "09:55 to 14:55 (entry at the next bar open, 10:00 to 15:00).",
        "condition": "inside_band AND |z| >= z_min AND er < er_max. Fade: short if z > 0, long if z < 0.",
        "entry": "market at next bar open, 1 tick slippage.",
        "stop": "S_band: the band edge at the signal bar on the side of the trade, but at least 0.5 ATR from entry. S_atr: 1.5 ATR from entry. Stop fill like round 1 (gap at open, else stop + 1 tick).",
        "target": "T_open: the 09:30 open price. T_half: halfway between entry and the open. Limit order, filled if price trades 1 tick through. If the open is already on the wrong side of the entry: no trade.",
        "time_exit": "at the open of the bar 60 min after entry, or 15:55, whichever first.",
        "positions": "one mean reversion trade at a time, several per day allowed.",
        "costs": "commission 4.50 $ per NQ round trip, 1 tick on market entries and stops, 0 on limit targets.",
        "universes": ["quiet_days (user idea: only when nothing happened before 09:55)", "all_days"],
        "grid": "z_min {0.5, 0.75} x er_max {0.30, 1.00 (no filter)} x stop {S_band, S_atr} x target {T_open, T_half} = 16 per universe, 32 total.",
        "primary": "quiet_days, z_min 0.5, er_max 0.30, S_band, T_open.",
        "verdict_on_primary": "CONFIRMED if validation mean R > 0 with t > 2 AND discovery mean R > 0 AND random-direction test p < 0.05 in discovery. WATCH if validation mean R > 0 but t < 2. REJECTED otherwise.",
        "grid_reading": "Share of the 32 variants positive in discovery, and how many of the ones positive in discovery stay positive in validation.",
        "random_direction": "same entries, coin flip on direction with mirrored stop and target distances, 2000 runs.",
        "my_expectation": "REJECTED. Earlier studies (previous range, spread NQ/ES) found no reversion of price levels, and targets are small relative to costs.",
    },
    "part4_combination": {
        "what": "trend_early + primary mean reversion (quiet days). Daily R, weekly correlation, total, max drawdown, total without best 5 % of trades, discovery and validation.",
        "reading": "Useful only if the mean reversion part is itself positive in validation.",
    },
}


def main():
    config.RESULTS_DIR.mkdir(exist_ok=True)
    path = config.RESULTS_DIR / "preregistration_round2.json"
    if path.exists():
        print("already written, not overwriting:", path)
        return
    PREREG["written_at"] = time.strftime("%Y-%m-%d %H:%M:%S")
    with open(path, "w") as f:
        json.dump(PREREG, f, indent=2)
    print("written", path, PREREG["written_at"])


if __name__ == "__main__":
    main()
