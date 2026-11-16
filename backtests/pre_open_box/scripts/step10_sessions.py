"""
Step 10: the box breakout at three market opens: China, London, New York.
More candle sizes (anchored at each open) and more targets (RR).

Sessions are defined in local time (see pre_open/strategy/sessions.py):
  China   box 09:00-09:30 Beijing, signals until 14:00, flat 14:55 (or 12:00)
  London  box 07:30-08:00 London,  signals until 12:00, flat 13:25 (or 10:30)
  NY      box 09:00-09:30 NY,      signals until 15:00, flat 15:55 (or 12:00)

Grid per session: 12 candle sizes x exits (3 stops x 12 targets x 3 stop managements x 2 flat times)
x 3 sides (both, longs only, shorts only).

Protocol (same as step 8), by local date:
  DISCOVERY  2024-01-02 -> 2025-12-11 : all the searching
  VALIDATION 2025-12-12 -> 2026-11-13 : frozen candidates only
FROZEN RULES (written before running):
  Data-driven: trades >= 100 on discovery, t >= 2.5, mean R > 0 in each half-year
  (2024H1, 2024H2, 2025H1, 2025H2). Best 5 per session (identical trade sets counted once).
  Pre-specified: the base exit (5 min, box stop, 3R, fixed, session flat) for both / longs / shorts.

Outputs: results/sessions/*.csv and results/sessions_report.html
Run:  python scripts/step10_sessions.py   (~4 GB RAM)
"""
import base64
import io
import itertools
import json
import os
import time

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.colors import LinearSegmentedColormap, TwoSlopeNorm
import numpy as np
import pandas as pd

import _paths  # noqa: F401  (puts pre_open_box/ on sys.path)
import config
from pre_open.data.merge import load_combined_bars
from pre_open.data.candles import build_time_candles, add_atr, value_at_time
from pre_open.strategy.sessions import SESSIONS, build_session_days, find_session_breakouts
from pre_open.execution.exits import ExitConfig, TRAIL_CODES
from pre_open.execution.simulator import simulate_trades, compute_risk
from pre_open.analysis.pbo import cscv_pbo

OUT = os.path.join(config.RESULTS_DIR, "sessions")
TIMEFRAMES = [1, 2, 3, 4, 5, 6, 8, 10, 12, 15, 20, 30]
STOPS = [("box", 0.0), ("box_mid", 0.0), ("atr", 3.0)]
TARGETS = [1.0, 1.5, 2.0, 2.5, 3.0, 3.5, 4.0, 5.0, 6.0, 8.0, 10.0, 0.0]
TRAILS = [("none", 0.0, 0.0), ("breakeven", 1.0, 0.0), ("step", 1.0, 0.0)]
FLATS = ["session", "early"]
SIDES = ["both", "long", "short"]
MIN_TRADES_D = 100
MIN_T_D = 2.5
N_DATA_DRIVEN = 5
NULL_RUNS = 500
PBO_BLOCKS = 10
HALF_YEARS = [("2024-01-01", "2024-06-30"), ("2024-07-01", "2024-12-31"),
              ("2025-01-01", "2025-06-30"), ("2025-07-01", "2025-12-11")]
BASE_EXIT = ExitConfig("box", 0.0, 3.0, "none", 0.0, 0.0, "session")

BLUE = "#2a78d6"
ORANGE = "#eb6834"
INK = "#0b0b0b"
INK_2 = "#52514e"
SURFACE = "#fcfcfb"


def build_exits():
    exits = []
    for stop_type, stop_value in STOPS:
        for tp in TARGETS:
            for trail, trigger, distance in TRAILS:
                for flat in FLATS:
                    if trail != "none" and tp > 0 and trigger >= tp:
                        continue
                    exits.append(ExitConfig(stop_type, stop_value, tp, trail, trigger, distance, flat))
    return exits


def side_masks(direction):
    """(3, n_days) bool for both / long / short."""
    return np.stack([direction != 0, direction > 0, direction < 0])


def all_stats(r, direction, period):
    """
    r: (n_tf, n_exits, n_days), direction: (n_tf, n_days), period: (n_days,) bool.
    Returns count, mean, t, total with shape (n_tf, n_exits, 3 sides).
    """
    n_tf, n_ex, _ = r.shape
    count = np.zeros((n_tf, n_ex, 3))
    total = np.zeros((n_tf, n_ex, 3))
    sumsq = np.zeros((n_tf, n_ex, 3))
    for i in range(n_tf):
        masks = side_masks(direction[i]) & period[None, :]
        valid = ~np.isnan(r[i])
        r0 = np.where(valid, r[i], 0.0)
        for s in range(3):
            m = valid & masks[s][None, :]
            count[i, :, s] = m.sum(axis=1)
            total[i, :, s] = np.where(m, r0, 0.0).sum(axis=1)
            sumsq[i, :, s] = np.where(m, r0 * r0, 0.0).sum(axis=1)
    with np.errstate(divide="ignore", invalid="ignore"):
        mean = total / count
        var = (sumsq - count * mean * mean) / (count - 1)
        t = mean / np.sqrt(np.maximum(var, 1e-12)) * np.sqrt(count)
    return count, mean, t, total, sumsq


def to_img(fig):
    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=140, bbox_inches="tight", facecolor=SURFACE)
    plt.close(fig)
    return '<img src="data:image/png;base64,' + base64.b64encode(buf.getvalue()).decode() + '"/>'


def heatmap_figure(title, panels):
    """panels: list of (subtitle, matrix [tf x targets])"""
    cmap = LinearSegmentedColormap.from_list("div", [ORANGE, "#f2f1ee", BLUE])
    norm = TwoSlopeNorm(vmin=-0.4, vcenter=0.0, vmax=0.4)
    fig, axes = plt.subplots(1, len(panels), figsize=(5.0 * len(panels), 5.0))
    tp_labels = [("none" if x == 0 else ("{:g}".format(x))) for x in TARGETS]
    for ax, (sub, mat) in zip(axes, panels):
        ax.imshow(np.clip(mat, -0.4, 0.4), cmap=cmap, norm=norm, aspect="auto")
        for i in range(mat.shape[0]):
            for j in range(mat.shape[1]):
                if np.isfinite(mat[i, j]):
                    ax.text(j, i, "{:+.2f}".format(mat[i, j]).replace("+0.", "+.").replace("-0.", "-."),
                            ha="center", va="center", fontsize=6.5, color=INK)
        ax.set_xticks(range(len(TARGETS)))
        ax.set_xticklabels(tp_labels, fontsize=8, color=INK_2)
        ax.set_yticks(range(len(TIMEFRAMES)))
        ax.set_yticklabels([str(x) + " min" for x in TIMEFRAMES], fontsize=8, color=INK_2)
        ax.set_xlabel("Target (R)", fontsize=9, color=INK_2)
        ax.set_title(sub, fontsize=10, color=INK)
        for side in ["top", "right", "left", "bottom"]:
            ax.spines[side].set_visible(False)
    fig.suptitle(title, fontsize=11, color=INK, x=0.01, ha="left")
    return to_img(fig)


def main():
    clock = time.time()
    os.makedirs(OUT, exist_ok=True)
    bars = load_combined_bars()
    ts = bars["ts_ny"].values.astype("datetime64[ns]").astype(np.int64)
    o = bars["open"].values.astype(np.float64)
    h = bars["high"].values.astype(np.float64)
    l = bars["low"].values.astype(np.float64)
    c = bars["close"].values.astype(np.float64)
    c5 = build_time_candles(bars, 5)
    add_atr(c5, 14, "atr14")
    c5 = c5[["end", "atr14"]]
    del bars
    slip = config.SLIPPAGE_TICKS * config.TICK_SIZE
    comm = config.COMMISSION_PER_ROUND_TURN / config.POINT_VALUE
    exits = build_exits()
    exit_names = [e.name for e in exits]
    base_exit = exit_names.index(BASE_EXIT.name)
    print(str(len(TIMEFRAMES)) + " candle sizes x " + str(len(exits)) + " exits x 3 sides = "
          + format(len(TIMEFRAMES) * len(exits) * 3, ",") + " configs per session")

    session_rows = []
    frozen_rows = []
    heat_html = []
    heat_tables = []
    rng = np.random.default_rng(config.RANDOM_SEED)
    for sess in SESSIONS:
        t0 = time.time()
        days = build_session_days(ts, sess, config.NYSE_HOLIDAYS)
        local = days["local_date"]
        in_d = np.asarray(local <= pd.Timestamp(config.DISCOVERY_END))
        in_v = np.asarray(local >= pd.Timestamp(config.VALIDATION_START))
        in_all = np.ones(len(days), dtype=bool)
        n_days = len(days)
        r_act = np.full((len(TIMEFRAMES), len(exits), n_days), np.nan, dtype=np.float32)
        r_mir = np.full((len(TIMEFRAMES), len(exits), n_days), np.nan, dtype=np.float32)
        direction = np.zeros((len(TIMEFRAMES), n_days), dtype=np.int64)
        box_size = None
        flat_bars = {"session": days["i_flat_session"].values.astype(np.int64),
                     "early": days["i_flat_early"].values.astype(np.int64)}
        last_bars = days["i_last"].values.astype(np.int64)
        for i, tf in enumerate(TIMEFRAMES):
            br = find_session_breakouts(ts, h, l, c, o, days, tf, slip)
            d = br["direction"]
            direction[i] = d
            sig_times = br["signal_end_ns"].astype("datetime64[ns]")
            extra = pd.DataFrame({"box_high": br["box_high"], "box_low": br["box_low"], "box_mid": br["box_mid"],
                                  "atr5": value_at_time(c5, "atr14", sig_times)})
            if box_size is None:
                box_size = br["box_high"] - br["box_low"]
            mirror_d = -d
            mirror_fill = br["entry_raw"] + mirror_d * slip
            for e, cfg in enumerate(exits):
                risk = compute_risk(cfg, d, br["entry_fill"], extra)
                risk = np.where(d != 0, risk, np.nan)
                args = (float(cfg.tp_r), TRAIL_CODES[cfg.trail_type], float(cfg.trail_trigger_r),
                        float(cfg.trail_distance_r), slip)
                p, _, _ = simulate_trades(o, h, l, c, br["entry_bar"], flat_bars[cfg.flat_time], last_bars, d,
                                          br["entry_fill"], risk, *args)
                pm, _, _ = simulate_trades(o, h, l, c, br["entry_bar"], flat_bars[cfg.flat_time], last_bars, mirror_d,
                                           mirror_fill, risk, *args)
                r_act[i, e] = (p - comm) / risk
                r_mir[i, e] = (pm - comm) / risk

        cD, mD, tD, totD, _ = all_stats(r_act, direction, in_d)
        cV, mV, tV, totV, _ = all_stats(r_act, direction, in_v)
        cA, mA, tA, totA, _ = all_stats(r_act, direction, in_all)

        # ---- null test on discovery: best t when direction is a coin flip
        real_best = np.nanmax(np.where(cD >= MIN_TRADES_D, tD, np.nan))
        real_above2 = int(np.sum((cD >= MIN_TRADES_D) & (tD > 2)))
        null_best = []
        null_above2 = []
        for _ in range(NULL_RUNS):
            flip = rng.random(n_days) < 0.5
            rn = np.where(flip[None, None, :], r_mir, r_act)
            dn = np.where(flip[None, :], -direction, direction)
            cn, _, tn, _, _ = all_stats(rn, dn, in_d)
            ok = cn >= MIN_TRADES_D
            null_best.append(np.nanmax(np.where(ok, tn, np.nan)))
            null_above2.append(int(np.sum(ok & (tn > 2))))
        null_best = np.array(null_best)
        p_best = float((1 + np.sum(null_best >= real_best)) / (1 + NULL_RUNS))
        p_above2 = float((1 + np.sum(np.array(null_above2) >= real_above2)) / (1 + NULL_RUNS))

        # ---- PBO on discovery
        d_idx = np.nonzero(in_d)[0]
        blocks = np.array_split(d_idx, PBO_BLOCKS)
        bc, bs, bq = [], [], []
        for blk in blocks:
            pm_ = np.zeros(n_days, dtype=bool)
            pm_[blk] = True
            cb, _, _, sb, qb = all_stats(r_act, direction, pm_)
            bc.append(cb.ravel())
            bs.append(sb.ravel())
            bq.append(qb.ravel())
        pbo = cscv_pbo(np.stack(bc, 1), np.stack(bs, 1), np.stack(bq, 1), MIN_TRADES_D / 2)

        # ---- half-year positivity on discovery
        all_pos = np.ones(cD.shape, dtype=bool)
        for start, end in HALF_YEARS:
            hm = np.asarray((local >= pd.Timestamp(start)) & (local <= pd.Timestamp(end)))
            cb, mb, _, _, _ = all_stats(r_act, direction, hm)
            all_pos = all_pos & (cb > 0) & (mb > 0)

        # ---- frozen candidates
        qualified = (cD >= MIN_TRADES_D) & (tD >= MIN_T_D) & all_pos
        rows = []
        for i, e, s in zip(*np.nonzero(qualified)):
            rows.append({"tf": TIMEFRAMES[i], "exit_id": int(e), "side": SIDES[s], "i": int(i), "s": int(s),
                         "trades_d": int(cD[i, e, s]), "mean_d": float(mD[i, e, s]), "t_d": float(tD[i, e, s])})
        chosen = []
        if len(rows) > 0:
            q = pd.DataFrame(rows).sort_values("t_d", ascending=False)
            q["key"] = q["tf"].astype(str) + q["side"] + q["trades_d"].astype(str) + q["mean_d"].round(6).astype(str)
            q = q.drop_duplicates("key")
            for _, row in q.head(N_DATA_DRIVEN).iterrows():
                chosen.append(("data-driven", int(row["i"]), int(row["exit_id"]), int(row["s"])))
        i5 = TIMEFRAMES.index(5)
        for s in range(3):
            chosen.append(("base exit, 5 min", i5, base_exit, s))
        for kind, i, e, s in chosen:
            frozen_rows.append({"session": sess.key, "kind": kind, "candle": str(TIMEFRAMES[i]) + " min",
                                "side": SIDES[s], "exit": exit_names[e],
                                "D trades": int(cD[i, e, s]), "D mean R": mD[i, e, s], "D t": tD[i, e, s],
                                "V trades": int(cV[i, e, s]), "V mean R": mV[i, e, s], "V t": tV[i, e, s],
                                "V total R": totV[i, e, s]})

        # ---- heatmaps: box stop, fixed, session flat, all data
        panels = []
        for s, side in enumerate(SIDES):
            mat = np.full((len(TIMEFRAMES), len(TARGETS)), np.nan)
            for j, tp in enumerate(TARGETS):
                e = exit_names.index(ExitConfig("box", 0.0, tp, "none", 0.0, 0.0, "session").name)
                mat[:, j] = mA[:, e, s]
                for i, tf in enumerate(TIMEFRAMES):
                    heat_tables.append({"session": sess.key, "side": side, "candle": tf, "target": tp,
                                        "mean R all": mA[i, e, s], "t all": tA[i, e, s], "trades all": int(cA[i, e, s]),
                                        "mean R D": mD[i, e, s], "mean R V": mV[i, e, s]})
            panels.append((side + (" sides" if side == "both" else "s only"), mat))
        heat_html.append(heatmap_figure(sess.name + ": mean R per trade, box stop, no trailing, all 3 years", panels))

        # ---- consistency of the whole grid: discovery vs validation
        okc = (cD >= MIN_TRADES_D) & (cV >= 15) & np.isfinite(tD) & np.isfinite(tV)
        rank_corr = float(pd.Series(tD[okc]).rank().corr(pd.Series(tV[okc]).rank()))
        share_pos_both = float(np.mean((mD[okc] > 0) & (mV[okc] > 0)))
        side_rows = {}
        for s, side in enumerate(SIDES):
            ok = (cA[:, :, s] >= 50)
            side_rows[side] = float(np.mean(mA[:, :, s][ok] > 0))
        session_rows.append({
            "session": sess.name, "days": n_days,
            "first day": str(local.iloc[0].date()), "last day": str(local.iloc[-1].date()),
            "median box (pts)": float(np.nanmedian(box_size)),
            "share configs > 0 (both)": side_rows["both"], "share configs > 0 (longs)": side_rows["long"],
            "share configs > 0 (shorts)": side_rows["short"],
            "best D t": float(real_best), "luck best t (median)": float(np.median(null_best)), "p best": p_best,
            "configs D t>2": real_above2, "luck configs t>2 (median)": float(np.median(null_above2)), "p count": p_above2,
            "PBO": pbo["pbo"], "D->V rank corr": rank_corr, "share > 0 in D and V": share_pos_both,
            "qualified configs": int(qualified.sum()),
        })
        print("  " + sess.key + ": " + str(n_days) + " days, " + str(round(time.time() - t0, 1)) + " s")

    summary = pd.DataFrame(session_rows)
    frozen = pd.DataFrame(frozen_rows)
    heat = pd.DataFrame(heat_tables)
    summary.to_csv(os.path.join(OUT, "summary.csv"), index=False, float_format="%.4f")
    frozen.to_csv(os.path.join(OUT, "frozen_validation.csv"), index=False, float_format="%.4f")
    heat.to_csv(os.path.join(OUT, "heatmap_box_stop.csv"), index=False, float_format="%.4f")
    with open(os.path.join(OUT, "heatmaps.json"), "w") as fh:
        json.dump(heat_html, fh)
    pd.set_option("display.width", 250)
    pd.set_option("display.max_colwidth", 60)
    print(summary.round(3).T.to_string())
    print(frozen.round(3).to_string(index=False))
    print("time", round(time.time() - clock, 1), "s")


if __name__ == "__main__":
    main()
