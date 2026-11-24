# Single prints NQ : résultats

Coûts inclus : 1 tick sur les stops et sorties au marché, 0 sur les limites touchées, commission 4.40 $ (= 0.88 tick). Résultats en **ticks nets par trade**.
Placebo = mêmes SP décalées de 40 à 160 ticks au hasard (2 copies). Si les SP ont un effet, le réel doit battre le placebo.

## 0. Vue d'ensemble

- 354 single prints, taille médiane 74 ticks, 0.50 par séance
- 33256 fills réels (découverte : 21569, validation : 11687)
- 55 % des fills arrivent après au moins une touche sans fill sur ce niveau

## A. Par niveau et par sens (découverte)

from_above = le prix descend sur le niveau -> long ; from_below = il monte -> short.

| level | approach | n_real | mean_real | win_real | t_real | mean_placebo | real_minus_placebo |
|---|---|---|---|---|---|---|---|
| HIGH | from_above | 2164 | -3.09 | 0.45 | -7.86 | -3.11 | 0.03 |
| HIGH | from_below | 2152 | -2.53 | 0.47 | -6.33 | -3.41 | 0.88 |
| IMB | from_above | 2187 | -2.93 | 0.45 | -7.61 | -2.37 | -0.55 |
| IMB | from_below | 2136 | -2.65 | 0.46 | -6.95 | -3.04 | 0.39 |
| LOW | from_above | 2166 | -3.59 | 0.43 | -9.34 | -2.94 | -0.65 |
| LOW | from_below | 2132 | -3.41 | 0.44 | -9.20 | -2.75 | -0.66 |
| MID | from_above | 2207 | -3.15 | 0.45 | -8.54 | -3.07 | -0.08 |
| MID | from_below | 2115 | -2.77 | 0.46 | -7.24 | -2.71 | -0.06 |
| POC | from_above | 2180 | -3.15 | 0.45 | -8.15 | -2.65 | -0.50 |
| POC | from_below | 2130 | -3.10 | 0.45 | -8.27 | -3.32 | 0.22 |

| level | approach | n_real | mean_real | win_real | t_real | mean_placebo | real_minus_placebo |
|---|---|---|---|---|---|---|---|
| HIGH | from_above | 2164 | -5.34 | 0.47 | -3.06 | -3.96 | -1.38 |
| HIGH | from_below | 2152 | 0.01 | 0.51 | 0.00 | -2.99 | 3.00 |
| IMB | from_above | 2187 | -5.09 | 0.47 | -2.66 | -2.31 | -2.79 |
| IMB | from_below | 2136 | -1.71 | 0.50 | -0.85 | -2.38 | 0.67 |
| LOW | from_above | 2166 | -5.16 | 0.47 | -2.72 | -3.41 | -1.75 |
| LOW | from_below | 2132 | -1.00 | 0.50 | -0.56 | -1.22 | 0.21 |
| MID | from_above | 2207 | -4.18 | 0.48 | -2.27 | -2.52 | -1.66 |
| MID | from_below | 2115 | -3.75 | 0.48 | -1.97 | -3.29 | -0.46 |
| POC | from_above | 2180 | -5.89 | 0.46 | -3.30 | -3.64 | -2.24 |
| POC | from_below | 2130 | -1.12 | 0.50 | -0.61 | -2.14 | 1.02 |

## B. Avec la direction de la SP (TP30/SL30, découverte)

| level | approach | dir_label | n_real | mean_real | win_real | t_real | mean_placebo | real_minus_placebo |
|---|---|---|---|---|---|---|---|---|
| HIGH | from_above | SP baissière | 844 | -3.33 | 0.47 | -2.93 | -3.07 | -0.26 |
| HIGH | from_above | SP haussière | 1320 | -4.34 | 0.45 | -4.74 | -2.96 | -1.38 |
| HIGH | from_below | SP baissière | 957 | -2.02 | 0.49 | -1.62 | -3.62 | 1.60 |
| HIGH | from_below | SP haussière | 1195 | -2.63 | 0.48 | -2.39 | -4.10 | 1.47 |
| IMB | from_above | SP baissière | 879 | -1.14 | 0.50 | -0.93 | -2.70 | 1.56 |
| IMB | from_above | SP haussière | 1308 | -3.81 | 0.46 | -3.78 | -2.35 | -1.45 |
| IMB | from_below | SP baissière | 971 | -2.10 | 0.49 | -1.75 | -3.46 | 1.36 |
| IMB | from_below | SP haussière | 1165 | -2.82 | 0.48 | -2.32 | -2.77 | -0.05 |
| LOW | from_above | SP baissière | 911 | -2.55 | 0.48 | -2.11 | -2.58 | 0.03 |
| LOW | from_above | SP haussière | 1255 | -4.76 | 0.44 | -4.68 | -3.10 | -1.66 |
| LOW | from_below | SP baissière | 974 | -3.20 | 0.47 | -2.56 | -1.90 | -1.30 |
| LOW | from_below | SP haussière | 1158 | -2.28 | 0.49 | -2.14 | -3.11 | 0.84 |
| MID | from_above | SP baissière | 894 | -2.57 | 0.48 | -2.27 | -1.89 | -0.68 |
| MID | from_above | SP haussière | 1313 | -4.33 | 0.45 | -3.83 | -2.79 | -1.55 |
| MID | from_below | SP baissière | 953 | -4.05 | 0.46 | -3.54 | -3.55 | -0.50 |
| MID | from_below | SP haussière | 1162 | -2.48 | 0.48 | -2.14 | -3.21 | 0.72 |
| POC | from_above | SP baissière | 876 | -2.49 | 0.48 | -2.38 | -2.87 | 0.37 |
| POC | from_above | SP haussière | 1304 | -4.09 | 0.46 | -4.13 | -3.07 | -1.03 |
| POC | from_below | SP baissière | 968 | -4.09 | 0.46 | -2.99 | -3.51 | -0.58 |
| POC | from_below | SP haussière | 1162 | -2.38 | 0.48 | -2.26 | -3.23 | 0.85 |

## D. Mémoire : âge de la SP en séances (tous niveaux, découverte)

Si une vieille SP ne dit plus rien, real_minus_placebo doit tendre vers 0 avec l'âge.

| age_bin | n_real | mean_real | win_real | t_real | mean_placebo | real_minus_placebo |
|---|---|---|---|---|---|---|
| 1 | 1795 | -3.17 | 0.47 | -3.16 | -2.65 | -0.52 |
| 2-3 | 2115 | -2.78 | 0.48 | -3.70 | -2.53 | -0.25 |
| 4-7 | 2732 | -2.89 | 0.48 | -4.12 | -3.14 | 0.25 |
| 8-15 | 4406 | -3.45 | 0.47 | -4.88 | -2.72 | -0.73 |
| 16-30 | 5385 | -2.29 | 0.49 | -3.53 | -3.67 | 1.38 |
| 31+ | 5136 | -4.08 | 0.46 | -5.27 | -2.78 | -1.29 |

### Numéro du trade sur ce niveau (TP30/SL30)

| fill_bin | n_real | mean_real | win_real | t_real | mean_placebo | real_minus_placebo |
|---|---|---|---|---|---|---|
| 1er trade | 1012 | -3.77 | 0.46 | -2.80 | -2.33 | -1.44 |
| 2e | 1011 | -3.32 | 0.47 | -2.52 | -3.55 | 0.23 |
| 3e+ | 19546 | -3.11 | 0.47 | -8.46 | -3.01 | -0.10 |

### La zone a déjà été traversée entièrement avant le trade ? (TP30/SL30)

| traversed | n_real | mean_real | win_real | t_real | mean_placebo | real_minus_placebo |
|---|---|---|---|---|---|---|
| 0 | 2234 | -4.36 | 0.45 | -5.11 | -3.33 | -1.03 |
| 1 | 19335 | -3.01 | 0.47 | -8.13 | -2.97 | -0.04 |

## E. Taille de la SP (TP30/SL30)

| size_bin | n_real | mean_real | win_real | t_real | mean_placebo | real_minus_placebo |
|---|---|---|---|---|---|---|
| 4-8 | 705 | -4.62 | 0.45 | -2.33 | -3.74 | -0.89 |
| 9-16 | 1554 | -3.30 | 0.47 | -2.45 | -1.58 | -1.72 |
| 17-32 | 2847 | -2.59 | 0.48 | -2.97 | -3.67 | 1.08 |
| 33-64 | 4874 | -3.93 | 0.46 | -6.08 | -2.71 | -1.23 |
| 65-128 | 5411 | -2.95 | 0.47 | -5.38 | -3.07 | 0.12 |
| 129+ | 6178 | -2.75 | 0.48 | -5.89 | -3.13 | 0.38 |

### Taille / ATR journalier (quartiles)

| size_atr_bin | n_real | mean_real | win_real | t_real | mean_placebo | real_minus_placebo |
|---|---|---|---|---|---|---|
| Q1 petite | 4527 | -3.37 | 0.47 | -4.20 | -3.07 | -0.30 |
| Q2 | 5845 | -3.84 | 0.46 | -6.49 | -2.74 | -1.10 |
| Q3 | 5796 | -2.45 | 0.48 | -4.79 | -3.27 | 0.82 |
| Q4 grande | 5401 | -2.97 | 0.47 | -5.78 | -2.93 | -0.04 |

### Heure d'entrée (New York)

| hour_ny | n_real | mean_real | win_real | t_real | mean_placebo | real_minus_placebo |
|---|---|---|---|---|---|---|
| 0 | 332 | -3.03 | 0.47 | -1.34 | -5.96 | 2.93 |
| 1 | 443 | -0.62 | 0.51 | -0.24 | -1.20 | 0.58 |
| 2 | 621 | -3.49 | 0.47 | -1.67 | -3.88 | 0.39 |
| 3 | 1197 | -4.36 | 0.45 | -3.13 | -5.38 | 1.02 |
| 4 | 754 | -2.19 | 0.49 | -1.27 | -2.19 | -0.00 |
| 5 | 624 | -0.99 | 0.51 | -0.45 | -5.53 | 4.54 |
| 6 | 408 | 0.41 | 0.53 | 0.25 | 0.38 | 0.04 |
| 7 | 352 | 2.78 | 0.57 | 1.51 | -3.51 | 6.29 |
| 8 | 1557 | -5.51 | 0.43 | -3.18 | -2.73 | -2.78 |
| 9 | 2171 | -2.01 | 0.49 | -2.06 | -2.36 | 0.35 |
| 10 | 2867 | -2.48 | 0.48 | -3.03 | -2.92 | 0.44 |
| 11 | 1187 | -3.56 | 0.46 | -2.78 | -1.25 | -2.31 |
| 12 | 794 | -0.07 | 0.52 | -0.07 | -3.41 | 3.34 |
| 13 | 729 | -2.59 | 0.48 | -1.90 | -3.64 | 1.05 |
| 14 | 848 | -3.25 | 0.47 | -1.81 | -1.87 | -1.38 |
| 15 | 725 | -4.96 | 0.44 | -2.45 | -2.92 | -2.04 |
| 16 | 313 | -1.13 | 0.50 | -0.63 | -3.34 | 2.22 |
| 18 | 2643 | -4.44 | 0.45 | -5.30 | -3.00 | -1.44 |
| 19 | 916 | -5.64 | 0.43 | -3.05 | -3.59 | -2.05 |
| 20 | 1004 | -5.03 | 0.44 | -2.71 | -3.84 | -1.18 |
| 21 | 447 | -0.77 | 0.51 | -0.36 | -2.36 | 1.59 |
| 22 | 394 | -2.93 | 0.47 | -1.11 | -2.84 | -0.09 |
| 23 | 243 | -7.28 | 0.40 | -2.44 | -4.61 | -2.67 |

## C. Grille de sorties (découverte)

- 4830 réglages (cellule niveau x sens, sortie).
- Réglages avec t > 2 : **réel 0**, **placebo 0**. S'ils sont proches, ce qu'on trouve vient du hasard de la recherche, pas des SP.

Les 20 meilleurs (au moins 100 trades) :

| cell | exit | n | mean | win | t | blocks_pos | mean_placebo | t_placebo |
|---|---|---|---|---|---|---|---|---|
| IMB|from_below | atr5_tp3.0_sl1.0_120m | 2136 | 17.59 | 0.30 | 1.92 | 4.00 | 9.94 | 0.98 |
| IMB|from_below | trail_atr5_sl1.0_tr2.0_act2.0_tp0 | 2136 | 13.01 | 0.36 | 1.77 | 4.00 | 8.62 | 1.06 |
| IMB|from_below | atr5_tp2.0_sl1.0_120m | 2136 | 14.44 | 0.36 | 1.71 | 3.00 | 11.04 | 1.23 |
| IMB|from_below | atr5_tp5.0_sl1.0_120m | 2136 | 15.54 | 0.26 | 1.65 | 4.00 | 6.62 | 0.63 |
| LOW|from_above | atrd_tp0.2_sl0.05_end | 2166 | 18.42 | 0.19 | 1.45 | 2.00 | 8.11 | 0.82 |
| MID|from_above | atrd_tp0.2_sl0.05_end | 2207 | 14.65 | 0.18 | 1.41 | 2.00 | 8.94 | 0.75 |
| IMB|from_below | atr5_tp1.0_sl1.0_120m | 2136 | 5.12 | 0.52 | 1.41 | 4.00 | 4.54 | 1.30 |
| LOW|from_above | size_tp1.5_sl1.0_end | 2166 | 17.18 | 0.39 | 1.39 | 4.00 | 12.39 | 1.28 |
| IMB|from_above | size_tp2.0_sl1.0_end | 2187 | 14.83 | 0.32 | 1.35 | 4.00 | 19.61 | 1.61 |
| IMB|from_above | size_tp1.5_sl1.0_end | 2187 | 14.01 | 0.39 | 1.34 | 4.00 | 20.82 | 1.79 |
| LOW|from_below | atr5_tp5.0_sl1.0_120m | 2132 | 12.19 | 0.27 | 1.27 | 3.00 | 9.34 | 1.00 |
| HIGH|from_below | trail_atr5_sl2.0_tr2.0_act2.0_tp0 | 2152 | 14.48 | 0.51 | 1.24 | 3.00 | 9.55 | 0.89 |
| LOW|from_below | atr5_tp2.0_sl1.0_120m | 2132 | 10.36 | 0.37 | 1.23 | 2.00 | 9.07 | 1.11 |
| MID|from_above | size_tp2.0_sl1.0_end | 2207 | 13.41 | 0.32 | 1.22 | 3.00 | 12.77 | 1.12 |
| IMB|from_below | trail_atr5_sl2.0_tr2.0_act2.0_tp0 | 2136 | 13.25 | 0.50 | 1.20 | 4.00 | 14.54 | 1.30 |
| IMB|from_below | atr5_tp1.0_sl2.0_30m | 2136 | 5.09 | 0.61 | 1.18 | 3.00 | -0.11 | -0.03 |
| IMB|from_above | size_tp0.5_sl1.0_end | 2187 | 6.96 | 0.65 | 1.18 | 3.00 | 3.22 | 0.43 |
| HIGH|from_above | atrd_tp0.2_sl0.1_end | 2164 | 19.07 | 0.31 | 1.17 | 2.00 | 17.44 | 1.20 |
| POC|from_above | atrd_tp0.2_sl0.05_end | 2180 | 14.43 | 0.18 | 1.17 | 2.00 | 4.13 | 0.41 |
| IMB|from_above | atrd_tp0.2_sl0.05_end | 2187 | 14.55 | 0.18 | 1.15 | 2.00 | 4.18 | 0.48 |

## Sélection et validation

Règle (écrite avant) : {"min_trades": 200, "min_t": 2.5, "min_blocks_positive": 3, "must_beat_placebo": true, "max_selected": 10}

**Aucun réglage ne passe la règle.** Rien à valider.

## F. Niveau vers niveau (découverte)

Ton exemple : SP baissière (sp_dir = -1), le prix monte dedans (from_below), POC au-dessus du MID (poc_vs_mid = 1), short au POC, objectif le MID.

| entry | target | sl | approach | sp_dir | poc_vs_mid | n | mean | win | t | mean_placebo |
|---|---|---|---|---|---|---|---|---|---|---|
| POC | MID | sl8 | from_below | -1 | 1 | 442 | -3.49 | 0.22 | -5.00 | -1.78 |
| POC | MID | sl16 | from_below | -1 | 1 | 442 | -4.55 | 0.34 | -4.55 | -2.50 |
| POC | MID | sl30 | from_below | -1 | 1 | 442 | -5.88 | 0.48 | -3.50 | -0.89 |
| POC | MID | sl_edge+4 | from_below | -1 | 1 | 442 | -6.24 | 0.46 | -2.73 | -2.23 |

Toutes les combinaisons avec au moins 100 trades, triées par t :

| entry | target | sl | approach | sp_dir | poc_vs_mid | n | mean | win | t | mean_placebo |
|---|---|---|---|---|---|---|---|---|---|---|
| MID | IMB | sl_edge+4 | from_above | 1 | 1 | 266 | 21.56 | 0.64 | 1.59 | 11.05 |
| MID | IMB | sl_edge+4 | from_above | -1 | -1 | 133 | 32.24 | 0.68 | 1.50 | -14.30 |
| IMB | LOW | sl_edge+4 | from_below | 1 | -1 | 542 | 3.24 | 0.51 | 1.25 | -1.91 |
| POC | LOW | sl_edge+4 | from_below | 1 | -1 | 470 | 2.76 | 0.73 | 1.18 | 2.10 |
| MID | POC | sl_edge+4 | from_above | 1 | 1 | 542 | 7.66 | 0.60 | 1.12 | 2.50 |
| LOW | MID | sl8 | from_above | -1 | -1 | 454 | 2.42 | 0.16 | 1.03 | -3.37 |
| IMB | POC | sl_edge+4 | from_above | -1 | -1 | 118 | 3.87 | 0.62 | 0.85 | 0.80 |
| POC | IMB | sl30 | from_below | 1 | 1 | 343 | 2.11 | 0.59 | 0.84 | -2.63 |
| LOW | HIGH | sl8 | from_above | -1 | -1 | 454 | 2.78 | 0.09 | 0.81 | -2.21 |
| MID | HIGH | sl30 | from_above | -1 | -1 | 436 | 4.07 | 0.35 | 0.79 | 2.45 |
| MID | IMB | sl30 | from_above | -1 | -1 | 133 | 9.73 | 0.54 | 0.71 | -5.77 |
| MID | IMB | sl16 | from_above | -1 | -1 | 133 | 8.35 | 0.38 | 0.62 | -4.19 |
| LOW | HIGH | sl8 | from_above | -1 | 1 | 457 | 3.17 | 0.08 | 0.60 | -1.42 |
| MID | HIGH | sl_edge+4 | from_above | 1 | 1 | 612 | 3.55 | 0.51 | 0.57 | 2.27 |
| MID | IMB | sl8 | from_above | -1 | -1 | 133 | 7.00 | 0.20 | 0.52 | -5.76 |
| POC | IMB | sl_edge+4 | from_above | -1 | -1 | 234 | 5.05 | 0.21 | 0.52 | -6.42 |
| IMB | HIGH | sl_edge+4 | from_above | -1 | 1 | 435 | 3.18 | 0.55 | 0.50 | -9.47 |
| IMB | POC | sl_edge+4 | from_below | -1 | -1 | 247 | 2.19 | 0.47 | 0.46 | -2.18 |
| LOW | IMB | sl8 | from_above | -1 | 1 | 424 | 0.74 | 0.16 | 0.39 | -2.82 |
| LOW | HIGH | sl30 | from_above | -1 | 1 | 457 | 2.30 | 0.25 | 0.37 | -2.14 |
| LOW | HIGH | sl_edge+4 | from_above | -1 | 1 | 457 | 0.96 | 0.04 | 0.34 | -2.37 |
| LOW | HIGH | sl30 | from_above | -1 | -1 | 454 | 2.22 | 0.21 | 0.32 | -6.83 |
| LOW | HIGH | sl16 | from_above | -1 | 1 | 457 | 1.64 | 0.15 | 0.30 | -1.01 |
| LOW | HIGH | sl16 | from_above | -1 | -1 | 454 | 1.18 | 0.14 | 0.28 | -2.64 |
| LOW | POC | sl8 | from_above | -1 | 1 | 457 | 0.52 | 0.11 | 0.26 | -2.31 |
