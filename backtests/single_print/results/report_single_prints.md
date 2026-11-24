# Single prints NQ : résultats

Coûts inclus : 1 tick sur les stops et sorties au marché, 0 sur les limites touchées, commission 4.40 $ (= 0.88 tick). Résultats en **ticks nets par trade**.
Placebo = mêmes SP décalées de 40 à 160 ticks au hasard (2 copies). Si les SP ont un effet, le réel doit battre le placebo.

## 0. Vue d'ensemble

- 576 single prints, taille médiane 74 ticks, 0.81 par séance
- 52299 fills réels (découverte : 37337, validation : 14962)
- 57 % des fills arrivent après au moins une touche sans fill sur ce niveau

## A. Par niveau et par sens (découverte)

from_above = le prix descend sur le niveau -> long ; from_below = il monte -> short.

| level | approach | n_real | mean_real | win_real | t_real | mean_placebo | real_minus_placebo |
|---|---|---|---|---|---|---|---|
| HIGH | from_above | 3777 | -2.96 | 0.45 | -9.08 | -2.95 | -0.01 |
| HIGH | from_below | 3690 | -2.99 | 0.45 | -9.59 | -2.89 | -0.10 |
| IMB | from_above | 3792 | -3.05 | 0.45 | -9.52 | -3.02 | -0.03 |
| IMB | from_below | 3682 | -2.89 | 0.45 | -9.46 | -3.04 | 0.14 |
| LOW | from_above | 3808 | -3.20 | 0.44 | -10.67 | -3.07 | -0.13 |
| LOW | from_below | 3658 | -3.31 | 0.44 | -10.49 | -2.89 | -0.42 |
| MID | from_above | 3829 | -3.06 | 0.45 | -10.10 | -3.00 | -0.07 |
| MID | from_below | 3652 | -2.94 | 0.45 | -10.11 | -3.15 | 0.21 |
| POC | from_above | 3757 | -3.19 | 0.45 | -9.59 | -2.95 | -0.24 |
| POC | from_below | 3692 | -3.03 | 0.45 | -9.57 | -2.86 | -0.18 |

| level | approach | n_real | mean_real | win_real | t_real | mean_placebo | real_minus_placebo |
|---|---|---|---|---|---|---|---|
| HIGH | from_above | 3777 | -6.06 | 0.46 | -4.09 | -3.52 | -2.54 |
| HIGH | from_below | 3690 | -0.85 | 0.50 | -0.60 | -3.83 | 2.98 |
| IMB | from_above | 3792 | -5.95 | 0.46 | -3.59 | -4.04 | -1.91 |
| IMB | from_below | 3682 | -2.97 | 0.49 | -1.81 | -2.75 | -0.22 |
| LOW | from_above | 3808 | -4.07 | 0.48 | -2.57 | -3.16 | -0.91 |
| LOW | from_below | 3658 | -1.78 | 0.50 | -1.15 | -1.56 | -0.22 |
| MID | from_above | 3829 | -4.64 | 0.47 | -2.83 | -5.68 | 1.03 |
| MID | from_below | 3652 | -3.38 | 0.48 | -2.18 | -3.39 | 0.01 |
| POC | from_above | 3757 | -6.82 | 0.45 | -4.34 | -3.94 | -2.88 |
| POC | from_below | 3692 | -2.51 | 0.49 | -1.65 | -2.22 | -0.29 |

## B. Avec la direction de la SP (TP30/SL30, découverte)

| level | approach | dir_label | n_real | mean_real | win_real | t_real | mean_placebo | real_minus_placebo |
|---|---|---|---|---|---|---|---|---|
| HIGH | from_above | SP baissière | 1540 | -2.73 | 0.48 | -2.93 | -1.78 | -0.95 |
| HIGH | from_above | SP haussière | 2237 | -4.04 | 0.46 | -5.20 | -3.07 | -0.97 |
| HIGH | from_below | SP baissière | 1613 | -3.48 | 0.47 | -3.80 | -3.13 | -0.34 |
| HIGH | from_below | SP haussière | 2077 | -3.10 | 0.47 | -3.50 | -2.91 | -0.18 |
| IMB | from_above | SP baissière | 1579 | -2.64 | 0.48 | -2.73 | -3.60 | 0.97 |
| IMB | from_above | SP haussière | 2213 | -4.26 | 0.45 | -4.82 | -3.19 | -1.08 |
| IMB | from_below | SP baissière | 1672 | -3.64 | 0.46 | -3.87 | -3.05 | -0.59 |
| IMB | from_below | SP haussière | 2010 | -3.05 | 0.47 | -3.34 | -2.00 | -1.05 |
| LOW | from_above | SP baissière | 1624 | -2.77 | 0.48 | -2.75 | -3.63 | 0.86 |
| LOW | from_above | SP haussière | 2184 | -3.70 | 0.46 | -4.71 | -2.87 | -0.83 |
| LOW | from_below | SP baissière | 1680 | -4.72 | 0.45 | -4.79 | -3.17 | -1.55 |
| LOW | from_below | SP haussière | 1978 | -2.00 | 0.49 | -2.37 | -2.29 | 0.30 |
| MID | from_above | SP baissière | 1561 | -3.49 | 0.47 | -3.70 | -3.17 | -0.32 |
| MID | from_above | SP haussière | 2268 | -4.30 | 0.45 | -4.91 | -3.57 | -0.73 |
| MID | from_below | SP baissière | 1677 | -4.24 | 0.45 | -4.86 | -3.32 | -0.92 |
| MID | from_below | SP haussière | 1975 | -2.66 | 0.48 | -3.11 | -2.06 | -0.60 |
| POC | from_above | SP baissière | 1557 | -3.71 | 0.46 | -4.17 | -2.83 | -0.88 |
| POC | from_above | SP haussière | 2200 | -3.99 | 0.46 | -4.95 | -3.25 | -0.74 |
| POC | from_below | SP baissière | 1680 | -3.52 | 0.46 | -3.60 | -2.71 | -0.81 |
| POC | from_below | SP haussière | 2012 | -2.62 | 0.48 | -3.02 | -3.01 | 0.39 |

## D. Mémoire : âge de la SP en séances (tous niveaux, découverte)

Si une vieille SP ne dit plus rien, real_minus_placebo doit tendre vers 0 avec l'âge.

| age_bin | n_real | mean_real | win_real | t_real | mean_placebo | real_minus_placebo |
|---|---|---|---|---|---|---|
| 1 | 2667 | -2.19 | 0.49 | -3.16 | -2.82 | 0.63 |
| 2-3 | 3324 | -4.37 | 0.45 | -5.25 | -2.13 | -2.24 |
| 4-7 | 4612 | -2.76 | 0.48 | -4.28 | -2.91 | 0.14 |
| 8-15 | 7007 | -3.66 | 0.46 | -7.29 | -2.57 | -1.09 |
| 16-30 | 9757 | -3.13 | 0.47 | -5.72 | -3.45 | 0.32 |
| 31+ | 9970 | -3.97 | 0.46 | -6.79 | -2.98 | -0.99 |

### Numéro du trade sur ce niveau (TP30/SL30)

| fill_bin | n_real | mean_real | win_real | t_real | mean_placebo | real_minus_placebo |
|---|---|---|---|---|---|---|
| 1er trade | 1618 | -3.03 | 0.47 | -2.69 | -0.85 | -2.17 |
| 2e | 1616 | -2.50 | 0.48 | -2.42 | -3.50 | 1.00 |
| 3e+ | 34103 | -3.52 | 0.46 | -10.70 | -3.00 | -0.52 |

### La zone a déjà été traversée entièrement avant le trade ? (TP30/SL30)

| traversed | n_real | mean_real | win_real | t_real | mean_placebo | real_minus_placebo |
|---|---|---|---|---|---|---|
| 0 | 3290 | -3.25 | 0.47 | -4.77 | -2.89 | -0.36 |
| 1 | 34047 | -3.47 | 0.47 | -10.70 | -2.93 | -0.54 |

## E. Taille de la SP (TP30/SL30)

| size_bin | n_real | mean_real | win_real | t_real | mean_placebo | real_minus_placebo |
|---|---|---|---|---|---|---|
| 4-8 | 2208 | -4.56 | 0.45 | -3.30 | -2.88 | -1.68 |
| 9-16 | 2508 | -3.28 | 0.47 | -2.92 | -1.61 | -1.66 |
| 17-32 | 7660 | -2.98 | 0.47 | -4.99 | -3.07 | 0.09 |
| 33-64 | 5843 | -4.07 | 0.46 | -6.70 | -3.49 | -0.57 |
| 65-128 | 7766 | -3.43 | 0.47 | -7.21 | -2.50 | -0.93 |
| 129+ | 11352 | -3.29 | 0.47 | -8.65 | -3.12 | -0.17 |

### Taille / ATR journalier (quartiles)

| size_atr_bin | n_real | mean_real | win_real | t_real | mean_placebo | real_minus_placebo |
|---|---|---|---|---|---|---|
| Q1 petite | 8030 | -3.57 | 0.46 | -5.44 | -2.84 | -0.73 |
| Q2 | 10211 | -3.76 | 0.46 | -7.28 | -3.01 | -0.75 |
| Q3 | 9812 | -3.13 | 0.47 | -7.16 | -2.85 | -0.28 |
| Q4 grande | 9269 | -3.36 | 0.47 | -8.31 | -3.00 | -0.36 |

### Heure d'entrée (New York)

| hour_ny | n_real | mean_real | win_real | t_real | mean_placebo | real_minus_placebo |
|---|---|---|---|---|---|---|
| 0 | 579 | -4.49 | 0.45 | -2.53 | -6.20 | 1.72 |
| 1 | 708 | -2.07 | 0.49 | -0.89 | -1.42 | -0.65 |
| 2 | 995 | -1.84 | 0.49 | -1.21 | -2.23 | 0.39 |
| 3 | 1767 | -4.47 | 0.45 | -4.07 | -5.35 | 0.88 |
| 4 | 1154 | -2.01 | 0.49 | -1.55 | -3.55 | 1.54 |
| 5 | 779 | -1.81 | 0.49 | -0.89 | -4.85 | 3.04 |
| 6 | 628 | -1.38 | 0.50 | -0.76 | -0.57 | -0.81 |
| 7 | 726 | -1.63 | 0.50 | -0.93 | -2.65 | 1.01 |
| 8 | 2620 | -5.01 | 0.44 | -3.46 | -3.37 | -1.64 |
| 9 | 3998 | -2.13 | 0.49 | -3.04 | -2.74 | 0.61 |
| 10 | 4891 | -3.21 | 0.47 | -4.57 | -2.44 | -0.77 |
| 11 | 1940 | -2.89 | 0.48 | -2.12 | -1.65 | -1.24 |
| 12 | 1326 | -2.76 | 0.48 | -2.25 | -0.86 | -1.90 |
| 13 | 1381 | -4.18 | 0.45 | -2.62 | -2.38 | -1.80 |
| 14 | 1588 | -3.68 | 0.46 | -3.08 | -3.02 | -0.67 |
| 15 | 1368 | -4.55 | 0.45 | -3.09 | -3.44 | -1.10 |
| 16 | 604 | -2.82 | 0.47 | -1.50 | -2.96 | 0.15 |
| 18 | 5097 | -3.41 | 0.47 | -4.75 | -2.99 | -0.41 |
| 19 | 1502 | -5.64 | 0.43 | -2.88 | -4.87 | -0.78 |
| 20 | 1851 | -4.82 | 0.44 | -3.67 | -3.39 | -1.43 |
| 21 | 764 | -2.66 | 0.48 | -1.61 | -0.87 | -1.79 |
| 22 | 595 | -7.17 | 0.41 | -2.68 | -3.52 | -3.65 |
| 23 | 476 | -4.33 | 0.45 | -1.99 | -2.49 | -1.83 |

## C. Grille de sorties (découverte)

- 4830 réglages (cellule niveau x sens, sortie).
- Réglages avec t > 2 : **réel 0**, **placebo 0**. S'ils sont proches, ce qu'on trouve vient du hasard de la recherche, pas des SP.

Les 20 meilleurs (au moins 100 trades) :

| cell | exit | n | mean | win | t | blocks_pos | mean_placebo | t_placebo |
|---|---|---|---|---|---|---|---|---|
| IMB|from_below | trail_atr5_sl1.0_tr2.0_act2.0_tp0 | 3682 | 12.62 | 0.36 | 1.75 | 4.00 | 5.65 | 0.87 |
| HIGH|from_below | trail_size_sl0.5_tr0.25_act0.25_tp0 | 3690 | 3.26 | 0.53 | 1.51 | 3.00 | -0.28 | -0.16 |
| LOW|from_below | atr5_tp2.0_sl1.0_120m | 3658 | 11.30 | 0.36 | 1.39 | 4.00 | 9.00 | 1.08 |
| MID|from_below | atr5_tp2.0_sl1.0_end | 3652 | 18.43 | 0.35 | 1.37 | 4.00 | 2.85 | 0.21 |
| HIGH|from_below | trail_size_sl0.5_tr0.5_act0.5_tp0 | 3690 | 4.37 | 0.44 | 1.37 | 4.00 | 2.56 | 0.86 |
| MID|from_below | trail_atr5_sl1.0_tr2.0_act2.0_tp0 | 3652 | 10.48 | 0.35 | 1.35 | 4.00 | 5.90 | 0.89 |
| POC|from_below | trail_atr5_sl1.0_tr2.0_act2.0_tp0 | 3692 | 9.04 | 0.36 | 1.32 | 4.00 | 6.87 | 0.99 |
| IMB|from_below | trail_atr5_sl2.0_tr2.0_act2.0_tp0 | 3682 | 14.33 | 0.51 | 1.30 | 4.00 | 8.55 | 0.86 |
| LOW|from_below | atr5_tp5.0_sl1.0_120m | 3658 | 11.20 | 0.26 | 1.20 | 3.00 | 8.60 | 0.92 |
| IMB|from_below | atr5_tp5.0_sl1.0_120m | 3682 | 10.55 | 0.26 | 1.20 | 4.00 | 3.18 | 0.39 |
| IMB|from_below | atr5_tp2.0_sl1.0_120m | 3682 | 9.10 | 0.36 | 1.19 | 4.00 | 3.86 | 0.53 |
| IMB|from_below | trail_atr5_sl1.0_tr1.0_act1.0_tp0 | 3682 | 4.89 | 0.50 | 1.17 | 3.00 | 0.93 | 0.25 |
| POC|from_above | size_tp2.0_sl0.5_end | 3757 | 6.67 | 0.19 | 1.16 | 2.00 | 2.46 | 0.49 |
| MID|from_below | atr5_tp2.0_sl1.0_120m | 3652 | 9.05 | 0.36 | 1.12 | 4.00 | 2.35 | 0.31 |
| LOW|from_below | trail_atr5_sl1.0_tr2.0_act2.0_tp0 | 3658 | 7.37 | 0.35 | 1.10 | 4.00 | 10.46 | 1.47 |
| MID|from_below | atr5_tp3.0_sl1.0_end | 3652 | 15.51 | 0.25 | 1.10 | 3.00 | 4.10 | 0.27 |
| IMB|from_below | atr5_tp3.0_sl1.0_120m | 3682 | 9.13 | 0.30 | 1.10 | 4.00 | 4.35 | 0.57 |
| IMB|from_below | atr5_tp5.0_sl2.0_120m | 3682 | 14.58 | 0.39 | 1.09 | 4.00 | 8.03 | 0.64 |
| LOW|from_below | atr5_tp5.0_sl2.0_120m | 3658 | 14.20 | 0.39 | 1.09 | 4.00 | 7.96 | 0.62 |
| LOW|from_below | atr5_tp2.0_sl2.0_120m | 3658 | 11.89 | 0.51 | 1.07 | 3.00 | 5.76 | 0.54 |

## Sélection et validation

Règle (écrite avant) : {"min_trades": 200, "min_t": 2.5, "min_blocks_positive": 3, "must_beat_placebo": true, "max_selected": 10}

**Aucun réglage ne passe la règle.** Rien à valider.

## F. Niveau vers niveau (découverte)

Ton exemple : SP baissière (sp_dir = -1), le prix monte dedans (from_below), POC au-dessus du MID (poc_vs_mid = 1), short au POC, objectif le MID.

| entry | target | sl | approach | sp_dir | poc_vs_mid | n | mean | win | t | mean_placebo |
|---|---|---|---|---|---|---|---|---|---|---|
| POC | MID | sl8 | from_below | -1 | 1 | 650 | -2.75 | 0.28 | -3.63 | -2.34 |
| POC | MID | sl16 | from_below | -1 | 1 | 650 | -2.87 | 0.42 | -2.47 | -2.30 |
| POC | MID | sl30 | from_below | -1 | 1 | 650 | -2.81 | 0.57 | -1.91 | -1.74 |
| POC | MID | sl_edge+4 | from_below | -1 | 1 | 650 | -0.82 | 0.49 | -0.38 | -1.72 |

Toutes les combinaisons avec au moins 100 trades, triées par t :

| entry | target | sl | approach | sp_dir | poc_vs_mid | n | mean | win | t | mean_placebo |
|---|---|---|---|---|---|---|---|---|---|---|
| IMB | POC | sl_edge+4 | from_below | -1 | -1 | 465 | 7.72 | 0.40 | 1.46 | -5.34 |
| MID | IMB | sl_edge+4 | from_below | -1 | 1 | 362 | 3.86 | 0.73 | 1.23 | 4.93 |
| MID | IMB | sl_edge+4 | from_above | 1 | 1 | 622 | 6.92 | 0.63 | 1.07 | 1.38 |
| MID | IMB | sl_edge+4 | from_below | -1 | -1 | 475 | 8.29 | 0.66 | 0.96 | 10.45 |
| MID | HIGH | sl_edge+4 | from_above | -1 | 1 | 685 | 8.78 | 0.50 | 0.95 | -2.31 |
| LOW | HIGH | sl8 | from_above | -1 | -1 | 836 | 1.87 | 0.14 | 0.87 | -1.35 |
| MID | IMB | sl_edge+4 | from_above | -1 | -1 | 229 | 12.75 | 0.58 | 0.78 | -1.51 |
| LOW | HIGH | sl16 | from_above | -1 | -1 | 836 | 1.53 | 0.22 | 0.54 | 0.17 |
| LOW | HIGH | sl30 | from_above | -1 | -1 | 836 | 2.33 | 0.30 | 0.52 | -0.25 |
| IMB | LOW | sl_edge+4 | from_below | -1 | 1 | 682 | 2.45 | 0.45 | 0.50 | -2.68 |
| MID | IMB | sl8 | from_above | -1 | -1 | 229 | 2.80 | 0.20 | 0.36 | -4.42 |
| POC | IMB | sl_edge+4 | from_above | -1 | 1 | 119 | 1.61 | 0.75 | 0.35 | -8.38 |
| MID | IMB | sl16 | from_above | -1 | -1 | 229 | 2.74 | 0.31 | 0.34 | -4.24 |
| LOW | MID | sl30 | from_above | -1 | -1 | 785 | 1.38 | 0.38 | 0.34 | -0.02 |
| IMB | POC | sl16 | from_below | -1 | -1 | 465 | 1.25 | 0.31 | 0.32 | -2.18 |
| MID | IMB | sl30 | from_above | -1 | -1 | 229 | 2.24 | 0.45 | 0.27 | -7.00 |
| IMB | POC | sl30 | from_below | -1 | -1 | 465 | 1.07 | 0.43 | 0.24 | -3.37 |
| MID | HIGH | sl_edge+4 | from_above | -1 | -1 | 751 | 1.95 | 0.52 | 0.23 | -7.39 |
| IMB | POC | sl8 | from_below | -1 | -1 | 465 | 0.75 | 0.19 | 0.22 | -2.47 |
| MID | HIGH | sl30 | from_above | -1 | -1 | 751 | 0.64 | 0.39 | 0.17 | -6.07 |
| IMB | LOW | sl30 | from_below | -1 | -1 | 811 | 0.45 | 0.45 | 0.13 | -3.96 |
| LOW | MID | sl8 | from_above | -1 | -1 | 785 | 0.17 | 0.18 | 0.11 | -1.02 |
| MID | LOW | sl_edge+4 | from_below | -1 | -1 | 832 | -0.05 | 0.49 | -0.00 | -4.69 |
| LOW | HIGH | sl30 | from_above | -1 | 1 | 752 | -0.01 | 0.34 | -0.00 | -3.97 |
| MID | HIGH | sl16 | from_above | -1 | -1 | 751 | -0.11 | 0.26 | -0.03 | -4.02 |
