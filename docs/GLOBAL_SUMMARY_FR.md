# Résumé de tout le projet de backtests (21 novembre 2026)

Dossier : `~/Desktop/Coding/Personal/Quant/Backtests/`. Marché principal : NQ (trading réel en MNQ, prop firm, bot Sierra Chart).
Ce document résume les 9 études faites et ce qu'on en retient. Les trois dernières (footprint "blocage", imbalances et vitesse entre 11:00 et 14:00, retour vers la range de l'ancienne ouverture) sont terminées : rien ne bat le hasard.

---

## 0. La méthode commune

- **Pré-inscription** avant tout résultat (`preregistration.json`). Tout changement = amendement daté, écrit avant de regarder.
- **Trois périodes** : découverte 26/02/2024 → 25/08/2025, validation 26/08/2025 → 23/06/2026, hold-out 24/06/2026 → fin.
- **Test du hasard** : 2 000 tirages, une pièce par jour inverse le sens de tous les réglages ce jour-là. On compare le meilleur t et le nombre de réglages avec t > 2 au hasard.
- **Benjamini-Hochberg** sur les cellules, **t lissé** avec les réglages voisins, **stabilité** (3 blocs sur 4 positifs), **recodage à la main** du meilleur réglage.
- **Coûts micros** : 1 tick de glissement par ordre au marché, 1,50 $ de commission aller-retour par micro.
- Verdicts : CONFIRMÉ (moyenne > 0, t > 2, bat la référence), À SURVEILLER, REJETÉ.

---

## 1. Box pré-ouverture sur le NQ (`pre_open_backtest/`, steps 1 à 23)

**Règles gelées** :
- **NY shorts** : box 09:00-09:30 NY, bougies 5 min, première clôture hors de la box, shorts seulement, stop haut de box, objectif 3R.
- **Chine longs** : box 09:00-09:30 heure de Pékin, bougies 2 min, longs seulement, stop bas de box, objectif 5R.

**Résultats** :
- Ancienne étude : NY shorts +0,30R (328 trades, t 3,07), Chine longs +0,27R (361 trades, t 3,42). Les deux moitiés positives, l'effet disparaît si on décale l'heure.
- **Mais le test du hasard strict ne passe pas** (p = 0,68 après correction pour 38 cases sur 7 marchés).
- N'aide pas : filtres d'indicateurs, déplacement du stop (722 structures), sorties partielles, entrées limites, stops plus petits.

**Test sur NQ neuf** (`nq_fresh/`, fichier NQ_4R_1000D) :
- Verdict pré-inscrit : COMPATIBLE partout, mais les jours neufs vont contre l'avantage.
- NY shorts −0,19R sur 40 trades (le kill switch −6R après 40 trades aurait sauté). Chine longs −0,07R.
- Une alerte venait de mauvaises données (contrat de décembre, août-septembre 2026, presque sans volume).

**Statut** : avantage **non prouvé**. Trader petit, kill switch. Le vrai test demande des données NQ 2015-2023.

---

## 2. Multi-marchés (`multi/`)

Les règles NQ appliquées telles quelles ailleurs : **rien ne se transfère**.
ES −0,00R, GC +0,07R, BTC +0,01R, CL −0,14R, 6E −0,14R, RTY +0,23R (30 trades, comme "toujours short").
L'or Londres longs semblait prometteur en découverte (+0,16R), puis −0,12R en validation.

---

## 3. NQ / ES : un marché mène-t-il l'autre ? (`nq_es/`)

- **Non.** 12 480 stratégies croisées, puis 28 224 "meneur" : rien ne bat le hasard (p = 0,13 et 0,29).
- L'avance d'un marché sur l'autre dure environ 1 seconde, dans les deux sens. À la minute : aucune.
- "L'autre suit 62 % du temps" : c'est la géométrie d'une marche au hasard (il ne reste presque plus de place quand on entre).
- La règle 1:1 (objectif au bord de la box du suiveur) : REJETÉE en validation.

---

## 4. Écart NQ / ES, convergence (`nq_es_spread/`)

- **Non.** L'écart revient un peu à la moyenne en séance (variance ratio 0,50 à 60 min), mais la convergence moyenne après un écart de 2-3 σ (0,1 à 0,8 σ) reste sous le point mort (0,3 à 1,8 σ). Une paire 4 MNQ + 7 MES coûte 38 $.
- 475 200 réglages : p = 0,44. Aucune cellule ne passe BH. Les paires sont positives dans 0 à 4 % des réglages.
- Validation : les 5 réglages regardés sont REJETÉS (meilleure paire : +38 $ → −97 $ par trade).
- Apex et Tradeify interdisent long ES / short NQ en même temps.

---

## 5. Ce qu'on a appris, toutes études confondues

1. **Les coûts des micros tuent les petits avantages.** 1 tick + 1,50 $ = 1 point NQ par aller-retour sur MNQ. Toute idée doit rapporter nettement plus que ça par trade.
2. **Les périodes sont haussières** (découverte, et surtout validation). Les "gagnants" à une jambe sont souvent de la dérive. Il faut toujours comparer à "être long / short à la même heure sans signal".
3. **Pièges de données** déjà rencontrés : prix ajustés (un % faux jusqu'à 15 %), mauvais mois de contrat, fuseaux horaires, roll non ajusté dans NQ_1min, semaines manquantes.
4. **Barres range** : le prix exact à l'intérieur d'une barre est inconnu. On remplit toujours à la barre suivante, jamais à un prix passé.
5. **Taux de réussite trompeurs** : "62 % suivent" ou "80 % convergent" ne veulent rien dire sans le gain moyen et la marche au hasard de référence.
6. **VM du Mac** : les processus en arrière-plan sont tués à la fin de chaque commande, et elle ne peut pas supprimer de fichiers. Tout script doit tenir en moins de 3 minutes.
7. **Petit objectif, gros stop = faux bon t.** Un TP 0,5 ATR avec un SL 3 ATR gagne ~86 % du temps par simple géométrie. Le t est gonflé tant que la grosse perte n'est pas arrivée. Toujours comparer le taux de gain à celui d'une marche au hasard.
8. **Footprint reconstruit depuis des barres de 4 ticks** : bon pour le POC, la value area et le delta ; mauvais pour les imbalances (surtout dans les mèches). Une stratégie d'imbalances demande des données tick par tick.
9. **Un signal qui marche "dans les deux sens" n'est pas un signal.** À midi, le prix montait après beaucoup d'imbalances acheteuses, mais aussi après beaucoup d'imbalances vendeuses : c'était la tendance de la période, pas l'order flow.
10. **"Le prix revient souvent à X" ne prouve rien sans le miroir.** Il faut comparer avec un niveau à la même distance de l'autre côté. L'ancienne range était touchée 37 % du temps, le miroir aussi 37 %.
11. **Une prop firm peut avoir une EV positive même sans avantage de stratégie**, si son drawdown est statique et ne suit pas les payouts, avec des payouts immédiats et sans consistance (Tradeify Miami V2). Ce n'est pas un arbitrage : petite EV, grosse variance, peu de comptes autorisés. Les risques de 1 % du drawdown ou moins ne font jamais avancer un compte.

---

## 6. Footprint "blocage" sur le NQ (`nq_footprint/`)

**Idée** (Alexandre) : sur une bougie de 2 minutes, si le **POC volume est dans la mèche basse** et que la **value area est sous le milieu de la bougie**, on achète au marché (des acheteurs ont bloqué la baisse). Inverse pour un short.

**Données** : pas de footprint dans les fichiers. Il faut le reconstruire depuis les barres range de 4 ticks du NQ :
- chaque barre a exactement 5 niveaux de prix, ~12 contrats, et son volume bid et ask exact ;
- on répartit le volume de chaque barre sur ses niveaux. Plusieurs méthodes sont comparées sur l'ES, où l'on a à la fois des barres de 4 ticks et des barres de 1 tick (presque le vrai footprint). La méthode la plus fidèle est choisie selon une règle écrite à l'avance ;
- le delta de la bougie est exact (somme des barres). Le delta par niveau et les imbalances diagonales sont approximatifs ;
- l'ES 4 ticks porte ~40 fois plus de volume par barre que le NQ 4 ticks : la reconstruction NQ sera plus fine que ce que mesure le contrôle ES (c'est un pire cas).

**Paramètres testés** (signal) :
- taille des lignes du footprint (1 tick, 1 point) ;
- taille de la value area en volume (50, 60, 70, 80 %) ;
- position de la value area (sous le milieu, sous 33 %, 40 %, 60 % de la bougie, sous le corps) ;
- largeur de la value area en ATR ;
- delta de la bougie, de la value area, de la mèche (absorption : vendeurs agressifs mais le prix tient ; confirmation : acheteurs agressifs) ;
- exhaustion (peu de volume aux niveaux extrêmes) ;
- imbalances diagonales (nombre, ratio 300 % / 400 %, dans la bougie, la value area ou la mèche, côté acheteur ou vendeur) ;
- volume minimum de la value area et de la bougie, taille de la bougie en ATR, position de la clôture ;
- heure du signal (pré-ouverture, ouverture, milieu de journée, après-midi).

**Sorties** (des dizaines de types, des milliers de combinaisons avec les signaux) : TP/SL fixes en points, TP/SL en ATR, stop sous la bougie ou sous le POC avec objectif en R, trailing en ATR, en points et sous la bougie précédente, breakeven, sorties au temps, avec ou sans stop de secours, flat 15:55.

**Contrôles prévus** : même calendrier, test du hasard (trade miroir), BH sur les cellules, Deflated Sharpe, validation seulement des réglages qui passent, hold-out une seule fois. **Référence** : entrer dans le même sens, avec la même sortie, à toutes les bougies de la même plage horaire (pour savoir si le footprint apporte quelque chose de plus que la sortie et la dérive). Recodage à la main du meilleur réglage.

### Résultats (rapport complet : `nq_footprint/results/rapport_footprint.md`)

- **Non. Le "blocage" ne donne pas d'avantage après coûts.** Ta définition (lignes de 1 tick, VA 70 %, sous le milieu) se déclenche ~4 fois par jour en long et ~5 en short. Ensuite le prix bouge de −0,8 à +1,9 point dans le sens du trade (t ≤ 1,1), pour un coût de 1 à 1,25 point.
- Reconstruction choisie sur l'ES : M2 "chemin" (POC exact 25 %, à 1 tick près 63 %, delta de la bougie corrélé à 0,97, imbalances de mèche très sous-estimées).
- **1 508 928 réglages** (8 672 signaux × 174 sorties) : 2 399 ont t > 2, le hasard en donne 2 332. **p = 0,47.** Aucune des 16 cellules ne passe BH (0,88). 80 % des réglages perdent, le réglage médian perd à peu près les coûts.
- Absorption, exhaustion, confirmation, imbalances, volume, forme : aucune famille ne bat le hasard.
- Validation (pour information) : 2 réglages sur 3 retombent à zéro. Le 3e (long 11:00-14:00, VA 80 % dans la mèche, ≥ 3 imbalances vendeuses, TP 0,5 / SL 3 ATR) fait +9,3 points sur 37 trades, mais il est **fragile** : il dépend de la méthode de reconstruction (M3 : −2,1 points en découverte) et son taux de gain (92 %) ne bat pas une marche au hasard (86 %, p = 0,21). Verdict : À SURVEILLER.
- Recodage à la main : 100 trades sur 100 identiques. Hold-out jamais ouvert.

**Statut** : rien à trader. Le réglage "à surveiller" mérite seulement un nouveau test pré-inscrit sur des données neuves ou un vrai footprint tick par tick.

Ajout du 20/11 (`nq_footprint/scripts/f11_window_check.py`) : le signal de base n'est **pas** meilleur entre 11:00 et 14:00 (New York). En long, c'est même une des pires plages en découverte.

---

## 7. Imbalances et vitesse entre 11:00 et 14:00 (`nq_footprint/midday/`)

**Idée** (Alexandre, après un trader qui utilise la stratégie) : quand une bougie de 2 min a beaucoup d'imbalances diagonales et que le prix va vite, il y a des gains possibles. Testé en continuation (hypothèse principale) et en retournement, en heure de New York.

**Moteur** : le Mac n'était plus joignable, donc les trades ont été simulés sur la grille de secondes de l'étude spread. Contrôlé contre les barres sur 42 456 trades : 94 % identiques, moteur un peu optimiste (+0,07 à +0,23 point par trade selon les sorties gardées).

**Résultats** (rapport complet : `nq_footprint/midday/results/rapport_midday.md`) :
- **Non.** 137 532 réglages (876 signaux × 157 sorties) : 36 ont t > 2, le hasard en donne 98. **p = 0,88.** Aucune des 8 cellules ne passe BH. 91 % des réglages perdent.
- **La continuation (ton idée) ne fait pas mieux que le hasard** : 2 réglages avec t > 2 côté hausse (6 attendus par hasard), 0 côté baisse (1 attendu).
- Le delta exact (sans reconstruction) ne fait pas mieux que les imbalances reconstruites.
- Après ≥ 5 imbalances acheteuses, le prix montait de 3,6 points en 30 min (découverte), mais il montait aussi après ≥ 5 imbalances vendeuses. En validation, plus rien.
- Les 3 meilleurs réglages de découverte perdent tous en validation (de −0,4 à −12,2 points par trade) : REJETÉS.
- Recodage à la main : 153 trades sur 153 identiques. Hold-out jamais ouvert.

**Statut** : rien à trader. À faire quand le Mac sera joignable : rejouer avec les barres exactes et les reconstructions M1 / M3 (les conclusions ne devraient pas changer).

---

## 8. Retour vers la range de l'ancienne ouverture (`previous_range/`)

**Idée** (Alexandre) : à une ouverture (Asie, Europe, New York), le prix rejoint souvent la range d'une ouverture précédente. Testé sur NQ, ES, GC, BTC (CL, 6E, RTY : trop peu de données, seulement en transfert).

**Testé** : range des 15, 30 ou 60 premières minutes de l'ouverture d'hier (même session) ou de la session d'avant ; entrée à l'ouverture, après l'ouverture ou sur cassure de la range du jour ; distance minimum ; 363 sorties (bord, milieu, autre bord de la range, fractions du chemin, en D, stops en D, en multiples de l'objectif, derrière la range du jour, sorties au temps).

**Résultats** (rapport complet : `previous_range/results/rapport_previous_range.md`) :
- **Non.** Quand le prix est hors de l'ancienne range, il la touche avant la fin de la session dans 37,2 % des cas, et touche le niveau miroir (même distance de l'autre côté) dans 37,2 % des cas. La range est touchée en premier 50,1 % du temps : le hasard.
- 235 224 réglages : 1 197 avec t > 2, le hasard en donne 633. **p = 0,20.** Aucune des 12 cellules ne passe BH.
- New York avait l'air prometteur en découverte (surtout l'entrée sur cassure), mais les 3 réglages regardés perdent en validation (−44, −34 et −5 $ par trade et par micro). Sur les 1 197 réglages avec t > 2 en découverte, 8,5 % restent positifs en validation.
- CL, 6E, RTY : rien. Recodage à la main : 311 trades sur 311 identiques. Hold-out jamais ouvert.

**Statut** : rien à trader.

---

## 9. Box US open + règles des prop firms (`box_us_open/`, 21 novembre)

**Idée** (Alexandre) : combiner la cassure de la box 09:00-09:30 (New York) et les règles d'une prop firm (Phidias, Bulenox, Tradeify) pour trouver une EV positive par compte.

**Règles lues** (tableau complet avec les sources dans le rapport) :
- Phidias Express to Live : drawdown statique, pas de consistance, pas de jours minimum (la page comptes dit « 1 jour »), mais l'objectif doit être atteint **deux fois**, pour un bonus fixe partagé 80/20 + un crédit LIVE. **Le trading entièrement automatisé est interdit** chez Phidias (à confirmer pour E2L).
- Bulenox : qualification sans jours minimum, mais accès 30 jours ; Master avec 10 jours, règle des 40 %, réserve de sécurité, payout min 1 000 $.
- Tradeify Miami V2 : micros, drawdown statique qui ne bouge pas même après les payouts, pas de consistance, payouts quotidiens 80 %, plafond 12 000 $. Algo autorisé si la stratégie est à toi.

**Stratégie** : 3 entrées (stop, clôture 5 min, retest), 1 ou 2 trades, 8 paires fenêtre / sortie, 10 stops (fixe, ATR, box), 12 objectifs (fixe, ATR, R de la box, temps), 5 filtres. 28 800 réglages x 4 cellules (ES / NQ, mini / micro).

**Résultats** (rapport complet : `box_us_open/results/rapport_box_us_open.md`) :
- **La stratégie : non.** p = 0,32 (ES mini), 0,26 (ES micro), 0,11 (NQ mini et micro). Aucune cellule ne passe BH (meilleur p ajusté 0,23). Deflated Sharpe ≈ 0.
- Validation : les réglages ES perdent ; les réglages NQ restent à peine positifs (t 0,45 à 0,56). Parmi les 1 315 réglages NQ mini avec t > 2 en découverte, 45 % sont positifs en validation, contre 51 % pour tous les réglages.
- **Monte Carlo des comptes** (avantage retiré, coûts gardés) : Tradeify Miami V2 25K **+50 $ (ES) à +119 $ (NQ)** par compte de 153 $, 10K +16 à +75 $ ; Phidias E2L 25K −36 à +29 $ (le positif vient seulement du crédit LIVE), plus grands comptes négatifs ; Bulenox négatif partout. L'EV vient des règles, pas de la stratégie.
- Recodage à la main : 252 sur 252 (ES) et 270 sur 270 (NQ) trades identiques. Hold-out jamais calculé.

**Statut** : la stratégie n'a rien à trader. La seule piste est un test pré-inscrit dédié aux règles de Tradeify Miami (10K / 25K), avec une stratégie au coût minimal et un risque de 20 à 33 % du drawdown par trade.
