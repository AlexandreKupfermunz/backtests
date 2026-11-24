# « 3 à la suite » : piles d'imbalances en contrarian sur le NQ (25 novembre 2026)

Dossier : `Backtests/trois_a_la_suite/`. Scripts `scripts/s01` à `s04`, code commun dans `lib/`.
Footprints : ceux de `volume_gap` (NQ reconstruit depuis les barres de 4 ticks, lignes de 1 point comme ton graphique ; ES depuis des barres de 1 tick, presque le vrai footprint).
Pré-inscription : `results/preregistration.json` (00:40, avant tout PnL).
Calendrier : découverte 26/02/2024 → 25/08/2025, validation 26/08/2025 → 23/06/2026, hold-out jamais ouvert.
Coûts MNQ : 0,75 point de commission aller-retour, 1 tick de glissement sur les stops et les sorties au marché. Les entrées sont des ordres limites, remplis seulement si le prix traverse le niveau d'1 tick. PnL en points pour 1 micro.

---

## 1. Le verdict

**Non. Prendre une pile d'imbalances en contrarian au retour ne donne pas d'avantage, ni sur le NQ ni sur l'ES.**

- **Le réglage de ton prof** (1 min, 3 imbalances de suite à 400 %, niveau pas encore « touché », ordre valable 2 h) : **0 sortie positive sur 55** (5 entrées × 11 sorties), en découverte **et** en validation. Chaque trade perd entre −0,9 et −2,5 points, avec environ 12 à 16 trades par jour.
- **Même avant la commission, ça perd** : environ −0,5 point par trade. Le problème n'est donc pas seulement le coût.
- **Grille NQ** : 96 349 réglages évaluables. **2,2 % sont positifs.** Le réglage médian perd −1,26 point par trade.
- **Le sens inverse (la cassure) fait mieux dans 84 % des réglages** NQ et 87 % des réglages ES. Il perd quand même, mais moins. Le prix a donc plutôt tendance à **traverser** la pile qu'à rebondir dessus.
- **Une cellule NQ passe le test du hasard, tout juste** (bougies de 5 min, entrée 1 point **après** la pile : p ajusté = 0,100 pour un seuil de 0,10). Son meilleur réglage passe de +6,1 points par trade (t 3,0) en découverte à **+1,95 (t 0,85)** en validation : **REJETÉ** selon la règle pré-inscrite (il fallait t > 2). Les 2 autres réglages retenus s'effondrent (−5,3 et −5,8 points).
- **ES (vrai footprint)** : 1,5 % de réglages positifs, aucune cellule ne passe, p = 0,78. Rien.

---

## 2. Ce qui a été codé

| Élément | Règle |
|---|---|
| Imbalance | diagonale, sur des lignes de 1 point (NQ). Vente : bid ≥ x × ask de la ligne au-dessus. Achat : ask ≥ x × bid de la ligne en dessous. Volume ≥ 5. **x = 300, 400, 500 %** |
| Pile | au moins **2, 3 ou 4** lignes de suite avec le même type d'imbalance, dans une bougie de **1, 2, 3 ou 5 min** (08:00-15:30, New York) |
| Sens | pile vendeuse : on **vend** quand le prix remonte dessus. Pile acheteuse : on **achète** quand il redescend dessus |
| « Le prix revient » | le niveau est armé quand le prix s'est éloigné de plus de 2 points du bord proche de la pile |
| « Pas encore de réaction » (ta règle) | zone d'approche = à moins de D = 1 ou 2 points du bord proche. **react** : le prix y entre sans remplir l'ordre puis repart de 3 points, donc le niveau est mort. **dwell** : le prix y reste 60 s sans remplir, donc mort. 5 modes : aucun, react D1, react D2, react + dwell D1, react + dwell D2 |
| « Volatilité pas trop grande » | au remplissage : (a) points parcourus dans les 3 min avant, (b) ATR de 1 min / sa médiane des 20 derniers jours. Filtres : aucun, ≤ médiane, ≤ 33e centile (pour (a) : 9,5 et 6 points sur le NQ) |
| Ordre limite (5 niveaux) | **front** (1 point avant la pile), **near** (bord proche), **mid** (milieu), **far** (bord loin), **beyond** (1 point après la pile). Valable 30 ou 120 min |
| Sorties (11) | stop au-delà de la pile + marge, TP 1 / 1,5 / 2 / 3 R, et 2 R avec sortie à 30 min ; fixes TP/SL 5/5, 10/5, 10/10, 20/10, 20/20, 40/20 points |

Au total : 99 000 réglages par marché. Images de trades du réglage du prof : `results/examples/` (pile encadrée en bleu, triangle = remplissage).

Ta règle d'invalidation retire 28 % (D = 1 point) à 41 % (D = 2 points) des retours. La règle « le prix reste 1 minute juste en dessous » ne change presque rien en plus : quand le prix reste aussi près, il finit en général par remplir l'ordre.

---

## 3. Le réglage du prof (NQ, une position à la fois)

1 min, 400 %, au moins 3 imbalances, react + dwell D1, ordre valable 120 min.

| Entrée | Découverte : pire / médiane / meilleure sortie (points par trade) | Validation |
|---|---|---|
| front (1 pt avant) | −1,91 / −1,22 / −1,08 | −2,45 / −1,34 / −1,28 |
| near (bord proche) | −2,00 / −1,22 / −1,05 | −2,31 / −1,24 / −1,18 |
| mid | −1,26 / −1,18 / −1,07 | −2,25 / −1,36 / −1,18 |
| far (bord loin) | −1,29 / −1,23 / −0,89 | −1,91 / −1,50 / −1,30 |
| beyond (1 pt après) | −1,31 / −1,21 / −1,02 | −1,90 / −1,40 / −1,32 |

- Avec le filtre de volatilité (ATR ≤ médiane), c'est pareil ou pire : −0,9 à −3,4 points par trade.
- Taux de gain médian : 32 %. Environ 12 trades par jour en découverte, 16 en validation.
- Le trade inverse (cassure) perd aussi, environ −0,7 à −0,9 point. Il n'y a d'avantage ni dans un sens ni dans l'autre.

Fichiers : `NQ_prof_reference.csv`, `ES_prof_reference.csv`.

---

## 4. La grille et le test du hasard (découverte)

| | NQ (reconstruit) | ES (vrai footprint) |
|---|---|---|
| Réglages évaluables (≥ 30 trades) | 96 349 | 73 271 |
| Part des réglages positifs | 2,2 % | 1,5 % |
| Réglage médian (points par trade) | −1,26 | −0,76 |
| Médiane avant commission | −0,51 | −0,46 |
| Le trade inverse fait mieux | 84 % des réglages | 87 % |
| Réglages avec t > 2 : réel / hasard (médiane) | 60 / 15 (p = 0,15) | 1 / 12 (p = 0,78) |
| Meilleur t : réel / hasard (médiane) | 4,5 / 2,6 (p = 0,02) | 2,1 / 2,5 (p = 0,71) |
| Cellules qui passent BH (sur 20) | 1, tout juste (p ajusté 0,100) | 0 |

**Est-ce que les filtres de ton prof servent à quelque chose ?** PnL médian par trade (NQ, découverte) selon chaque option, toutes les autres confondues :

| Filtre | Options | Médiane |
|---|---|---|
| Nombre d'imbalances | 2 / 3 / 4 | −1,26 / −1,25 / −1,29 |
| Invalidation | aucune / react D1 / react D2 / + dwell D1 / + dwell D2 | −1,25 / −1,26 / −1,27 / −1,26 / −1,27 |
| Volatilité | aucune / approche ≤ médiane / ≤ 33 % / ATR ≤ médiane / ≤ 33 % | −1,27 / −1,26 / −1,27 / −1,27 / −1,25 |

**Rien ne bouge de plus de 0,04 point.** Ni 3 imbalances au lieu de 2, ni « le niveau n'a pas encore réagi », ni « marché calme » ne changent le résultat.

---

## 5. Validation (pour information)

| Marché | Réglage gelé | Découverte | Validation | Verdict |
|---|---|---|---|---|
| NQ | 5 min, 500 %, ≥ 3, pas d'invalidation, 120 min, **beyond**, approche ≤ 33e centile (≤ 6 pts en 3 min), TP/SL 20/20 | 86 tr, +6,09, t 2,98 | 75 tr, **+1,95**, t 0,85 | REJETÉ |
| NQ | 1 min, 400 %, ≥ 4, react + dwell D2, mid, ATR ≤ 33 %, TP 40 / SL 20 | 161 tr, +4,84, t 2,09 | 133 tr, **−5,32** | REJETÉ |
| NQ | 5 min, 500 %, ≥ 3, 30 min, mid, approche ≤ 33 %, TP 20 / SL 10 | 93 tr, +3,31, t 2,10 | 69 tr, **−5,75** | REJETÉ |
| ES | 3 réglages | +0,7 à +0,9 | −4,5 à +0,05 (7 à 14 trades) | REJETÉS |

Le premier réglage NQ est le seul qui reste positif. Il vient de la seule cellule qui passe BH, et seulement à la limite. Mais il ne garde que des retours **lents** (moins de 6 points parcourus en 3 minutes), et il entre **après** la pile (le prix l'a déjà traversée d'1 point). Ce n'est donc plus vraiment le « 3 à la suite » de ton prof. Avec 75 trades et t = 0,85 en validation, on ne peut pas le distinguer du hasard. À noter, pas plus.

Sur l'ES, la validation ne compte que 97 jours (il manque des données ES dans cette période) : les échantillons sont trop petits pour dire quoi que ce soit.

---

## 6. Pourquoi ça ne marche pas

1. **Sélection adverse.** Un ordre limite sur la pile n'est rempli que quand le prix la traverse. Les retours qui rebondissent juste avant ne te remplissent pas (et ta règle les élimine ensuite). Ceux qui te remplissent sont ceux qui continuent. Avant commission, on perd déjà environ 0,5 point par trade. C'est la même chose que dans `nq_imbalance` (section 7, ordres limites).
2. **Les piles ne tiennent pas comme support/résistance.** Le trade inverse (cassure) fait mieux dans plus de 80 % des réglages, sur le NQ comme sur l'ES. Il ne gagne pas non plus, mais si les piles avaient un effet, ce serait plutôt dans ce sens.
3. **Ce n'est pas un problème de reconstruction.** L'ES, où les imbalances sont vraies, donne le même résultat, et même un peu plus net.

---

## 7. Limites

- NQ : footprint reconstruit. POC et volumes sont bons, les imbalances moins (voir `nq_footprint`). L'ES sert de contrôle, et il est d'accord.
- Une pile vit au plus 120 minutes. Une pile de la veille, ou plus vieille, n'est pas testée.
- Le prof regarde peut-être d'autres choses en plus (tendance, contexte, niveau clé). Ici, on teste la règle seule, telle que tu l'as décrite.

---

## 8. Relance

```
# il faut d'abord les footprints de volume_gap
cd volume_gap/scripts && python v01_candles.py NQ ES
cd ../../trois_a_la_suite/scripts
python s01_outcomes.py NQ      # piles + toutes les sorties (≈ 2 min)
python s01_outcomes.py ES
python s02_discovery.py NQ 200 # grille + test du hasard (≈ 10 min ; en morceaux sur ta VM si besoin)
python s02_discovery.py ES 200
python s03_validation.py NQ ES # réglage du prof + sélection gelée + validation
python s04_plot.py NQ 8        # images de trades du réglage du prof
```
Paquets : numpy, pandas, pyarrow, numba, scipy, matplotlib.
