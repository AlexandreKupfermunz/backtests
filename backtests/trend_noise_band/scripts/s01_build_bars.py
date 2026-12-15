"""
Step 1: 1-second Sierra files -> 5-minute bars in New York time (cache/<MKT>_5m.pkl).
Also checks the time zone: the biggest volume jump must be at 09:30 New York.

Usage: python scripts/s01_build_bars.py NQ ES
"""
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import config
from lib.data import build_bars, volume_profile_check


def main():
    markets = sys.argv[1:]
    if len(markets) == 0:
        markets = list(config.RAW_FILES.keys())
    config.CACHE_DIR.mkdir(exist_ok=True)
    config.RESULTS_DIR.mkdir(exist_ok=True)
    checks = {}
    for mkt in markets:
        t0 = time.time()
        raw = config.DATA_DIR / config.RAW_FILES[mkt]
        print(f"[{mkt}] reading {raw}", flush=True)
        bars = build_bars(raw, config.SOURCE_TZ, config.TARGET_TZ, config.BAR_MINUTES)
        bars.to_pickle(config.CACHE_DIR / f"{mkt}_5m.pkl")
        _, jump_at, jump_size = volume_profile_check(bars)
        checks[mkt] = {
            "bars": int(len(bars)),
            "first": str(bars.index[0]),
            "last": str(bars.index[-1]),
            "biggest_volume_jump_at": jump_at,
            "jump_ratio": round(jump_size, 2),
            "seconds": round(time.time() - t0, 1),
        }
        print(f"[{mkt}] {checks[mkt]}", flush=True)
        if jump_at != "09:30":
            print(f"[{mkt}] WARNING: volume jump is not at 09:30, check SOURCE_TZ", flush=True)
    with open(config.RESULTS_DIR / "s01_bars_check.json", "w") as f:
        json.dump(checks, f, indent=2)


if __name__ == "__main__":
    main()
