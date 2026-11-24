"""
Step 1: data -> single prints -> levels -> fills + path table.

    python scripts/s01_build.py                 # file from config.py
    python scripts/s01_build.py path/NQ.txt     # another file
"""
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import config as cfg                                     # noqa: E402
from lib.data_loader import load_bars, load_pre_open_cache   # noqa: E402
from lib.sessions import split_sessions                   # noqa: E402
from lib import pipeline                                  # noqa: E402


def main():
    if len(sys.argv) > 1:
        raw = Path(sys.argv[1])
    else:
        raw = cfg.RAW_FILE
    out = cfg.RESULTS_DIR
    out.mkdir(parents=True, exist_ok=True)
    t0 = time.time()

    if len(sys.argv) == 1 and cfg.SOURCE == "pre_open_cache":
        print("1. lecture du cache pre_open_box")
        bars = load_pre_open_cache(cfg.PRE_OPEN_PARTS, cfg.CACHE_DIR, cfg.PRE_OPEN_TIMEZONE)
    else:
        print("1. reading", raw)
        bars = load_bars(raw, cfg.CACHE_DIR, cfg.TICK_SIZE, cfg.RAW_TIMEZONE)
    bars, sessions = pipeline.prepare(bars, cfg)
    st = pipeline.session_table(bars, sessions)
    split = split_sessions(sessions, cfg.DISCOVERY_FRACTION, cfg.VALIDATION_FRACTION)
    print("   %d bars, %d sessions (%s -> %s)" % (len(bars), len(sessions), sessions[0], sessions[-1]))

    print("2. TPO profiles and single prints")
    sp = pipeline.build_single_prints(bars, sessions, st, cfg)
    sp["split"] = sp["session"].map(split)
    sp.to_csv(out / "sp_table.csv", index=False)
    print("   %d single prints (%.2f per session)" % (len(sp), len(sp) / max(len(sessions), 1)))

    print("3. levels (real + placebo)")
    lv = pipeline.build_levels(sp, cfg)
    lv.to_parquet(out / "levels.parquet", index=False)
    print("   %d levels, %d of them placebo" % (len(lv), int(lv["is_placebo"].sum())))

    print("4. pass on the data")
    ev, paths = pipeline.run_events(bars, sessions, st, lv, cfg)
    ev = pipeline.enrich_events(ev, lv, sp, st, split)
    ev.to_parquet(out / "events.parquet", index=False)
    np.savez_compressed(out / "paths.npz",
                        first_fav=paths["first_fav"], first_adv=paths["first_adv"],
                        h_gain=paths["h_gain"], h_off=paths["h_off"],
                        end_gain=paths["end_gain"], end_off=paths["end_off"],
                        mfe=paths["mfe"], mae=paths["mae"], trail=paths["trail"],
                        thresholds=paths["thresholds"], horizons=np.array(paths["horizons"]))
    st.to_csv(out / "sessions.csv")
    print("   %d fills (%d real, %d placebo)" % (len(ev), int((~ev["is_placebo"]).sum()), int(ev["is_placebo"].sum())))
    print("done in %.0f s" % (time.time() - t0))


if __name__ == "__main__":
    main()
