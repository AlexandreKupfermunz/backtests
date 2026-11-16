# NQ / ES : un marché aide-t-il à trader l'autre ? (19 novembre 2026)

Séance de New York, box 09:00-09:30. Un seul contrat micro trade (MNQ ou MES), le signal peut venir de l'autre marché.
Coûts : 1 tick de slippage par ordre au marché, 1,50 $ aller-retour par micro. Pré-inscription : `preregistration.json`.
Découverte : 26 février 2024 → 25 août 2025 (376 jours communs). Validation : 26 août 2025 → 23 juin 2026 (202 jours). Hold-out (24 juin 2026 →) : jamais ouvert.

---

## 1. Le verdict

**Non. Aucune des 12 480 stratégies croisées, ni des 28 224 de l'étude "meneur" (section 7), ne fait mieux que le hasard.**
- Test du hasard global : 72 réglages ont t > 2, le hasard en donne 42 en médiane (93 au 95e centile). **p = 0,13.**
- Meilleur t trouvé : 2,73. Le hasard donne 2,94 en médiane. **p = 0,77.** Le meilleur résultat est plus faible que ce que donne une pièce de monnaie.
- **Aucune cellule ne passe Benjamini-Hochberg** (meilleur p ajusté : 0,08).
- La seule piste proche du seuil (NQ fort au départ → short ES) **s'effondre en validation** : −0,63R par trade, −23R.

---

## 2. Comment NQ et ES bougent ensemble (découverte)

| Mesure | Résultat |
|---|---|
| Corrélation des rendements, au même instant | 1 s : 0,61-0,73. 5 s : 0,78-0,87. 1 min : 0,87-0,95 |
| Un marché en avance d'une minute ? | Non : corrélation décalée de 1 à 5 min entre −0,04 et +0,02 |
| En avance d'une seconde ? | À peine, et **dans les deux sens** (0,08 à 0,11) : c'est du bruit de microstructure, pas un meneur. Un tick de slippage mange tout. |
| Cassure du même côté (bougie 5 min) | 82 % des jours. Dans la même bougie : 205 jours sur 376 |
| Qui casse en premier (bougie 5 min) | NQ 115 fois, ES 56 fois. Bougie 1 min : NQ 160, ES 82 |
| L'autre suit-il ? | Après le NQ, l'ES casse du même côté 62 %. Après l'ES, le NQ suit 66 % |
| Force relative à 09:30 (NQ contre ES) | Ne prédit rien ensuite (9 tests, tous \|t\| < 1,7) |
| 5 premières minutes du NQ → ES de 09:35 à 10:05 | Corrélation 0,12 (t 2,3). C'est 1 test sur 13, donc à prendre avec prudence |

**Lecture :** à l'échelle de la minute, NQ et ES sont presque le même marché. L'information est dans le mouvement commun, pas dans un retard de l'un sur l'autre.

---

## 3. Ce qui a été testé

8 variantes, chacune en "suivre" et en "fader" :

| Variante | Idée |
|---|---|
| V0 base | cassure du marché trade seul (référence) |
| V1 confirmé | cassure gardée si l'autre a déjà cassé du même côté |
| V2 non confirmé | cassure gardée si l'autre n'a pas cassé du même côté |
| V3 leader | l'autre casse en premier → entrée tout de suite sur le marché trade |
| V4 force relative 09:30 | le plus fort des deux pendant la box (seuil 0,5 ou 1,0) |
| V5 / V6 | cassure avec / contre la force relative |
| V7 départ fort de l'autre | première bougie de l'autre forte (seuil 1,0 ou 1,5 fois la normale) → même sens |

Grille : NQ et ES, longs et shorts, bougies 1 / 2 / 5 min, stops box / milieu de box / bougie / ATR × 1 / ATR × 2, objectifs 1 / 1,5 / 2 / 3 / 5R / aucun, sortie 15:55 ou 12:00. 80 cellules, 12 480 réglages, 8 472 évaluables (au moins 50 trades).

---

## 4. Validation (à titre d'info : rien n'avait passé le test du hasard)

| Pourquoi | Réglage gelé | Découverte | Validation | Référence | Verdict |
|---|---|---|---|---|---|
| top 3 | NQ, cassure short avec la force (V5), 1 min, stop box, sans objectif | 121 tr, +0,44R, t 1,78 | 54 tr, +0,44R, t 1,22, max DD −8,8R | V0 : +0,29 | à surveiller |
| top 3 | NQ long si l'ES part fort (V7 k=1), 1 min, ATR×2, sans objectif, flat 12:00 | 56 tr, +1,16R, t 2,23 | 38 tr, +0,68R, t 1,17, max DD −11,3R | dérive : +0,44 | à surveiller |
| top 3 | NQ, fader la force relative, short (V4 k=0,5) | 52 tr, +0,32R, t 2,43 | 41 tr, +0,10R, t 0,64 | dérive : −0,02 | rejeté |
| amendement 2 | ES long si le NQ part fort (V7 k=1), 5 min, milieu de box, 2R | 52 tr, +0,44R, t 2,11 | 36 tr, +0,26R, t 1,02 | dérive : +0,05 | à surveiller |
| amendement 2 | ES short si le NQ part fort (V7 k=1), 5 min, ATR×1, sans objectif, flat 12:00 | 61 tr, +0,82R, t 1,52 | 37 tr, **−0,63R**, −23,3R | dérive : −0,87 | **rejeté** |
| amendement 2 | ES short si le NQ part fort (V7 k=1,5), 5 min, bougie, 2R | 56 tr, +0,47R, t 2,37 | 26 tr, −0,14R | dérive : −0,29 | rejeté |

Les "à surveiller" ont t ≈ 1 sur 36 à 54 trades. Ce n'est pas une preuve. La période de validation est très haussière : la dérive "être long" du NQ fait déjà +0,44R.

---

## 5. Contrôles

- Moteur : le même que la chaîne multi (`simulate_targets`), déjà vérifié trade par trade.
- Le réglage croisé "ES long si le NQ part fort" a été recodé à la main sans le code du projet : **202 jours sur 202 identiques** (36 trades, +0,256R).
- Le hold-out n'a pas été calculé.

---

## 6. Ce que j'en retiens

1. **Il n'y a pas d'edge "un marché mène l'autre" exploitable avec des barres de minutes.** Le peu d'avance qui existe dure moins de 1 à 2 secondes, dans les deux sens.
2. Les "filtres" croisés (confirmation, force relative) n'ajoutent pas d'information solide : les deux marchés cassent du même côté 8 jours sur 10.
3. Les seules pistes "à surveiller" sont des variantes de longs en marché haussier, ou un filtre sur NQ shorts (la stratégie déjà mise en doute). Elles demandent des données plus longues, pas plus de réglages.
4. Si on veut aller plus loin : données NQ **et** ES 2015-2023, puis 2 ou 3 hypothèses écrites à l'avance (par exemple V5 short NQ et V7 long), testées une seule fois. Le hold-out (juin-novembre 2026) reste disponible pour un dernier contrôle.

## 7. Étude "meneur" : l'autre suit 62 % du temps, est-ce tradable ?

Pré-inscription : `preregistration_leader.json`. Le meneur casse sa box en premier, le suiveur pas encore : entrée sur le suiveur à la clôture de la bougie du meneur, en suivant ou en fadant.
Grille : 2 paires (NQ → ES, ES → NQ), bougies 1/2/3/5 min, 7 filtres (aucun, place restante grande ou petite, cassure forte ou faible, avant ou après 10:00), 6 stops (box, milieu de box, 0,5 box, 1 box, ATR × 1, ATR × 2), sortie "le meneur rentre dans sa box" ou non, 3 sorties au temps (15:55, 12:00, +60 min), 7 objectifs (0,5 à 5R, aucun). Longs et shorts ensemble. **28 224 réglages, 12 180 évaluables.**

**Résultat : rien ne bat le hasard.**
- 57 réglages ont t > 2. Le hasard en donne 31 en médiane (167 au 95e centile) : p = 0,29.
- Meilleur t : 2,45. Le hasard donne 2,64 en médiane : p = 0,67.
- Aucune cellule ne passe Benjamini-Hochberg.
- **Suivre le meneur perd dans la plupart des réglages** : seulement 18 % (NQ → ES) et 22 % (ES → NQ) des réglages "suivre, sans filtre" sont positifs.
- Les 3 meilleures cellules (fader le NQ quand l'ES casse en premier, 1 min, stop milieu de box, sortie si l'ES rentre dans sa box, 3R) : +0,39R en découverte (54 trades, t 1,89), **+0,10R en validation** (23 trades, t 0,40). Rejeté.
- L'idée simple (suivre, stop box, sans objectif) : NQ → ES entre −0,07R et +0,12R en découverte, entre +0,26R et +0,47R en validation (t ≤ 1,2), sans battre "toujours short". ES → NQ : entre −0,21R et −0,57R en découverte (t = −3,6 en bougie 3 min).

**Pourquoi 62 % ne suffit pas** (découverte, NQ → ES, bougie 1 min) :

| Mesure | Valeur |
|---|---|
| L'ES touche le bord de sa box du côté du NQ avant l'autre bord | 72 à 76 % des jours |
| Place restante pour l'ES au moment de l'entrée (médiane) | 0,22 box : l'ES a déjà fait les trois quarts du chemin |
| Gain moyen quand il suit / perte moyenne quand il ne suit pas | +0,23 box / −0,50 box |
| Espérance avant coûts | +0,025 box, soit environ 1 tick ES. Les coûts font 2 à 3 ticks. |
| Si l'ES n'a pas encore bougé (place ≥ 1/3 de box) | il ne suit plus que 49 à 59 % du temps (le NQ suit l'ES : 33 à 37 %) |
| Si le suiveur a déjà presque suivi (place < 1/3) | il suit 79 à 97 % du temps, mais il ne reste que ~0,13 box |

Le marché a déjà intégré l'information au moment où on la voit : plus il reste de place, moins le suiveur suit.

Contrôle : le meilleur réglage (avec la sortie "le meneur rentre dans sa box") recodé à la main : **202 jours sur 202 identiques**.

---

## 8. Règle 1:1 : objectif au bord de la box du suiveur, stop à la même distance

Pré-inscription : `preregistration_room_tp.json`. Signal identique à l'étude meneur. Objectif = bord de la box du suiveur du côté du meneur (1R), stop à la même distance de l'autre côté, sortie à 15:55.
Ce n'est pas une donnée neuve : l'idée vient de la découverte, et la validation avait déjà été vue pour le même signal avec une autre sortie.

**NQ casse en premier → trade ES (test principal), avec le plancher de risque habituel (12,8 ticks)**

| Bougie | Découverte | Validation |
|---|---|---|
| 1 min | 45 trades, gagne 64 %, +0,21R (t 1,42) | 26 trades, gagne 42 %, **−0,25R** |
| 2 min | 49 trades, gagne 59 %, +0,10R | 23 trades, gagne 48 %, **−0,12R** |
| 3 min | 41 trades, gagne 54 %, 0,00R | 25 trades, gagne 52 %, **−0,03R** |
| 5 min | 40 trades, gagne 53 %, −0,03R | 29 trades, gagne 45 %, **−0,18R** |

Il faut gagner environ 54 % du temps pour couvrir les coûts. **Verdict pré-inscrit : REJETÉ** (aucune bougie positive en validation). Le hold-out reste fermé.

**Sans plancher de risque (tous les signaux)** : la place restante médiane n'est que de 7 à 10 ticks ES. Il faudrait gagner 59 à 66 % du temps, le taux réel est de 30 à 47 %. Résultat : **−0,29R à −0,81R par trade**, t entre −1,8 et −5,7.

L'objectif plus prudent (le prix doit dépasser le bord d'1 tick) donne presque les mêmes chiffres. ES → NQ et la version "fader" changent de signe d'une période à l'autre : du bruit.
Contrôle : la boucle écrite à la main et le moteur numba donnent les mêmes 620 trades.

**Pourquoi : les 62-76 % sont ceux d'une marche au hasard.** Pour un prix sans tendance, la probabilité de toucher un niveau A avant un niveau B vaut distance(B) / (distance(A) + distance(B)). Avec l'objectif à 0,22 box et l'autre bord à 0,78 box, le hasard pur donne déjà environ 78 %.

| NQ → ES, découverte | Bougie 1 | Bougie 2 | Bougie 3 | Bougie 5 |
|---|---|---|---|---|
| L'ES touche d'abord le bord côté NQ (observé) | 75,6 % | 73,8 % | 72,1 % | 70,4 % |
| Ce que donnerait une marche au hasard | 73,1 % | 71,7 % | 68,2 % | 68,1 % |

L'écart est de 2 à 4 points en découverte, et il n'est plus stable en validation (−5 à +8 points). ES → NQ : l'observé est même un peu **sous** le hasard. Avec un stop à 1:1, le hasard donne 50 %, et c'est à peu près ce qu'on trouve.

---

## 9. Fichiers

| Fichier | Contenu |
|---|---|
| `desc_leadlag.csv`, `desc_breakouts.csv`, `desc_strength.csv` | Partie descriptive |
| `discovery_cells.csv` | Les 80 cellules : meilleur t, p du hasard, p ajusté, réglage gelé, stabilité |
| `selection.json` | Résumé du test du hasard et sélection gelée (horodatée) |
| `validation_info.csv` | Validation des 6 réglages |
| `preregistration_leader.json` | Pré-inscription de l'étude meneur |
| `leader_descriptive.csv` | Taux de suivi, place restante, échec du meneur |
| `leader_discovery_cells.csv`, `leader_selection.json` | Les 28 cellules meneur, test du hasard, sélection gelée |
| `leader_validation_info.csv` | Validation des 3 meilleures cellules et de l'idée simple |
| `preregistration_room_tp.json` | Pré-inscription de la règle 1:1 |
| `room_tp_trades.csv`, `room_tp_summary.csv` | Trades et résumé de la règle 1:1 (toutes les variantes) |
