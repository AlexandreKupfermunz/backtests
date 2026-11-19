# NQ 11:00-14:00 : beaucoup d'imbalances diagonales et un prix qui va vite (20 novembre 2026)

Dossier : `Backtests/nq_footprint/midday/` (scripts `m01` à `m08`, résultats dans `results/`).
Pré-inscription : `results/preregistration_midday.json` (21:49, avant tout résultat de trade). Sélection gelée à 21:51 (`selection.json`). Aucun amendement.
Heure : **New York**. 11h-14h à Bruxelles (5h-8h à New York) n'est pas testé.
Calendrier : découverte 26/02/2024 → 25/08/2025 (376 jours), validation 26/08/2025 → 23/06/2026 (201 jours), hold-out **jamais ouvert**.
Coûts MNQ : 1 tick par ordre au marché ou stop, 1,50 $ de commission aller-retour. PnL en points pour 1 MNQ (1 point = 2 $).

---

## 1. Le verdict

**Non. Beaucoup d'imbalances et un prix qui va vite, entre 11:00 et 14:00, ne donnent pas d'avantage après coûts.**

- **137 532 réglages** (876 signaux × 157 sorties). Seulement 36 ont un t > 2, alors que le hasard en donne 98 en médiane. **p = 0,88.**
- **Ton idée principale (continuation : imbalances acheteuses + prix qui monte → long, et l'inverse en short) ne fait pas mieux que le hasard** : 2 réglages avec t > 2 côté hausse (le hasard en donne 6), 0 côté baisse (le hasard en donne 1).
- Aucune des 8 cellules ne passe Benjamini-Hochberg (meilleur p ajusté : 0,93).
- 91 % des réglages perdent. Le réglage médian perd 1,19 point par trade, soit à peu près les coûts.
- Les 3 meilleurs réglages de découverte, regardés pour information, **perdent tous en validation** (de −0,4 à −12,2 points par trade). Verdict : REJETÉ.

---

## 2. Ce qui a été testé

**Événement "hausse"** sur une bougie de 2 min qui clôture entre 11:00 et 14:00 (l'événement "baisse" est le miroir) :

| Condition | Mesures | Seuils (fixés sur la découverte, sans regarder les trades) |
|---|---|---|
| Imbalances (footprint reconstruit) | imbalances acheteuses dans la bougie : lignes 1 tick ratio 300 %, ratio 400 %, lignes 1 point ratio 300 %, acheteuses moins vendeuses | 50 / 75 / 90 / 95 / 98 % des bougies (ex. 1, 3, 5, 8 imbalances) |
| Flux exact (sans reconstruction) | delta de la bougie / volume | 6 % à 21 % |
| Vitesse | corps / ATR ; mouvement des 6 dernières minutes / ATR ; nombre de barres range / moyenne des 20 bougies (activité) | 50 / 75 / 90 % |

- **Continuation** (hypothèse principale) : on trade dans le sens de l'événement. **Retournement** : on trade contre.
- 157 sorties : TP/SL fixes et en ATR (avec ou sans sortie à 30 min), stop sous la bougie ou sous le POC avec objectif en R, trailing sous la bougie, sorties au temps.
- Une position à la fois. Entrée au marché à la première barre après la clôture + 1 s, + 1 tick.

À quoi ressemble "beaucoup d'imbalances" ici : avec des lignes de 1 tick, 64 % des bougies n'ont aucune imbalance acheteuse. 5 % en ont au moins 5, 2 % au moins 8.

---

## 3. Le moteur de trades (important)

Ton Mac n'était plus joignable pendant l'étude. Les barres range n'étaient donc pas disponibles. J'ai simulé les trades sur la **grille de secondes** de l'étude spread : pour chaque seconde, l'ouverture de la première barre range qui commence à cette seconde ou après.

- Les entrées, les sorties au temps et le flat sont **exacts**.
- Les stops et les objectifs sont **approchés** : le prix à l'intérieur d'une barre (jusqu'à 4 ticks) n'est pas vu. J'ai ajouté le chemin entre deux secondes (le prix passe par tous les ticks intermédiaires) et la partie cachée d'une barre de 4 ticks.

**Contrôle** sur les 42 456 candidates de l'étude footprint, où l'on a les résultats exacts sur les barres :

| | Trades identiques | Écart moyen par trade |
|---|---|---|
| Sorties au temps pures | 100 % | 0 |
| Toutes les sorties | 94 % | +0,13 point (moteur un peu optimiste) |
| Familles gardées (TP/SL, bougie, POC, temps) | 94 à 99 % | +0,07 à +0,23 point |
| Familles retirées (trailing ATR et points, breakeven) | 43 à 96 % | +0,24 à +0,54 point |

Le moteur est donc **un peu optimiste**. Ça ne change pas le verdict : même avec ce petit coup de pouce, rien ne passe.

Fichiers : `engine_check_v2_d1.csv` (moteur retenu), `engine_check_v0.csv`, `engine_check_v1_d0.csv`, `engine_check_v2_d0.csv`.

---

## 4. Ce que fait le prix après l'événement (sans coûts)

Mouvement de la clôture de la bougie à la clôture N bougies plus tard, **dans le sens de l'événement** (points) :

| Groupe | Découverte N = 15 | Validation N = 15 |
|---|---|---|
| Toutes les bougies, sens hausse (la dérive) | +0,85 | +0,61 |
| ≥ 5 imbalances acheteuses | **+3,61** (t 2,4) | +0,26 (t 0,2) |
| ≥ 5 imbalances vendeuses | **−3,04** (t −2,3) | −0,92 (t −0,5) |
| ≥ 8 imbalances acheteuses + corps ≥ 0,98 ATR | +1,02 | +6,43 (t 1,5) |
| ≥ 8 imbalances vendeuses + corps ≥ 0,98 ATR | +0,44 | −7,23 (t −1,3) |

**Le piège :** en découverte, le prix monte après beaucoup d'imbalances acheteuses (+3,6 points), mais il monte **aussi** après beaucoup d'imbalances vendeuses (le −3,0 veut dire que le prix est allé contre la vente). Ce n'est donc pas l'imbalance qui prédit le sens. C'est la tendance haussière de la période, plus forte quand le marché est agité. En validation, il ne reste rien de net.

Fichier : `forward_moves.csv`.

---

## 5. La grille et le test du hasard (découverte)

Test principal par cellule : le nombre de réglages avec t > 2, comparé au hasard (trades miroirs, 2 000 tirages). C'est le test retenu après l'étude footprint, où le meilleur t était trompeur.

| Cellule | Réglages évaluables | t > 2 (réel) | t > 2 (hasard, médiane) | p | Part positive | Médiane par trade |
|---|---|---|---|---|---|---|
| Hausse, continuation, footprint | 25 120 | 2 | 6 | 0,72 | 12 % | −1,09 pt |
| Baisse, continuation, footprint | 25 120 | 0 | 1 | 1,00 | 4 % | −1,44 pt |
| Hausse, continuation, flux exact | 9 103 | 0 | 3 | 1,00 | 9 % | −1,15 pt |
| Baisse, continuation, flux exact | 8 949 | 5 | 2 | 0,38 | 8 % | −1,45 pt |
| Hausse, retournement, footprint | 25 120 | 8 | 6 | 0,46 | 6 % | −1,29 pt |
| Baisse, retournement, footprint | 25 120 | 4 | 1 | 0,37 | 13 % | −0,92 pt |
| Hausse, retournement, flux exact | 9 105 | 17 | 3 | 0,20 | 9 % | −1,30 pt |
| Baisse, retournement, flux exact | 8 949 | 0 | 1 | 1,00 | 9 % | −1,00 pt |

| Test global | Réel | Hasard (médiane / 95e centile) | p |
|---|---|---|---|
| Réglages avec t > 2 | 36 | 98 / 680 | **0,88** |
| Meilleur t | 4,18 | 3,36 / 4,54 | 0,10 |
| Cellules qui passent BH | 0 sur 8 | | meilleur p ajusté 0,93 |
| Deflated Sharpe du meilleur réglage | 0,79 | | il faut 0,95 |

Fichiers : `discovery_cells.csv`, `discovery_by_measure.csv`, `discovery_by_exit_family.csv`, `discovery_top_configs.csv`, `selection.json`.

---

## 6. Validation (pour information)

Aucune cellule officielle. Les 3 meilleures cellules (t lissé) sont regardées pour information. Référence = même côté, même sortie, entrée à chaque bougie de 11:00-14:00.

| Réglage gelé | Découverte | Validation | Référence (validation) | Verdict |
|---|---|---|---|---|
| Short après une bougie verte avec delta ≥ 21 % du volume et activité ≥ 1,04 (retournement), TP 10 / SL 30 pts | 97 tr, +5,1 pts, t 4,1, gagne 90 % | 56 tr, **−0,4 pt**, t −0,2, gagne 75 % (= marche au hasard) | −1,7 pt | REJETÉ |
| Short après une bougie rouge avec delta ≤ −21 % et activité ≥ 1,04 (continuation), TP 5 / SL 3 ATR | 94 tr, +11,8 pts, t 2,0 | 50 tr, **−12,2 pts**, t −1,2, max DD −921 pts | −3,2 pts | REJETÉ |
| Long après ≥ 6 imbalances vendeuses (lignes 1 pt) et une baisse ≥ 1,71 ATR en 6 min (retournement), stop sous la bougie, sans objectif | 274 tr, +5,7 pts, t 2,1 | 167 tr, **−1,9 pt**, t −0,7 | −0,3 pt | REJETÉ |

Le premier montre bien le piège des "petit objectif, gros stop" : 35 trades sur 35 gagnants en 2025 (découverte), puis 75 % de gains en validation, exactement le taux d'une marche au hasard avec TP 10 / SL 30.

Robustesse (délais 2 et 5 s, 2 ticks par ordre) : les trois restent négatifs en validation.

Le hold-out reste fermé.

Fichiers : `validation.csv`, `validation_trades.csv`, `robustness.csv`.

---

## 7. Contrôles

- **Recodage à la main** du meilleur réglage (`m08_independent_check.py`, sans `lib/` ni le code des signaux) : **153 trades sur 153 identiques** (97 en découverte, 56 en validation), même PnL, même heure de sortie.
- Moteur de secondes contre moteur sur barres : section 3.
- Pas encore fait : les méthodes de reconstruction M1 et M3 (les fichiers sont sur ton Mac).

---

## 8. Ce que j'en retiens

1. **Les imbalances ne prédisent pas le sens à 11:00-14:00.** Après beaucoup d'imbalances acheteuses comme vendeuses, le prix a surtout suivi la tendance de la période.
2. **La vitesse non plus.** Corps, mouvement sur 6 minutes, activité : aucune combinaison ne tient.
3. **Le flux exact (delta) ne fait pas mieux que le footprint reconstruit.** Donc le problème n'est pas seulement la reconstruction.
4. Ça confirme l'étude footprint : sur ces données, l'order flow d'une seule bougie de 2 min ne donne pas d'avantage après coûts.

---

## 9. Fichiers et relance

| Script | Rôle |
|---|---|
| `m01_engine_check.py 2 1` | Contrôle du moteur de secondes contre les barres (variante 2, delta 1) |
| `m02_features.py` | Mesures des bougies 11:00-14:00 et seuils figés |
| `m03_outcomes.py disc\|val [delay= slip=]` | Les 180 sorties pour chaque bougie, long et short, normal et miroir |
| `m04_grid.py` | Grille et test du hasard |
| `m05_selection.py` | BH, Deflated Sharpe, sélection gelée |
| `m06_validation.py` | Validation, référence, robustesse |
| `m07_forward_moves.py` | Mouvement après l'événement (sans coûts) |
| `m08_independent_check.py` | Recodage à la main |
| `m_signals.py`, `_mpaths.py` | Signaux et chemins |

Données nécessaires : `nq_footprint/data_cache/nq_candles.npz` et `nq_es_spread/data_cache/seconds_NQ.npz` + `minutes.npz`. Chaque script tourne en une minute environ (dans mon espace cloud).
