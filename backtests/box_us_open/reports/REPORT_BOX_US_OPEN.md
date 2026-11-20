# Box US open + règles des prop firms : y a-t-il un avantage ? (21 novembre 2026)

Dossier : `Backtests/box_us_open/` (scripts `p00` à `p06`, code commun dans `lib/`).
Pré-inscription : `results/preregistration.json` (00:14, avant tout résultat sur les vraies données). Sélection gelée dans `selection.json`. Aucun amendement.
Calendrier : découverte 26/02/2024 → 25/08/2025, validation 26/08/2025 → 23/06/2026, hold-out 24/06 → 17/11/2026 **jamais calculé**.
Coûts dans tous les résultats : 1 tick par ordre au marché ou stop, 0 sur une limite touchée ; commission mini 4,40 $, micro 1,58 $ aller-retour.

---

## 1. Le verdict

**La stratégie : pas d'avantage.** La cassure de la box 09:00-09:30 ne bat pas le hasard, ni sur ES ni sur NQ, ni en mini ni en micro.

**Les règles : un petit avantage possible, mais pas là où tu pensais.**
- Chez **Tradeify (plan Miami V2)**, même une stratégie **sans aucun avantage** (et avec les coûts) a une EV positive par compte : environ **+50 à +120 $ par compte 25K** acheté 153 $. Cela vient seulement des règles : drawdown statique, payouts dès le premier dollar au-dessus du minimum, pas de consistance.
- Chez **Phidias Express to Live**, c'est à peu près nul : de −7 $ à +29 $ pour un 25K, et le positif vient seulement du crédit LIVE.
- Chez **Bulenox**, c'est négatif partout (accès de 30 jours, 10 jours de trading, règle des 40 %, réserve de sécurité).

Ce n'est **pas un arbitrage**. C'est une asymétrie : on paie peu, et on peut retirer à peu près le drawdown une fois financé. L'avantage est petit, très variable, limité par le nombre de comptes (Miami : 10 évaluations, 3 comptes financés), et il dépend des prix promo.

**Ton hypothèse sur Phidias Express to Live (pas de consistance, pas de jours minimum) : vraie** d'après la page des règles. Mais attention : il faut atteindre l'objectif **deux fois**, et Phidias interdit le trading entièrement automatisé (voir section 2).

---

## 2. Les règles des firmes (lues le 20-21/11/2026)

Confiance : **haute** = écrit clairement sur la page des règles ; **moyenne** = écrit, mais une autre page dit autre chose ou c'est ambigu ; **inconnu** = pas trouvé.

### Phidias, compte Express to Live (E2L)

Sources : [règles](https://phidiaspropfirm.com/rules) (R), [comptes et prix](https://phidiaspropfirm.com/accounts) (A), [accueil](https://phidiaspropfirm.com) (H).

| Règle | Valeur | Source | Confiance |
|---|---|---|---|
| Type de drawdown | statique, ne bouge jamais | R §15 | haute |
| Montant du drawdown | 25K : 500 $ ; 50K : 650 $ ; 100K : 800 $ ; 150K : 1 000 $ | R §15 | haute |
| Perte journalière max | aucune | R §15 | haute |
| Objectif de profit | 25K : 1 500 $ ; 50K : 2 500 $ ; 100K : 3 500 $ ; 150K : 4 500 $ | R §15 | haute |
| Étapes | évaluation, puis compte CASH avec les mêmes règles, objectif à atteindre **une 2e fois** | R §15 | haute |
| Règle de consistance | aucune | R §10, §11, §15 | haute |
| Jours minimum | « None » sur la page des règles ; **« 1 » dans le tableau de comparaison** de la page comptes | R §15 / A | moyenne |
| Contrats max | 25K : 2 mini / 20 micro ; 50K : 5 / 50 ; 100K : 7 / 70 ; 150K : 9 / 90 | R §15 | haute |
| Scaling | aucun pendant l'éval et le CASH | R §15 | haute |
| Positions la nuit | interdites (tout fermer avant la fin de séance) | R §5 | haute |
| News | autorisées | R §7 | haute |
| Prix (paiement unique, code du jour) | 25K : 69 $ ; 50K : 145 $ ; 100K : 148 à 180 $ (le prix a changé pendant la lecture) ; 150K : 169 $. Prix sans code : 277 / 723 / 900 / 1 125 $ | A | moyenne (promo variable) |
| Activation | 0 $ en paiement unique (sinon 83 à 169 $) | R §13 | haute |
| Payout | pas de payout classique : un **bonus fixe** à la 2e cible (25K : 1 000 $ ; 50K : 2 000 $ ; 100K : 3 000 $ ; 150K : 4 500 $), partagé **80/20**, + un crédit LIVE (500 / 1 000 / 1 500 / 2 000 $) | R §12, §15 | haute |
| Compte LIVE | vrai capital (Dorman). Perte max = le crédit. Payout chaque jour, min 500 $, 80/20. Contrats : 2 à 5 lots | R §15 | haute |
| Limites | 5 comptes E2L max (CASH + LIVE) par personne, adresse, IP | R §20 | haute |
| Copy trading | autorisé dans la limite des comptes | R §20 | haute |
| **Trading automatique** | « robots, fully automated trading algorithms » **interdits**, seul le semi-automatique surveillé est permis. La règle est dans une section marquée Fundamental / Premium, mais rien ne dit qu'E2L en est exclu | R §10 | moyenne : **à demander au support** |
| Interdit aussi | positions inverses sur plusieurs comptes, « lottery » (tout risquer sur une annonce) | R §10 | haute |

### Bulenox (Qualification puis Master)

Sources : [comptes et tarifs](https://bulenox.com/fr/accounts-pricing) (T), [aide qualification](https://bulenox.com/fr/help-center/qualification) (Q), [aide Master](https://bulenox.com/fr/help-center/master) (M), [aide Fast Track](https://bulenox.com/fr/help-center/fast-track) (F).

| Règle | Valeur | Source | Confiance |
|---|---|---|---|
| Type de drawdown | Option 1 : suiveur en temps réel (latent compris) ; Option 2 : fin de journée. Choix bloqué à vie. Sur Master, se fige à départ + 100 $ | Q, M | haute |
| Montant | 25K : 1 500 $ ; 50K : 2 500 $ ; 100K : 3 000 $ ; 150K : 4 500 $ | T, M | haute |
| Perte journalière | Option 2 seulement : 500 / 1 100 / 2 200 / 3 300 $ (pause, pas une faute), retirée quand le drawdown se fige | Q, M | haute |
| Objectif (qualification) | 1 500 / 3 000 / 6 000 / 9 000 $ | T | haute |
| Consistance | qualification : aucune. **Master : 40 %** (meilleur jour ≤ 40 % du P&L du cycle). **Fast Track : 20 % / 25 % / 30 %** | M, F | haute |
| Jours minimum | qualification : aucun. **Master : 10 jours de trading par payout** | Q, M | haute |
| Contrats | Option 1 : 3 / 7 / 12 / 15 minis. Option 2 : scaling selon le profit (25K : 2 puis 3 ; 50K : 2, 4, 7) | T, Q | haute |
| Horaires | tout fermer à 15:59 CT, pas de nuit | Q, M | haute |
| Prix | qualification 145 / 175 / 215 / 325 $, **accès valable 30 jours** ; reset 78 $ (ne prolonge pas) ; activation Master 143 / 148 / 248 / 498 $ | T, Q, M | haute |
| Payout Master | min 1 000 $ ; max 1 000 / 1 500 / 1 750 / 2 000 $ pour les 3 premiers ; réserve de sécurité 1 600 / 2 600 / 3 100 / 4 600 $ ; 90 % au trader ; le mercredi | M | haute |
| Fast Track | sans qualification, 338 à 788 $, payouts quotidiens, consistance 20 % au 1er payout | F | haute |
| API tierce / copieur | 100 $ par mois si connexion Rithmic via API tierce | Q | haute |
| Trading automatique | inconnu (pas trouvé) | | inconnu |
| Compte Momentum | non lu | | inconnu |

### Tradeify (plan Miami V2, et règles générales)

Sources : [accueil](https://tradeify.co/#how-it-works) (H), [Miami V1/V2 FAQ](https://help.tradeify.co/en/articles/18370624-miami-plan-v1-v2-faq) (MI), [règles essentielles](https://help.tradeify.co/en/articles/12268167-essential-trading-rules-overview) (E), [prix](https://help.tradeify.co/en/articles/14369021-tradeify-pricing-reference) (P), [Growth](https://help.tradeify.co/en/articles/10495915-growth-evaluation-accounts) (G).

| Règle | Valeur | Source | Confiance |
|---|---|---|---|
| Type de drawdown (Miami) | statique, ne bouge jamais, **même après les payouts** | MI | haute |
| Montant (V2) | 10K : 500 $ ; 25K : 1 000 $ ; 50K : 1 500 $ | MI | haute |
| Perte journalière | option « soft DLL » (moins chère) : 300 / 600 / 900 $, pause jusqu'à la séance suivante | MI | haute |
| Objectif (V2) | 1 000 / 2 000 / 3 500 $, une seule fois | MI | haute |
| Consistance / jours minimum | aucune / aucun | MI, H | haute |
| Contrats (V2) | **micros seulement** : 10 / 20 / 30 | MI | haute |
| Prix (V2, soft DLL, code NOV −30 %) | 79 / 153 / 263 $ (sans code : 113 / 219 / 376 $). Pas d'activation | MI, H | haute (promo jusqu'au 30/11) |
| Payout | dès que le profit dépasse le minimum (200 / 400 / 600 $ brut), chaque jour ; **80 %** à toi, 10 % à un fonds live, 10 % à Tradeify ; **plafond total 12 000 $** demandés, puis passage en live | MI | haute |
| Limites Miami | 10 évaluations par version, 3 comptes financés max, 1 personne par foyer, KYC, interdit si tu as déjà un live Tradeify | MI | haute |
| Horaires | tout fermer à 16:45 ET (sinon fermeture automatique, sans faute) | E | haute |
| News | autorisées | E | haute |
| **Algo** | **autorisé** si la stratégie est à toi, non partagée, pas de HFT | E | haute |
| Interdit | hedge (y compris entre comptes et produits corrélés), exploiter des erreurs de plateforme ; payout : plus de 50 % des trades et du profit doivent tenir plus de 10 secondes | E | haute |
| Statistiques publiées | 17,2 % des évaluations réussies ; 28,5 % des traders financés touchent un payout | H (bas de page) | haute |
| Growth (autre plan) | drawdown EOD suiveur, DLL, consistance 35 % sur le financé, 5 jours profitables par payout | G, E | haute (non simulé) |

---

## 3. La stratégie testée

**Box** = plus haut / plus bas des barres qui commencent entre 09:00 et 09:30 (heure de New York). Entrée après 09:30.

| Élément | Variantes |
|---|---|
| Entrée | stop sur la cassure (+1 tick) ; clôture d'une bougie de 5 min hors de la box ; retest (limite au bord de la box après la cassure) |
| Trades par jour | 1, ou 2 (reversal si le premier est stoppé) |
| Fenêtre d'entrée / sortie forcée | 8 paires : entrée avant 10:00, 10:30, 11:30 ; sortie 11:30, 12:00, 15:55 |
| Stop (10) | fixe (ES 8 / 16 / 32 ticks, NQ 40 / 80 / 160) ; ATR5 et ATR20 x 0,1 ou 0,2 ; autre côté de la box ; milieu ; retour dans la box |
| Objectif (12) | fixe (ES 12 / 24 / 48, NQ 60 / 120 / 240) ; ATR20 x 0,1 / 0,2 / 0,4 ; 0,5 à 4 x la hauteur de la box ; aucun (temps) |
| Filtres (5) | tous les jours ; petite box ; grande box ; avec la nuit ; contre la nuit |

**28 800 réglages par cellule**, 4 cellules (ES mini, ES micro, NQ mini, NQ micro) : 115 200 tests.

**Ce qui est approximatif** :
- NQ en barres range de 4 ticks (1 point) : le haut et le bas de la box peuvent être faux d'1 point. Pour un stop de 40 ticks, c'est peu ; pour un stop serré, ce serait gênant.
- Dans une barre, l'ordre haut / bas est inconnu : on prend **toujours le pire cas** (le stop peut être touché dans la barre d'entrée ; l'objectif seulement à partir de la barre suivante ; stop et objectif dans la même barre = stop).
- Les filtres « gap » et « direction de la nuit » sont la même mesure ici. Le jour de la semaine n'a pas été testé (trop de découpages).

---

## 4. Résultats de découverte

| Cellule | Réglages | t > 2 (réel) | t > 2 (hasard, médiane / 95e) | p | p BH | Meilleur t (hasard médiane) | Part positive | Deflated Sharpe |
|---|---|---|---|---|---|---|---|---|
| ES mini | 28 800 | 69 | 27 / 398 | 0,32 | 0,32 | 2,64 (2,48) | 21 % | 0,00 |
| ES micro | 28 800 | 37 | 7 / 201 | 0,26 | 0,32 | 2,45 (2,25) | 16 % | 0,00 |
| NQ mini | 28 800 | 1 315 | 286 / 2 066 | 0,11 | 0,23 | 3,29 (3,05) | 63 % | 0,01 |
| NQ micro | 28 800 | 946 | 175 / 1 454 | 0,11 | 0,23 | 3,19 (2,89) | 57 % | 0,00 |

- **Aucune cellule ne passe** (il fallait p BH < 0,05 et Deflated Sharpe ≥ 0,95).
- Sur ES, 80 % des réglages perdent. Sur NQ, une majorité gagne en découverte, mais le test du miroir donne autant de réglages positifs en inversant le sens : c'est la volatilité et la tendance de la période, pas la cassure.
- Le mini perd moins que le micro à risque égal, parce que la commission pèse moins par tick (ES : 0,35 tick contre 1,26 tick par aller-retour). Mais cela ne crée pas d'avantage.

Fichiers : `discovery_cells.csv`, `discovery_top_configs.csv`, `selection.json`.

---

## 5. Validation (pour information seulement)

| Cellule | Réglage gelé (meilleur t lissé, ≥ 3 blocs sur 4 positifs) | Découverte | Validation | Validation, 2 ticks |
|---|---|---|---|---|
| ES mini | close5, entrée avant 10:00, sortie 12:00, SL 0,1 ATR5, TP 0,4 ATR20, avec la nuit | 161 j, +168 $/j, t 2,3 | 91 j, **−94 $/j**, t −1,2, DD −14 387 $ | −124 $/j |
| ES micro | close5, avant 10:00, sortie 12:00, SL 0,1 ATR5, sans TP, avec la nuit | 161 j, +15 $/j, t 1,8 | 91 j, **−12 $/j**, t −1,3 | −14 $/j |
| NQ mini | retest, avant 10:30, sortie 15:55, SL 0,2 ATR5, TP 4R, contre la nuit | 170 j, +551 $/j, t 2,9 | 100 j, +135 $/j, **t 0,49**, DD −23 673 $ | +131 $/j |
| NQ micro | retest, avant 11:30, sortie 15:55, SL 0,2 ATR5, TP 4R, contre la nuit | 170 j, +54 $/j, t 2,8 | 100 j, +12 $/j, **t 0,45** | +12 $/j |

- Tous **REJETÉS** (il fallait t ≥ 2 en validation).
- Sur NQ, le résultat reste positif mais il ne se distingue pas de zéro. Et **parmi les 1 315 réglages NQ mini avec t > 2 en découverte, 45 % sont positifs en validation, contre 51 % pour l'ensemble des réglages.** Les « gagnants » ne font pas mieux que la moyenne. C'est la signature d'un faux avantage.
- Le hold-out n'a pas été calculé.

Fichiers : `validation.csv`, `validation_all_t2.csv`.

---

## 6. EV d'un compte par Monte Carlo

**Méthode** : 20 000 comptes par cas, bootstrap par blocs de 5 jours, horizon 250 jours par étape. Un compte casse si solde + pire perte latente du jour ≤ plancher. L'objectif compte sur le solde de fin de journée. Micros. Taille = arrondi bas de (risque $) / (stop x valeur du tick), plafonnée par la firme. Commissions de chaque firme (Phidias 1,58 $, Tradeify 1,82 $, Bulenox 1,88 $ aller-retour en micro).

**Trois flux** pour séparer la stratégie et les règles :
- **A** : la stratégie gelée, jours de validation (hors échantillon) ;
- **B** : la même, avec son avantage moyen retiré, **coûts gardés** : ce que donnent les règles seules à un trader réel ;
- **C** : avantage nul et aucun coût : la limite haute des règles.

**Les risques de 0,25 %, 0,5 % et 1 % du drawdown ne marchent pas** : 1 % de 500 $ = 5 $, ce qui donne 0 contrat (un stop NQ de 0,2 ATR5 vaut environ 150 $ par MNQ). Le compte ne trade jamais et on perd le prix. Il faut 20 à 33 % du drawdown par trade pour que les comptes avancent.

### Meilleure EV par compte (sur les 7 niveaux de risque)

| Firme, taille, prix | Flux | ES (MES) : P(payout) / EV | NQ (MNQ) : P(payout) / EV |
|---|---|---|---|
| Tradeify Miami V2 10K, 79 $ | B (règles + coûts) | 9 % / **+16 $** | 21 % / **+75 $** |
| | C (règles pures) | 12 % / +53 $ | 22 % / +93 $ |
| Tradeify Miami V2 25K, 153 $ | B | 10 % / **+50 $** | 21 % / **+119 $** |
| | C | 12 % / +119 $ | 24 % / +164 $ |
| Tradeify Miami V2 50K, 263 $ | B | 8 % / −20 $ | 15 % / +33 $ |
| Phidias E2L 25K, 69 $ | B | 3 % / −36 $ | 8 % / **+29 $** (−7 $ sans le crédit LIVE) |
| | C | 5 % / −14 $ | 9 % / +43 $ (+1 $ sans LIVE) |
| Phidias E2L 50K à 150K | B | toutes négatives (−86 à −98 $) | toutes négatives (−35 à −85 $) |
| Bulenox Option 2, 25K et 50K | B et C | −145 à −175 $ | −113 à −143 $ |

Le flux **A** (la stratégie telle quelle) donne des EV énormes sur NQ (Tradeify 25K : +1 648 $), et négatives sur ES. **Je ne les crois pas** : le réglage NQ a été choisi parmi 28 800, et sa moyenne en validation n'est pas différente de zéro (t 0,45). Le Monte Carlo ré-échantillonne ces 205 jours et transforme un bruit positif en grosse EV. Sur ES, où la validation est négative, A est négatif partout.

**D'où vient l'EV positive de Tradeify ?**
- Avec un avantage nul, P(réussir l'éval 25K) ≈ 1 000 / (1 000 + 2 000) = 1/3 (simulé : 33 à 36 %).
- Une fois financé, le plancher ne bouge plus et on retire chaque gain au-dessus de 400 $. Avec un avantage nul, on retire en moyenne à peu près le drawdown (1 000 $) avant de casser. À 80 %, cela fait environ 800 $ par compte financé.
- 1/3 x 800 $ ≈ 270 $ attendus pour 153 $ payés. Les coûts de trading (B) en mangent une partie.
- Même sur ES, où la stratégie perd 13 $ par jour en B, l'EV reste positive (+50 $). **C'est donc bien la règle qui crée l'avantage, pas la stratégie.**

**Pourquoi Phidias E2L ne marche presque pas** : il faut gagner 3 fois le drawdown **deux fois de suite** (P ≈ 1/4 x 1/4), pour un bonus de 800 $ net. Seul le crédit LIVE (de l'argent réel retirable au-dessus du crédit) le rend un peu positif sur le 25K.

**Pourquoi Bulenox ne marche pas** : la qualification doit être réussie en 30 jours (environ 21 jours de trading), sinon l'accès expire. Ensuite il faut 10 jours, la règle des 40 % et une réserve de 1 600 $ avant le premier payout. Avec un drawdown suiveur, presque tous les comptes cassent avant.

Fichiers : `montecarlo.csv`, `mc_input_ES_micro.csv`, `mc_input_NQ_micro.csv`.

---

## 7. Contrôles

- **Test du moteur sur un prix inventé** (`p00`) : 14 cas, tous OK, avant le pré-enregistrement. Trois cas avaient d'abord échoué parce que **mon test** oubliait la règle du pire cas (le plus bas de la barre d'entrée touchait le stop) ; le moteur avait raison.
- **Recodage à la main** (`p05`, sans `lib/`) de deux réglages : ES close5 **252 trades sur 252 identiques**, NQ retest **270 sur 270**. Un premier écart (7 et 3 jours) venait du début des données : le moteur exige aussi l'ATR20 (20 jours d'historique). Même règle mise dans le recodage, tout est identique.
- Le flux B n'est pas parfaitement à zéro avec le sizing (NQ : +1 $ par jour, car les jours à petit stop sont un peu meilleurs). C'est petit devant l'écart-type (170 $ par jour).

---

## 8. Limites

1. **Les règles changent souvent et les prix sont des promos.** Tradeify Miami est une « édition limitée » (10 évaluations par version), le code NOV finit le 30/11. Le prix Phidias 100K a changé pendant que je lisais la page.
2. **Le Monte Carlo suppose qu'on peut demander un payout chaque jour dès le minimum.** Tradeify dit que les payouts sont revus chaque soir (« fraud checks »). Je n'ai pas modélisé de refus.
3. **Plusieurs comptes avec la même stratégie ne se diversifient pas.** Ils cassent et gagnent ensemble. L'EV s'additionne, le risque aussi.
4. **Le bot** : Phidias interdit le trading entièrement automatisé (à confirmer pour E2L). Tradeify l'autorise si la stratégie est à toi. Bulenox : non trouvé, et 100 $ par mois si le bot passe par une API tierce sur Rithmic.
5. **NQ en barres de 4 ticks** : box et stops à 1 point près. Le pire cas est toujours pris.
6. Les chiffres « 3 % à 24 % de chance de payout » veulent dire qu'**on perd le prix du compte la plupart du temps**. Une EV de +119 $ sur 153 $ se réalise sur beaucoup de comptes, pas sur un seul.
7. Les valeurs du crédit LIVE Phidias et du compte live supposent qu'on peut le trader sans frais (122 $ par mois « waived »).

---

## 9. Ce que j'en retiens

1. **La cassure de la box US n'a pas d'avantage**, comme les études précédentes sur la même box (p = 0,11 au mieux, rien en validation).
2. **Une petite EV positive peut venir des règles seules**, quand la firme a un drawdown statique qui ne suit pas les payouts, des payouts immédiats et pas de consistance. Parmi les trois firmes lues, seul **Tradeify Miami V2 (10K et 25K)** coche tout.
3. **La meilleure stratégie pour ce genre de règles n'est pas « la plus rentable »**, c'est celle qui coûte le moins (peu de commissions, peu de slippage) avec un risque par trade d'environ 20 à 33 % du drawdown. Les petits risques (≤ 1 %) ne font jamais avancer le compte.
4. Si tu veux aller plus loin : un test pré-inscrit **dédié aux règles**, avec une stratégie de coût minimal (par exemple 1 trade par jour, entrée limite, sortie limite), sur Tradeify Miami 10K / 25K seulement. Et vérifier par écrit avec Tradeify que le retrait quotidien jusqu'au plancher est accepté sans condition cachée.

---

## 10. Fichiers et relance

| Script | Rôle | Durée (cloud, 2 cœurs) |
|---|---|---|
| `p00_engine_sanity.py` | test du moteur sur un prix inventé | 5 s |
| `p01_days.py ES NQ` | box, fenêtre du jour, ATR, nuit, taille de box | 5 s |
| `p02_grid.py <ES\|NQ> <1\|2>` | toute la grille, découverte + validation (slippage 1 ou 2) | < 10 s |
| `p03_discovery.py` | t, test du hasard (2 000 tirages), BH, lissage, blocs, DSR, sélection gelée | 80 s |
| `p04_validation.py` | validation (info) | 30 s |
| `p05_independent_check.py` | recodage à la main | 3 min |
| `p06_montecarlo.py` | EV des comptes Phidias, Tradeify, Bulenox | 9 min |

Les barres viennent de `previous_range/data_cache/` (copiées dans `box_us_open/data_cache/`). Le calcul a tourné dans mon espace cloud, puis les scripts et les résultats ont été copiés sur ton Mac.
