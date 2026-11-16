# multi: the pre-open box rules on other markets

**Short answer.** Nothing transfers. ES -0.00R, GC +0.07R, BTC +0.01R, CL -0.14R, 6E -0.14R, RTY +0.23R (30 trades).
No cell out of 38 beats chance after Benjamini-Hochberg. Gold London longs looked good in discovery (+0.16R),
then -0.12R in validation. Report: `results/multi_report.html`. Plan: `../../reports/NEXT_TESTS_MULTI_MARKETS.md`.

Run from the `pre_open_box/` folder, in order: `m00_convert_data.py`, `m01_timezones.py`, `m02_preregistration.py`,
then `m03` ... `m08`. `m09_test9_holdout.py` runs only once, at the very end (`--dry-run` = same code on validation days).
`m10_short_markets.py` and `m11_box_fraction_stops.py` are exploratory.
