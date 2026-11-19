# Footprint "blocage" sur le NQ : bougies de 2 min (19 novembre 2026)

Dossier : `Backtests/nq_footprint/` (à côté de `pre_open_backtest/` et `nq_es_spread/`). Scripts `scripts/f01` à `f10`, code commun dans `lib/`.
Pré-inscription : `results/preregistration.json` (22:01, avant toute reconstruction). Sélection gelée à 22:18 (`selection.json`). Aucun amendement.
Calendrier : découverte 26/02/2024 → 25/08/2025 (376 jours), validation 26/08/2025 → 23/06/2026 (206 jours), hold-out 24/06 → 18/11/2026 **jamais ouvert**.
Coûts MNQ : 1 tick de glissement par ordre au marché ou stop (0,25 point), 1,50 $ de commission aller-retour (0,75 point). Un aller-retour coûte 1,0 à 1,25 point. PnL en points pour 1 MNQ (1 point = 2 $).

---

## 1. Le verdict

**Non. Le "blocage" (POC dans la mèche, value area sous le milieu) ne donne pas d'avantage après coûts. Rien ne bat le hasard.**

- Après le signal de base, le prix bouge en moyenne de −0,8 à +1,9 point dans le sens du trade (t ≤ 1,1), alors qu'un aller-retour coûte 1 à 1,25 point.
- Grille de **1 508 928 réglages** (8 672 signaux × 174 sorties), 771 304 évaluables : 2 399 ont t > 2, le hasard en donne 2 332 en médiane. **p = 0,47.**
- **Aucune des 16 cellules ne passe Benjamini-Hochberg** (meilleur p ajusté : 0,88). Deflated Sharpe du meilleur réglage : 0,000 (il faudrait 0,95).
- 80 % des réglages perdent. Le réglage médian perd 1,0 à 1,5 point par trade, soit à peu près les coûts.
- Validation (pour information) : 2 réglages sur 3 retombent à zéro. Le troisième (long à midi après au moins 3 imbalances vendeuses) tient en validation, mais il est **fragile** : il dépend de la méthode de reconstruction du footprint, et son taux de gain n'est pas meilleur que celui d'une marche au hasard (p = 0,21). Verdict pré-inscrit : À SURVEILLER, sans plus.

---

## 2. Reconstruire un footprint depuis des barres range

Les fichiers n'ont pas de volume par prix. Chaque barre NQ de 4 ticks a exactement 5 niveaux de prix, ~12 contrats, son volume bid et ask exact, et une clôture à un extrême (99,9998 %). J'ai réparti le volume de chaque barre sur ses 5 niveaux. Trois méthodes ont été comparées **sur l'ES**, où l'on a aussi des barres de 1 tick (presque le vrai footprint) :

| ES, découverte (317 jours, 60 493 bougies RTH) | M1 uniforme | **M2 chemin (choisie)** | M3 chemin + sens |
|---|---|---|---|
| POC exact (lignes de 1 tick) | 22 % | **25 %** | 20 % |
| POC à 1 tick près | 60 % | **63 %** | 55 % |
| POC sur la bonne ligne (lignes de 1 point) | 81 % | **80 %** | 76 % |
| Recouvrement de la value area 70 % (1 tick / 1 point) | 0,77 / 0,88 | **0,78 / 0,88** | 0,76 / 0,87 |
| Accord sur le signal de base (1 tick / 1 point) | 97 % / 99 % | **97 % / 99 %** | 96 % / 99 % |
| Signaux vrais retrouvés (1 tick / 1 point) | 28 % / 45 % | **30 % / 44 %** | 33 % / 42 % |
| Corrélation du delta de la bougie / de la value area / de la mèche | 0,97 / 0,89 / 0,59 | **0,97 / 0,89 / 0,58** | 0,97 / 0,85 / 0,69 |
| Corrélation du nombre d'imbalances (bougie) | 0,70-0,72 | **0,69-0,71** | 0,67-0,69 |
| Imbalances par bougie dans la mèche (reconstruit / vrai) | 0,03 / 0,25 | **0,02 / 0,25** | 0,12 / 0,25 |

La règle pré-inscrite (POC à 1 tick près) choisit M2.
- **C'est un pire cas.** Une bougie ES de 2 min contient ~10 barres de 4 ticks d'environ 450 contrats. Une bougie NQ en contient ~180 d'environ 12 contrats. Les erreurs se moyennent beaucoup mieux sur le NQ, mais on ne peut pas le mesurer directement.
- **Le delta de la bougie est presque exact.** Le POC et la value area sont bons à ±1 tick. **Les imbalances, surtout dans les mèches, sont mal reconstruites** : c'est la partie la moins fiable de toute l'étude.

Fichiers : `reconstruction_check.csv`, `reconstruction_choice.json`.

---

## 3. Le signal et ce qu'il fait (découverte)

**Signal de base** (ta définition) : POC dans la mèche basse, haut de la value area sous le milieu de la bougie, achat au marché à la barre suivante. Inverse pour un short.

| Fréquence (signaux par jour, 08:00-15:50) | Long | Short |
|---|---|---|
| Lignes de 1 tick, VA 70 %, sous le milieu (ta définition) | 4,1 | 5,3 |
| Lignes de 1 tick, VA 70 %, VA entièrement dans la mèche | 8,0 | 8,2 |
| Lignes de 1 tick, VA 50 %, sous 60 % de la bougie | 39 | 43 |
| Lignes de 1 point, VA 80 %, sous le milieu | 0,4 | 0,5 |

**Mouvement moyen après le signal**, de la clôture de la bougie à la clôture N bougies plus tard, dans le sens du trade (points, avant coûts) :

| Groupe | Signaux | N = 1 | N = 5 | N = 15 | N = 30 | t (N = 30) |
|---|---|---|---|---|---|---|
| Signal de base, long | 1 556 | −0,31 | −0,75 | +0,73 | +1,49 | 0,8 |
| Signal de base, short | 2 003 | −0,09 | −0,09 | +1,72 | +1,90 | 1,1 |
| Toutes les bougies 11:00-14:00, long (dérive) | 33 740 | +0,10 | +0,37 | +0,85 | +1,84 | 4,5 |
| Toutes les bougies 14:00-15:50, long (dérive) | 20 460 | −0,10 | −0,54 | −1,48 | −3,22 | −7,8 |

**Absorption contre exhaustion** (à l'intérieur du signal de base) :
- **Absorption** (agressivité contre le trade : delta de la bougie, delta de la mèche, imbalances dans la mèche) : rien de net. Par exemple, long avec delta de mèche ≤ −20 % : −1,8 point à N = 5, +8,5 à N = 30 sur 152 signaux (t 1,6). Ce n'est pas significatif, et ce n'est pas stable selon N.
- **Exhaustion** (peu de volume sur la ligne extrême) : avec des lignes de 1 tick, 97 % des signaux ont déjà une ligne extrême sous 2 % du volume. Ce filtre ne trie presque rien.
- **Confirmation** (agressivité dans le sens du trade) : pas mieux.

Une chose forte, mais qui ne vient pas du footprint : **la dérive par heure**. Dans la découverte, être long de 11:00 à 14:00 a payé (t 4,5), et de 14:00 à 15:50 a perdu (t −7,8). D'où la référence obligatoire : le footprint doit faire mieux qu'entrer à toutes les bougies de la même plage horaire.

Fichiers : `desc_signal_frequency.csv`, `desc_forward_moves.csv`.

---

## 4. La grille et le test du hasard (découverte)

**8 672 signaux** (par côté : géométrie 640, delta bougie 384, delta VA 384, absorption de mèche 384, exhaustion 288, imbalances 1 728, volume 288, forme 240). Chacun avec **174 sorties** :

| Famille de sorties | Détail | Part des réglages positifs | Médiane par trade |
|---|---|---|---|
| T1 TP/SL fixes | TP 5-50 pts × SL 5-30 pts | 14 % | −1,17 pt |
| T2 TP/SL en ATR | TP 0,5-5 × SL 0,5-3 ATR | 28 % | −1,19 pt |
| T10 T1 / T2 avec sortie à 30 min | | 13 % / 25 % | −1,16 / −1,24 pt |
| T3 stop sous la bougie + objectif en R | 1, 1,5, 2, 3, 5 R ou aucun | 20 % | −1,36 pt |
| T4 stop sous le POC + objectif en R | | 18 % | −1,19 pt |
| T5 / T6 trailing ATR / points | 0,5-3 ATR, 5-30 pts | 21 % / 9 % | −1,56 / −1,31 pt |
| T7 trailing sous la bougie précédente | | 13 % | −1,46 pt |
| T8 breakeven (bougie / ATR) | | 19 % / 21 % | −1,30 / −1,70 pt |
| T9 sortie au temps (1 à 30 bougies, fin de séance, ± stop 2 ATR) | | 28 % | −1,27 pt |

| Test | Réel | Hasard (médiane / 95e centile) | p |
|---|---|---|---|
| Réglages avec t > 2 | 2 399 | 2 332 / 4 453 | **0,47** |
| Meilleur t | 4,49 | 6,10 / 13,55 | 0,97 |
| Cellules qui passent BH | 0 sur 16 | | meilleur p ajusté 0,88 |
| Deflated Sharpe (meilleur t / réglage F retenu) | 0,000 / 0,011 | | il faut 0,95 |

**Pourquoi le hasard donne un meilleur t plus grand que le réel.** Les sorties "petit objectif, gros stop" (TP 0,5 ATR, SL 3 ATR) gagnent ~86 % du temps par simple géométrie, avec une perte rare mais énorme. Si un échantillon n'a pas encore vu sa grosse perte, son écart-type paraît minuscule et son t s'envole (jusqu'à 16,8 dans un tirage). Les meilleurs réglages réels sont exactement de ce type (asymétrie −3,4, kurtosis 16). Leur t n'est pas fiable. Le test du **nombre** de réglages avec t > 2 est plus solide, et il donne p = 0,47.

| Cellule (famille × côté) | Part positive | Meilleur t | p hasard |
|---|---|---|---|
| Géométrie long / short | 10 % / 19 % | 3,08 / 3,57 | 0,74 / 0,42 |
| Delta bougie long / short | 19 % / 27 % | 3,12 / 4,27 | 0,64 / 0,17 |
| Delta value area long / short | 18 % / 26 % | 3,73 / 3,13 | 0,38 / 0,77 |
| Absorption de mèche long / short | 15 % / 19 % | 3,03 / 3,81 | 0,51 / 0,21 |
| Exhaustion long / short | 10 % / 23 % | 3,31 / 3,33 | 0,52 / 0,47 |
| Imbalances long / short | 22 % / 28 % | 4,49 / 4,39 | 0,70 / 0,72 |
| Volume long / short | 22 % / 19 % | 2,56 / 2,30 | 0,93 / 0,92 |
| Forme long / short | 13 % / 24 % | 2,86 / 3,22 | 0,73 / 0,43 |

Fichiers : `discovery_cells.csv`, `discovery_by_family.csv`, `discovery_by_exit_family.csv`, `discovery_top_configs.csv`, `selection.json`.

---

## 5. Validation (pour information seulement)

Rien n'était officiel : les 3 meilleures cellules (t lissé) sont regardées pour information. Référence = même côté, même sortie, entrée à **chaque** bougie de la même plage horaire.

| Réglage gelé | Découverte | Validation | Max DD validation | Référence (validation) | Verdict |
|---|---|---|---|---|---|
| Short, 14:00-15:50, lignes 1 pt, VA 70 % dans la mèche, delta bougie ≥ +5 % (confirmation), TP 0,5 / SL 2 ATR, 30 min | 66 tr, +3,8 pts, t 2,6 | 38 tr, **+0,2 pt**, t 0,1 | −96 pts | −1,0 pt | REJETÉ |
| Long, 11:00-14:00, lignes 1 pt, VA 60 % sous le milieu, delta VA ≥ +5 % (confirmation), TP 0,5 / SL 3 ATR, 30 min | 79 tr, +5,4 pts, t 3,7 | 72 tr, **+0,3 pt**, t 0,1 | −281 pts | −1,2 pt | REJETÉ |
| **Long, 11:00-14:00, lignes 1 tick, VA 80 % dans la mèche, ≥ 3 imbalances vendeuses (ratio 300 %) dans la bougie, TP 0,5 / SL 3 ATR** | 63 tr, +6,6 pts, t 4,5 | 37 tr, **+9,3 pts**, t 3,0, gagne 92 % | −62 pts | −1,2 pt | **À SURVEILLER** |

**Pourquoi seulement "à surveiller"** (règle pré-inscrite : une sélection pour information ne peut pas être confirmée), et pourquoi je reste très prudent :
1. Sa cellule ne bat pas le hasard (p = 0,70). Elle a été choisie parmi ~106 000 réglages évaluables de sa cellule.
2. **Il dépend de la reconstruction du footprint**, et son filtre (les imbalances) est justement la partie la moins fiable. En découverte : M2 +6,6 pts, **M1 +1,3 pt, M3 −2,1 pts**. En validation : M1 +10,9, M3 +3,6.
3. Avec TP 0,5 ATR et SL 3 ATR, une marche au hasard gagne déjà 86 % du temps. Il gagne 92 % en validation : **p = 0,21** (binomial), donc pas mieux que le hasard. Le t de 3,0 est gonflé par l'asymétrie : 3 pertes de 43 à 50 points, 34 gains de 14 points en moyenne.
4. Il ne trade qu'une fois par semaine (0,18 trade par jour) : 37 trades, c'est très peu.

Le hold-out reste fermé : aucun réglage n'est CONFIRMÉ.

Fichiers : `validation.csv`, `validation_trades.csv`.

---

## 6. Robustesse (sur ces 3 réglages)

| Scénario | Long imbalances (découverte → validation) | Les deux autres en validation |
|---|---|---|
| Base | +6,6 → +9,3 pts | +0,2 / +0,3 |
| Délai 2, 3, 5 s | +5,5 à +7,3 → +9,3 | −1,1 à +1,1 |
| 2 ticks par ordre | +6,6 → +9,3 | −1,2 / +0,3 |
| Objectif rempli au toucher | +6,6 → +9,3 | identique |
| Coûts NQ mini | +7,2 → +9,9 | +0,7 / +0,9 |
| Reconstruction M1 | **+1,3** → +10,9 | +0,2 / −0,5 |
| Reconstruction M3 | **−2,1** → +3,6 | −0,0 / +0,8 |
| Par année (validation) | 2025 : 14 trades, tous gagnants ; 2026 : 23 trades, +9,1 (t 1,8) | |

Fichier : `robustness.csv`.

---

## 7. Contrôles

- **Recodage à la main** (`f10_independent_check.py`, sans `lib/` ni `pre_open/`, depuis les barres) du réglage "à surveiller" : **100 trades sur 100 identiques** (63 en découverte, 37 en validation), même PnL, même heure de sortie.
- Moteur de sorties : un TP 10 / SL 10 donne exactement +9,25 ou −11,00 points. Pour une sortie au temps, trade + trade miroir = −2,5 points (les coûts des deux), sur les 42 456 candidates.
- Moteur modifié (paramètre "objectif au toucher") : résultats de découverte identiques bit pour bit.
- Grille recalculée sur ton Mac pour 4 morceaux : 3 sont identiques au bit près à mon espace cloud. Le 4e ne diffère qu'au dernier chiffre des float32 (ordre des additions selon le processeur), avec les mêmes nombres de trades et le même test du hasard.

---

## 8. En pratique pour toi

- Ta définition exacte (lignes de 1 tick, VA 70 %, sous le milieu) se déclenche ~4 fois par jour en long et ~5 fois en short. Elle ne dit rien sur la suite : le prix ne va pas plus dans ton sens qu'au hasard.
- Le réglage "à surveiller", s'il était tradé : environ 1 trade par semaine, +9 points par trade en validation (+19 $ par MNQ), stop d'environ 45 à 50 points (~100 $ par MNQ). Avec 250 $ de risque, ça fait 2 MNQ : ~+37 $ par trade, ~7 $ par jour. Un seul stop efface environ 3 gains, soit presque un mois de trades.
- **Je ne le traderais pas.** Je le noterais, et je le revérifierais sur des données neuves (après le hold-out) ou sur un vrai footprint tick par tick, avant tout argent réel.

---

## 9. Ce que j'en retiens

1. **Le footprint reconstruit depuis des barres de 4 ticks est correct pour le POC, la value area et le delta, mais pas pour les imbalances.** Pour une stratégie fondée sur les imbalances, il faut des données tick par tick (ou des barres de 1 tick, comme on en a pour l'ES).
2. **Le "blocage" en lui-même n'apporte rien** : ni la géométrie, ni l'absorption, ni l'exhaustion, ni la confirmation ne battent le hasard.
3. **Les sorties "petit objectif, gros stop" fabriquent de beaux t** (86 % de gains par simple géométrie). Il faut toujours les comparer au taux de gain d'une marche au hasard, pas seulement à t > 2.
4. **La dérive par heure est forte** (midi haussier, fin d'après-midi baissière en découverte). Toute idée long à midi ou short l'après-midi doit battre cette dérive.

---

## 10. Fichiers et relance

| Script | Rôle |
|---|---|
| `f01_bars.py NQ ES_4R ES_1R` | Barres avec volume bid/ask, heure de New York |
| `f02_reconstruction_check.py` | Choix de la méthode sur l'ES |
| `f03_footprints.py [M1\|M3]` | Jours, bougies de 2 min, footprints, ATR |
| `f04_descriptive.py` | Partie descriptive (découverte) |
| `f05_outcomes.py disc\|val [delay= slip= method= all= touch=]` | Les 180 sorties pour chaque bougie candidate, normal et miroir |
| `f06_grid.py [début fin]` | Grille et test du hasard, par morceaux de 48 signaux |
| `f07_selection.py` | BH, Deflated Sharpe, sélection gelée (réécrit l'heure de gel) |
| `f08_validation.py` | Validation et référence |
| `f09_robustness.py` | Délais, 2 ticks, coûts NQ, toucher, autres reconstructions |
| `f10_independent_check.py` | Recodage à la main |
| `f11_window_check.py` | Ajouté après l'étude : le signal de base par plage horaire (section 11) |

Chaque script tient en moins de 3 minutes sur ta VM, sauf `f06` en entier : il faut le lancer par morceaux (`f06_grid.py 0 60`, puis `60 120`, puis `120 181`). Je l'ai lancé en entier dans mon espace cloud.

---

## 11. Ajout du 20/11 : "ça marche mieux entre 11h et 14h" ?

Affirmation d'un trader qui utilise la stratégie. Test non pré-inscrit, pour information (`f11_window_check.py`, `window_check.csv`). Signal de base (lignes de 1 tick, VA 70 %, sous le milieu), les 174 sorties, une position à la fois.

Gain médian par trade sur les 174 sorties (points, après coûts, heure de New York) :

| Plage | Long découverte | Long validation | Short découverte | Short validation |
|---|---|---|---|---|
| 08:00-09:30 | −1,42 | −0,81 | −1,61 | +0,04 |
| 09:30-11:00 | −1,65 | +0,08 | +0,05 | −1,97 |
| **11:00-14:00** | **−1,65** | **−0,15** | **−0,99** | **−0,69** |
| 14:00-15:50 | −0,77 | −3,24 | +0,04 | +0,18 |

- **11:00-14:00 n'est pas meilleur.** En long, c'est la pire plage en découverte : 1 % des sorties sont positives, et le signal fait moins bien qu'entrer à n'importe quelle bougie de la plage dans 81 % des sorties. En validation, 46 % des sorties sont positives, mais le gain médian reste négatif.
- **Aucune plage ne dépasse ~0 point par trade**, et le classement s'inverse d'une période à l'autre (long 14:00-15:50 : la meilleure plage long en découverte, la pire en validation). C'est le comportement du bruit.
- Nuance : avec des filtres en plus, c'est bien à 11:00-14:00 en long qu'on trouve le plus de réglages avec t > 2 (339 contre 60 à 110 pour les autres plages long, en découverte), et le seul réglage "à surveiller" (≥ 3 imbalances vendeuses) est dans cette plage. Ça peut expliquer l'impression du trader, mais ce réglage reste fragile (section 5).
- Si le trader parle en heure de Bruxelles (11h-14h = 5h-8h à New York), cette plage n'a pas été testée.
