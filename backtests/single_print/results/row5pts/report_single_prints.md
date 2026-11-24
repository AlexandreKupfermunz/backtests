# Single prints NQ : résultats

Coûts inclus : 1 tick sur les stops et sorties au marché, 0 sur les limites touchées, commission 4.40 $ (= 0.88 tick). Résultats en **ticks nets par trade**.
Placebo = mêmes SP décalées de 40 à 160 ticks au hasard (2 copies). Si les SP ont un effet, le réel doit battre le placebo.

## 0. Vue d'ensemble

- 441 single prints, taille médiane 79 ticks, 0.62 par séance
- 38179 fills réels (découverte : 27885, validation : 10294)
- 56 % des fills arrivent après au moins une touche sans fill sur ce niveau

## A. Par niveau et par sens (découverte)

from_above = le prix descend sur le niveau -> long ; from_below = il monte -> short.

| level | approach | n_real | mean_real | win_real | t_real | mean_placebo | real_minus_placebo |
|---|---|---|---|---|---|---|---|
| HIGH | from_above | 2851 | -2.79 | 0.46 | -8.11 | -2.87 | 0.08 |
| HIGH | from_below | 2751 | -3.18 | 0.45 | -8.47 | -3.02 | -0.16 |
| IMB | from_above | 2807 | -3.43 | 0.44 | -8.93 | -2.55 | -0.88 |
| IMB | from_below | 2768 | -2.87 | 0.45 | -7.97 | -2.88 | 0.01 |
| LOW | from_above | 2880 | -3.34 | 0.44 | -8.68 | -2.88 | -0.46 |
| LOW | from_below | 2682 | -3.83 | 0.43 | -9.09 | -2.90 | -0.93 |
| MID | from_above | 2800 | -3.34 | 0.44 | -9.00 | -3.09 | -0.25 |
| MID | from_below | 2786 | -2.77 | 0.46 | -8.73 | -2.74 | -0.04 |
| POC | from_above | 2786 | -3.38 | 0.44 | -9.24 | -2.92 | -0.47 |
| POC | from_below | 2774 | -3.37 | 0.44 | -9.44 | -3.05 | -0.32 |

| level | approach | n_real | mean_real | win_real | t_real | mean_placebo | real_minus_placebo |
|---|---|---|---|---|---|---|---|
| HIGH | from_above | 2851 | -5.23 | 0.47 | -3.06 | -3.11 | -2.12 |
| HIGH | from_below | 2751 | -1.50 | 0.50 | -0.96 | -2.34 | 0.84 |
| IMB | from_above | 2807 | -6.28 | 0.46 | -3.40 | -6.31 | 0.03 |
| IMB | from_below | 2768 | -2.72 | 0.49 | -1.62 | -1.63 | -1.09 |
| LOW | from_above | 2880 | -3.62 | 0.48 | -1.99 | -5.64 | 2.02 |
| LOW | from_below | 2682 | -4.18 | 0.48 | -2.21 | 0.73 | -4.90 |
| MID | from_above | 2800 | -4.94 | 0.47 | -2.65 | -6.31 | 1.36 |
| MID | from_below | 2786 | -3.99 | 0.48 | -2.33 | -1.40 | -2.59 |
| POC | from_above | 2786 | -5.44 | 0.47 | -3.14 | -6.10 | 0.66 |
| POC | from_below | 2774 | -4.07 | 0.48 | -2.52 | -1.22 | -2.85 |

## B. Avec la direction de la SP (TP30/SL30, découverte)

| level | approach | dir_label | n_real | mean_real | win_real | t_real | mean_placebo | real_minus_placebo |
|---|---|---|---|---|---|---|---|---|
| HIGH | from_above | SP baissière | 1157 | -3.65 | 0.46 | -3.35 | -1.10 | -2.55 |
| HIGH | from_above | SP haussière | 1694 | -3.18 | 0.47 | -3.55 | -3.01 | -0.17 |
| HIGH | from_below | SP baissière | 1225 | -2.47 | 0.48 | -2.24 | -2.89 | 0.42 |
| HIGH | from_below | SP haussière | 1526 | -3.50 | 0.47 | -3.54 | -2.85 | -0.64 |
| IMB | from_above | SP baissière | 1169 | -3.13 | 0.47 | -3.07 | -2.70 | -0.42 |
| IMB | from_above | SP haussière | 1638 | -4.62 | 0.45 | -4.44 | -3.62 | -1.00 |
| IMB | from_below | SP baissière | 1281 | -2.64 | 0.48 | -2.68 | -3.27 | 0.63 |
| IMB | from_below | SP haussière | 1487 | -3.49 | 0.47 | -3.43 | -2.79 | -0.70 |
| LOW | from_above | SP baissière | 1239 | -3.42 | 0.47 | -2.92 | -2.27 | -1.15 |
| LOW | from_above | SP haussière | 1641 | -3.78 | 0.46 | -3.95 | -4.62 | 0.85 |
| LOW | from_below | SP baissière | 1259 | -4.99 | 0.44 | -4.47 | -1.39 | -3.60 |
| LOW | from_below | SP haussière | 1423 | -3.76 | 0.46 | -3.72 | -1.43 | -2.33 |
| MID | from_above | SP baissière | 1159 | -3.96 | 0.46 | -3.85 | -3.85 | -0.11 |
| MID | from_above | SP haussière | 1641 | -4.40 | 0.45 | -4.34 | -3.04 | -1.36 |
| MID | from_below | SP baissière | 1280 | -3.21 | 0.47 | -3.10 | -1.51 | -1.70 |
| MID | from_below | SP haussière | 1506 | -2.92 | 0.47 | -2.98 | -2.33 | -0.59 |
| POC | from_above | SP baissière | 1150 | -3.29 | 0.47 | -3.35 | -2.69 | -0.60 |
| POC | from_above | SP haussière | 1636 | -3.47 | 0.47 | -3.87 | -3.83 | 0.36 |
| POC | from_below | SP baissière | 1284 | -3.23 | 0.47 | -2.89 | -3.13 | -0.10 |
| POC | from_below | SP haussière | 1490 | -3.14 | 0.47 | -3.17 | -2.47 | -0.67 |

## D. Mémoire : âge de la SP en séances (tous niveaux, découverte)

Si une vieille SP ne dit plus rien, real_minus_placebo doit tendre vers 0 avec l'âge.

| age_bin | n_real | mean_real | win_real | t_real | mean_placebo | real_minus_placebo |
|---|---|---|---|---|---|---|
| 1 | 1909 | -1.33 | 0.50 | -1.58 | -1.52 | 0.19 |
| 2-3 | 2453 | -4.33 | 0.45 | -5.33 | -3.30 | -1.02 |
| 4-7 | 3515 | -2.27 | 0.49 | -3.65 | -3.29 | 1.01 |
| 8-15 | 5258 | -4.03 | 0.46 | -5.97 | -2.85 | -1.19 |
| 16-30 | 7420 | -4.22 | 0.45 | -7.52 | -3.13 | -1.09 |
| 31+ | 7330 | -3.38 | 0.47 | -5.69 | -2.30 | -1.08 |

### Numéro du trade sur ce niveau (TP30/SL30)

| fill_bin | n_real | mean_real | win_real | t_real | mean_placebo | real_minus_placebo |
|---|---|---|---|---|---|---|
| 1er trade | 1205 | -0.65 | 0.51 | -0.49 | -1.98 | 1.34 |
| 2e | 1203 | -3.28 | 0.47 | -2.96 | -2.40 | -0.88 |
| 3e+ | 25477 | -3.68 | 0.46 | -10.62 | -2.84 | -0.84 |

### La zone a déjà été traversée entièrement avant le trade ? (TP30/SL30)

| traversed | n_real | mean_real | win_real | t_real | mean_placebo | real_minus_placebo |
|---|---|---|---|---|---|---|
| 0 | 2617 | -2.35 | 0.48 | -2.75 | -2.09 | -0.25 |
| 1 | 25268 | -3.65 | 0.46 | -10.51 | -2.86 | -0.80 |

## E. Taille de la SP (TP30/SL30)

| size_bin | n_real | mean_real | win_real | t_real | mean_placebo | real_minus_placebo |
|---|---|---|---|---|---|---|
| 17-32 | 7075 | -4.32 | 0.45 | -7.14 | -3.42 | -0.90 |
| 33-64 | 5184 | -3.93 | 0.46 | -6.73 | -2.10 | -1.83 |
| 65-128 | 6248 | -2.70 | 0.48 | -4.89 | -2.92 | 0.23 |
| 129+ | 9378 | -3.27 | 0.47 | -7.79 | -2.61 | -0.66 |

### Taille / ATR journalier (quartiles)

| size_atr_bin | n_real | mean_real | win_real | t_real | mean_placebo | real_minus_placebo |
|---|---|---|---|---|---|---|
| Q1 petite | 7436 | -4.30 | 0.45 | -7.32 | -3.36 | -0.94 |
| Q2 | 6523 | -3.47 | 0.47 | -6.33 | -2.40 | -1.07 |
| Q3 | 7101 | -2.93 | 0.47 | -5.89 | -2.34 | -0.59 |
| Q4 grande | 6825 | -3.38 | 0.47 | -6.77 | -3.02 | -0.36 |

### Heure d'entrée (New York)

| hour_ny | n_real | mean_real | win_real | t_real | mean_placebo | real_minus_placebo |
|---|---|---|---|---|---|---|
| 0 | 382 | -5.21 | 0.44 | -2.04 | -4.30 | -0.91 |
| 1 | 501 | -3.88 | 0.46 | -1.30 | -2.80 | -1.08 |
| 2 | 620 | -3.94 | 0.46 | -1.79 | -3.85 | -0.09 |
| 3 | 1362 | -5.05 | 0.44 | -4.33 | -3.71 | -1.35 |
| 4 | 812 | -2.81 | 0.48 | -2.16 | -1.69 | -1.11 |
| 5 | 582 | -1.07 | 0.51 | -0.53 | -3.07 | 2.01 |
| 6 | 544 | -1.83 | 0.49 | -1.06 | 0.05 | -1.88 |
| 7 | 526 | -1.15 | 0.50 | -0.57 | -3.40 | 2.25 |
| 8 | 1885 | -6.38 | 0.42 | -3.79 | -3.55 | -2.83 |
| 9 | 2964 | -2.59 | 0.48 | -3.12 | -2.79 | 0.19 |
| 10 | 3864 | -2.67 | 0.48 | -3.49 | -1.71 | -0.97 |
| 11 | 1467 | -2.23 | 0.49 | -1.56 | -2.14 | -0.09 |
| 12 | 939 | -0.37 | 0.52 | -0.28 | -0.97 | 0.60 |
| 13 | 974 | -4.57 | 0.45 | -2.79 | -2.79 | -1.79 |
| 14 | 1168 | -3.42 | 0.47 | -2.61 | -1.79 | -1.62 |
| 15 | 955 | -3.20 | 0.47 | -1.85 | -6.33 | 3.12 |
| 16 | 498 | -3.68 | 0.46 | -1.88 | 0.34 | -4.02 |
| 18 | 3955 | -4.19 | 0.45 | -4.74 | -2.92 | -1.27 |
| 19 | 1167 | -5.33 | 0.44 | -2.76 | -5.66 | 0.34 |
| 20 | 1355 | -4.64 | 0.45 | -2.98 | -4.02 | -0.62 |
| 21 | 584 | -0.02 | 0.52 | -0.01 | 0.40 | -0.42 |
| 22 | 428 | -8.08 | 0.39 | -2.37 | -3.65 | -4.43 |
| 23 | 353 | -3.19 | 0.47 | -1.69 | -1.50 | -1.70 |

## C. Grille de sorties (découverte)

- 4830 réglages (cellule niveau x sens, sortie).
- Réglages avec t > 2 : **réel 0**, **placebo 1**. S'ils sont proches, ce qu'on trouve vient du hasard de la recherche, pas des SP.

Les 20 meilleurs (au moins 100 trades) :

| cell | exit | n | mean | win | t | blocks_pos | mean_placebo | t_placebo |
|---|---|---|---|---|---|---|---|---|
| IMB|from_below | trail_atr5_sl1.0_tr2.0_act2.0_tp0 | 2768 | 15.13 | 0.35 | 1.78 | 3.00 | 16.16 | 1.90 |
| MID|from_above | size_tp2.0_sl0.5_end | 2800 | 11.61 | 0.20 | 1.55 | 4.00 | 1.01 | 0.16 |
| IMB|from_below | trail_atr5_sl2.0_tr2.0_act2.0_tp0 | 2768 | 18.28 | 0.51 | 1.47 | 4.00 | 20.88 | 1.68 |
| HIGH|from_above | atrd_tp0.2_sl0.02_end | 2851 | 7.03 | 0.09 | 1.43 | 4.00 | 5.67 | 1.13 |
| IMB|from_below | atr5_tp2.0_sl2.0_120m | 2768 | 15.79 | 0.51 | 1.38 | 3.00 | 16.01 | 1.42 |
| HIGH|from_below | trail_size_sl0.5_tr0.5_act0.5_tp0 | 2751 | 6.73 | 0.46 | 1.33 | 4.00 | 4.78 | 1.20 |
| IMB|from_below | size_tp2.0_sl0.25_end | 2768 | 8.77 | 0.11 | 1.30 | 4.00 | 3.58 | 0.64 |
| IMB|from_below | trail_atr5_sl1.0_tr1.0_act1.0_tp0 | 2768 | 6.44 | 0.49 | 1.28 | 3.00 | 5.74 | 1.40 |
| IMB|from_below | size_tp1.5_sl0.25_end | 2768 | 7.93 | 0.13 | 1.25 | 3.00 | 2.96 | 0.55 |
| IMB|from_below | atr5_tp5.0_sl2.0_120m | 2768 | 16.92 | 0.40 | 1.24 | 4.00 | 14.70 | 1.13 |
| LOW|from_below | atr5_tp5.0_sl1.0_end | 2682 | 23.82 | 0.19 | 1.17 | 4.00 | 7.29 | 0.43 |
| IMB|from_below | atr5_tp5.0_sl1.0_120m | 2768 | 10.66 | 0.26 | 1.13 | 3.00 | 7.70 | 0.88 |
| IMB|from_below | atr5_tp3.0_sl2.0_120m | 2768 | 14.33 | 0.43 | 1.13 | 3.00 | 17.69 | 1.42 |
| MID|from_above | size_tp2.0_sl1.0_end | 2800 | 13.08 | 0.33 | 1.12 | 2.00 | 4.15 | 0.38 |
| LOW|from_below | atr5_tp5.0_sl1.0_120m | 2682 | 12.18 | 0.26 | 1.09 | 3.00 | 7.08 | 0.80 |
| LOW|from_below | trail_atr5_sl1.0_tr2.0_act2.0_tp0 | 2682 | 8.84 | 0.34 | 1.08 | 3.00 | 17.40 | 2.12 |
| MID|from_above | size_tp0.5_sl0.5_end | 2800 | 5.26 | 0.46 | 1.07 | 3.00 | 0.16 | 0.04 |
| LOW|from_above | size_tp2.0_sl1.0_120m | 2880 | 6.31 | 0.38 | 1.06 | 2.00 | 1.47 | 0.27 |
| POC|from_above | size_tp2.0_sl0.5_end | 2786 | 7.31 | 0.20 | 1.06 | 2.00 | -4.93 | -0.85 |
| POC|from_above | size_tp2.0_sl1.0_end | 2786 | 10.83 | 0.33 | 1.03 | 3.00 | 4.83 | 0.43 |

## Sélection et validation

Règle (écrite avant) : {"min_trades": 200, "min_t": 2.5, "min_blocks_positive": 3, "must_beat_placebo": true, "max_selected": 10}

**Aucun réglage ne passe la règle.** Rien à valider.

## F. Niveau vers niveau (découverte)

Ton exemple : SP baissière (sp_dir = -1), le prix monte dedans (from_below), POC au-dessus du MID (poc_vs_mid = 1), short au POC, objectif le MID.

| entry | target | sl | approach | sp_dir | poc_vs_mid | n | mean | win | t | mean_placebo |
|---|---|---|---|---|---|---|---|---|---|---|
| POC | MID | sl8 | from_below | -1 | 1 | 596 | -3.35 | 0.21 | -4.16 | -2.98 |
| POC | MID | sl16 | from_below | -1 | 1 | 596 | -2.71 | 0.37 | -2.08 | -3.28 |
| POC | MID | sl30 | from_below | -1 | 1 | 596 | -3.13 | 0.52 | -1.81 | -2.77 |
| POC | MID | sl_edge+4 | from_below | -1 | 1 | 596 | 0.03 | 0.41 | 0.01 | -3.21 |

Toutes les combinaisons avec au moins 100 trades, triées par t :

| entry | target | sl | approach | sp_dir | poc_vs_mid | n | mean | win | t | mean_placebo |
|---|---|---|---|---|---|---|---|---|---|---|
| MID | IMB | sl_edge+4 | from_below | -1 | 1 | 291 | 8.30 | 0.73 | 2.04 | 2.44 |
| MID | IMB | sl_edge+4 | from_below | -1 | -1 | 371 | 15.17 | 0.62 | 1.66 | 4.45 |
| IMB | LOW | sl_edge+4 | from_below | -1 | 1 | 639 | 6.26 | 0.47 | 1.26 | 8.05 |
| IMB | POC | sl8 | from_below | -1 | -1 | 204 | 8.23 | 0.21 | 1.07 | -5.35 |
| MID | HIGH | sl30 | from_above | -1 | -1 | 499 | 5.58 | 0.31 | 1.01 | -2.59 |
| IMB | POC | sl16 | from_below | -1 | -1 | 204 | 7.89 | 0.32 | 1.00 | -8.81 |
| LOW | HIGH | sl30 | from_above | -1 | -1 | 555 | 6.69 | 0.21 | 0.98 | -4.33 |
| IMB | LOW | sl30 | from_below | -1 | -1 | 523 | 3.61 | 0.49 | 0.94 | -6.69 |
| IMB | POC | sl30 | from_below | -1 | -1 | 204 | 7.27 | 0.44 | 0.84 | -11.54 |
| IMB | POC | sl_edge+4 | from_below | -1 | -1 | 204 | 8.03 | 0.44 | 0.76 | -5.55 |
| IMB | MID | sl_edge+4 | from_below | -1 | 1 | 298 | 1.44 | 0.43 | 0.76 | 0.10 |
| MID | HIGH | sl_edge+4 | from_above | -1 | 1 | 653 | 10.29 | 0.49 | 0.72 | -1.88 |
| MID | HIGH | sl_edge+4 | from_above | -1 | -1 | 499 | 8.17 | 0.51 | 0.67 | 1.83 |
| LOW | MID | sl30 | from_above | -1 | -1 | 555 | 3.89 | 0.31 | 0.64 | -3.93 |
| IMB | LOW | sl8 | from_below | -1 | -1 | 523 | 1.91 | 0.22 | 0.62 | -4.61 |
| MID | HIGH | sl16 | from_above | -1 | -1 | 499 | 2.69 | 0.18 | 0.53 | -2.66 |
| MID | HIGH | sl_edge+4 | from_above | 1 | 1 | 799 | 2.59 | 0.51 | 0.34 | -0.75 |
| IMB | LOW | sl16 | from_below | -1 | -1 | 523 | 1.02 | 0.34 | 0.32 | -6.06 |
| MID | LOW | sl_edge+4 | from_below | 1 | 1 | 772 | 2.52 | 0.50 | 0.28 | 4.25 |
| POC | LOW | sl30 | from_below | -1 | -1 | 441 | 0.58 | 0.46 | 0.19 | -4.77 |
| MID | POC | sl_edge+4 | from_above | 1 | 1 | 768 | 1.29 | 0.63 | 0.17 | -0.86 |
| POC | IMB | sl_edge+4 | from_above | -1 | -1 | 195 | 1.66 | 0.20 | 0.14 | -2.07 |
| IMB | MID | sl8 | from_below | -1 | -1 | 126 | 0.51 | 0.23 | 0.13 | -6.61 |
| IMB | MID | sl_edge+4 | from_below | -1 | -1 | 126 | 0.70 | 0.48 | 0.12 | -6.63 |
| MID | LOW | sl_edge+4 | from_below | -1 | -1 | 567 | 1.85 | 0.47 | 0.11 | -9.09 |
