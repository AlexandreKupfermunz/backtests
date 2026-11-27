# Arbitrage prop firm LucidFlex 50K : pre-open box contre opening range 15 min

Projet : `Backtests/prop_arbitrage/`. Date : 27 novembre 2026. Le hold-out (12 mai au 25 novembre 2026) n'a **jamais** été calculé.

## Verdict en 3 lignes

1. **Aucune des deux stratégies n'a d'edge.** Aucune cellule sur 72 ne passe Benjamini-Hochberg. La meilleure (NQ New York, stratégie B) a q = 0,12 en découverte, et son edge disparaît en validation sur le bracket d'éval (+182 $ puis +4 $ par trade).
2. **L'EV par éval achetée vient des RÈGLES, pas de la stratégie** : environ **+115 à +230 $ par éval** selon le compte (sens au hasard, coûts gardés). Le signal réel ne fait pas mieux que 200 stratégies au hasard sur les mêmes jours.
3. **Décision recommandée** : ne pas payer pour la stratégie. Si tu achètes des évals, fais-le comme une loterie à EV positive. Commence par **NQ New York avec 1 NQ** (EV la plus haute, coûts les plus bas), prévois un budget d'au moins 20 à 30 évals, et vérifie d'abord les règles Lucid (section 9).

## 1. Ce qui a été testé

| Compte | Actif | Ouverture | Coupure | Séances (hors hold-out) |
|---|---|---|---|---|
| 1 | NQ | 09:30 New York | 15:55 New York | 549 |
| 2 | NQ Chine | 09:30 Shanghai | 08:45 Bruxelles | 565 |
| 3 | GC | 08:20 New York | 15:55 New York | 549 |
| 4 | CL | 09:00 New York | 15:55 New York | 114 (toutes ses dates) |
| 5 | GC Asie | 09:00 Shanghai | 08:45 Bruxelles | 564 |
| réf. | ES | 09:30 New York | 15:55 New York | 549 |

- NG est remplacé par **GC Asie** : NG n'avait que 29 séances, et son stop éval (0,20 pt) dépassait son range du jour (0,11 pt). L'or a un vrai pic de volume à 09:00 Shanghai (ouverture SGE et SHFE).
- Stratégie A : box des 30 min avant l'ouverture. Stratégie B : range des 15 premières minutes. Ensuite, on prend la première bougie de 5 min qui clôture en dehors, avec une entrée à l'open suivant + 1 tick. Pas de cassure avant ouverture + 2 h = pas de trade : cela arrive 0,2 à 5,8 % des jours selon le compte.
- Découpage (687 séances NY) : découverte jusqu'au 16/07/2025 (343 séances), validation jusqu'au 11/05/2026 (206), hold-out à partir du 12/05/2026 (138, jamais calculé).
- Les jours fériés US sont exclus. Les demi-séances sont coupées 5 min avant la fin.

## 2. Les données en bref

- Exports Sierra en 1 seconde, **heure de Bruxelles** (vérifié par le pic de volume à l'ouverture, y compris pendant les semaines de décalage des changements d'heure).
- Séries continues **back-adjusted** : les écarts en points sont justes, mais les niveaux anciens ne correspondent pas aux vrais prix.
- "1000D" = environ 1 000 jours calendaires, soit environ **700 séances**.
- Détails : `results/data_inventory.md`.

## 3. Edge des stratégies (découverte, tailles gelées)

La taille vient d'une règle écrite avant les résultats et sans P&L : le stop en points doit être le plus proche possible de 50 % du range médian de la fenêtre. Tailles retenues : NQ 1, NQ Chine 4, GC 2, CL 2, GC Asie 2 (4 micros en phase 2), ES 2.

Bracket éval (2 000 $ / 1 200 $). Le taux équitable inclut les coûts.

| Compte | Strat | Trades | Non résolus | Réussite | Équitable | $ / trade | t | Miroir | p hasard | q BH |
|---|---|---|---|---|---|---|---|---|---|---|
| NQ US | A | 343 | 6 % | 67 % | 63 % | +119 | 1,50 | -180 | 0,022 | 0,20 |
| NQ US | B | 335 | 7 % | 69 % | 63 % | +182 | 2,31 | -204 | 0,005 | 0,12 |
| NQ Chine | A | 332 | 6 % | 66 % | 64 % | +61 | 0,75 | -183 | 0,053 | 0,28 |
| NQ Chine | B | 343 | 6 % | 66 % | 64 % | +56 | 0,69 | -126 | 0,109 | 0,37 |
| GC US | A | 342 | 4 % | 62 % | 64 % | -57 | -0,68 | -93 | 0,407 | 0,64 |
| GC US | B | 337 | 3 % | 62 % | 64 % | -47 | -0,55 | -67 | 0,448 | 0,64 |
| GC Asie | A | 347 | 23 % | 64 % | 64 % | -82 | -1,08 | -46 | 0,603 | 0,72 |
| GC Asie | B | 336 | 28 % | 66 % | 64 % | -41 | -0,55 | -72 | 0,413 | 0,64 |
| ES (contrôle) | A | 342 | 7 % | 67 % | 64 % | +98 | 1,23 | -248 | 0,014 | 0,05 |
| ES (contrôle) | B | 340 | 9 % | 68 % | 64 % | +115 | 1,45 | -243 | 0,010 | 0,05 |
| CL (info) | A | 113 | 5 % | 52 % | 64 % | -352 | -2,37 | +222 | 0,983 | - |
| CL (info) | B | 113 | 7 % | 60 % | 64 % | -131 | -0,90 | +74 | 0,794 | - |

Le tableau complet (3 brackets × 3 tailles) est dans `results/p04_edge_discovery.csv`.

Ce qu'il faut retenir :
- **Famille principale (NQ, NQ Chine, GC, GC Asie) : 0 edge sur 72 tests** après Benjamini-Hochberg (alpha 0,10).
- **Indices US (NQ et ES)** : en 2024-2025, on voit un léger effet de continuation de la cassure. ES passe même le seuil sur 7 cellules sur 18. Mais en validation, le bracket éval tombe à +4 $ (NQ) et +48 $ (ES) par trade, sans significativité. C'est une piste à surveiller, pas un edge.
- **Or (US et Asie)** : rien. **CL** : négatif sur 113 séances, mais c'est trop court pour conclure dans un sens ou dans l'autre.
- Le miroir est presque toujours plus mauvais que le hasard, parce que les coûts (environ 2 ticks + commissions) sont payés dans les deux sens.

## 4. Validation (pour information)

| Compte | Strat | $ / trade éval (valid.) | p hasard | $ / trade éval (découv.) |
|---|---|---|---|---|
| NQ US | A | +4 | 0,35 | +119 |
| NQ US | B | +4 | 0,59 | +182 |
| NQ Chine | A | -109 | 0,59 | +61 |
| NQ Chine | B | -149 | 0,67 | +56 |
| GC US | A | -122 | 0,64 | -57 |
| GC US | B | +11 | 0,33 | -47 |
| GC Asie | A | +10 | 0,44 | -82 |
| GC Asie | B | +168 | 0,04 | -41 |

Aucune cellule n'est un "edge confirmé", parce qu'aucune n'avait d'edge en découverte. Deux résultats sont isolés : NQ US A en phase 2 (+49 $, p = 0,005) et GC Asie B (+168 $, p = 0,04). Ce sont des résultats sur une seule période parmi 24 tests, sans edge en découverte : du bruit probable.

## 5. Monte Carlo Lucid (20 000 comptes par cas, blocs de 5 jours)

- **A** = la vraie stratégie, sur les jours de validation.
- **B** = même heure d'entrée, sens au hasard, coûts gardés, sur découverte + validation.
- **C** = comme B, sans aucun coût.

EV par éval achetée = 90 % des payouts − 88,90 $. L'erreur standard est d'environ ±7 à ±13 $.

| Compte | Strat | EV flux A | EV flux B (règles + coûts) | EV flux C (règles seules) | P(éval) B | P(≥1 payout) B |
|---|---|---|---|---|---|---|
| NQ US | A | +384 | **+229** | +227 | 29 % | 6,9 % |
| NQ US | B | +329 | **+215** | +239 | 30 % | 6,6 % |
| NQ Chine | A | +215 | **+189** | +239 | 28 % | 6,2 % |
| NQ Chine | B | +211 | **+164** | +233 | 27 % | 5,7 % |
| GC US | A | +129 | **+166** | +230 | 27 % | 5,8 % |
| GC US | B | +175 | **+167** | +247 | 28 % | 5,6 % |
| CL | A | -35 | **+140** | +224 | 27 % | 5,2 % |
| CL | B | +7 | **+133** | +226 | 27 % | 5,2 % |
| GC Asie | A | +146 | **+115** | +207 | 27 % | 5,2 % |
| GC Asie | B | +530 | **+126** | +195 | 27 % | 5,0 % |

**Pourquoi les règles donnent une EV positive.** L'éval se joue comme un pari en chaîne. Le premier stop (1 950 $) tue presque toujours le compte, car le plancher est alors trop proche. Il faut donc environ 3 gains de suite (1 200 + 1 200 + 600). Sans edge, cela fait environ 0,62 × 0,62 × 0,76 ≈ 29 % de chance, et l'éval dure environ 3 jours. Le funded phase 1 est un autre pari, avec environ 1 950 $ de risque pour 5 100 $ de gain (environ 27 %). Environ 7 % des évals arrivent à un payout, et le premier vaut 2 000 $. Tu paies 88,90 $ pour un ticket qui gagne environ 1 fois sur 14.

**Les coûts** enlèvent de 0 $ (NQ US, 1 contrat) à environ 90 $ (GC Asie, CL) par éval : comparer les flux B et C.

## 6. La stratégie apporte-t-elle quelque chose ? (règles contre stratégie)

L'erreur Monte Carlo ne compte que le bruit des tirages, pas la chance d'avoir eu ces 200 jours de validation. Test plus juste : 200 stratégies au hasard sur **les mêmes jours** (un sens tiré une fois par jour), puis le même Monte Carlo.

| Compte | Strat | EV flux A | EV moyenne au hasard | Intervalle 5-95 % au hasard | p |
|---|---|---|---|---|---|
| NQ US | A | +384 | +204 | -10 à +495 | 0,12 |
| NQ US | B | +329 | +263 | +13 à +606 | 0,32 |
| NQ Chine | A | +215 | +193 | -20 à +459 | 0,40 |
| NQ Chine | B | +211 | +168 | -24 à +443 | 0,35 |
| GC US | A | +129 | +201 | +25 à +474 | 0,63 |
| GC US | B | +175 | +192 | -1 à +469 | 0,52 |
| CL | A | -35 | +135 | -66 à +461 | 0,83 |
| CL | B | +7 | +155 | -69 à +488 | 0,73 |
| GC Asie | A | +146 | +185 | -15 à +475 | 0,55 |
| GC Asie | B | +530 | +176 | -11 à +439 | 0,02 |

- 9 cas sur 10 sont dans le bruit. GC Asie B (p = 0,02) ne survit pas à 10 comparaisons (environ 0,2 après correction), et il était négatif en découverte.
- **Leçon importante** : sur 200 jours, une stratégie au hasard peut donner une EV entre environ 0 et +500 $. Un seul backtest d'EV Lucid ne prouve donc rien.

## 7. Taille de position (sensibilité, après coup)

Même test (flux B et C), avec 1 mini partout et 1 micro en phase 2 :

| Compte | EV B taille gelée | EV B 1 contrat | EV C 1 contrat |
|---|---|---|---|
| NQ US | +229 | +214 | +240 |
| NQ Chine | +189 | +92 | +142 |
| GC US | +166 | +156 | +201 |
| CL | +140 | +72 | +135 |
| GC Asie | +115 | +134 | +191 |

Sans edge, deux choses comptent : que le bracket **se résolve dans la journée** (sinon l'EV des règles baisse, même sans coûts) et que les **coûts** restent bas. La règle "stop ≈ 50 % du range" fait bien ce travail. Seul NQ US a les deux avec 1 contrat.

## 8. Portefeuille des 5 comptes

**Corrélations des P&L journaliers** (bracket éval, stratégie A, découverte + validation) : toutes entre -0,08 et +0,05 entre les comptes. La seule corrélation notable est NQ US / ES = 0,38 (attendu). CL ne peut pas être corrélé aux autres : ses dates tombent dans le hold-out des autres comptes. Il est donc simulé comme indépendant.

**Monte Carlo commun** (les 5 comptes achetés le même jour vivent les mêmes dates) : la corrélation des résultats (payout ou non) reste entre -0,08 et +0,16.

| Cas | EV totale des 5 évals | Écart-type | P(perte totale < 0) | Médiane |
|---|---|---|---|---|
| Stratégie A, flux B (règles) | +813 $ | 2 450 $ | 75 % | -444,50 $ |
| Stratégie B, flux B (règles) | +788 $ | 2 437 $ | 75 % | -444,50 $ |
| Stratégie A, flux A | +808 $ | 2 604 $ | 77 % | -444,50 $ |
| Stratégie B, flux A | +1 246 $ | 3 039 $ | 72 % | -444,50 $ |

**Budget** (évals réparties sur les 5 comptes, flux B, stratégie A) :

| Évals | Coût | P(aucun payout) | P(perte nette) | Gain net moyen | Gain net médian |
|---|---|---|---|---|---|
| 10 | 889 $ | 56 % | 56 % | +1 625 $ | -889 $ |
| 20 | 1 778 $ | 31 % | 31 % | +3 243 $ | +2 787 $ |
| 30 | 2 667 $ | 17 % | 23 % | +4 908 $ | +3 827 $ |

**Anti-hedging** : 0 violation entre les comptes 1 et 2 (NQ), et 0 entre les comptes 3 et 5 (GC). Les fenêtres ne se croisent jamais : Asie de 02:30-03:30 à 08:45 Bruxelles, US à partir de 14:20-15:30.

## 9. Limites

- **Règles Lucid modélisées d'après ton plan**, pas d'après le contrat officiel. À vérifier avant de dépenser : les conditions réelles de payout (minimum, nombre de jours, plafond, délai), si plusieurs comptes peuvent trader le même produit, si un bot et la même stratégie sur plusieurs comptes sont autorisés, et les frais éventuels d'activation. Si les règles changent, l'EV peut changer de signe.
- La valeur du compte après 5 payouts est comptée à 0. Le funded est limité à 750 jours et l'éval à 250 (jamais atteint).
- **CL** : 114 séances, toutes dans la période hold-out des autres comptes. Il n'y a ni conclusion sur l'edge, ni corrélation mesurée.
- **Pire cas** d'exécution : même barre de 1 seconde = stop, gap rempli à l'open + 1 tick. L'objectif est compté comme touché dès que le prix l'atteint (pas besoin de le dépasser), ce qui est un peu optimiste pour les ordres limites.
- **Séries back-adjusted** : les points sont justes, mais pas les niveaux.
- Le Monte Carlo rééchantillonne environ 200 à 550 jours. L'EV d'une période dépend beaucoup de la période (section 6).
- GC Asie : les jours fériés chinois sont gardés (pas de pic à l'ouverture ces jours-là).

## 10. Vérifications faites

- p01 : 38 tests sur des prix inventés, tous OK (stop d'abord, objectif d'abord, même barre, coupure, gap, vente, pas de cassure, limite de 2 h, règles Lucid), plus 3 000 chemins aléatoires où le moteur rapide et le moteur lent donnent le même résultat.
- p06 : le Monte Carlo vectorisé et une version simple compte par compte (qui utilise directement `lib/lucid_rules.py`) donnent exactement le même résultat sur 300 comptes.
- p08 : recodage indépendant sans `lib/` (NQ US, stratégie A, éval, 1 NQ, découverte) : **343 trades sur 343 identiques** (sens, heure, résultat, P&L), soit +40 924,50 $ des deux côtés.

## 11. Prochaines étapes possibles

1. Vérifier les règles Lucid réelles et relancer `p06` si elles diffèrent : `lib/lucid_rules.py` est la seule source de vérité.
2. Si tu veux une piste d'edge, la continuation de cassure sur NQ et ES mérite une étude dédiée, pré-inscrite, avec le hold-out comme test final unique.
3. Ouvrir le hold-out **une seule fois**, quand la configuration finale est gelée.

## Fichiers

- `results/data_inventory.md`, `results/split.json`, `results/preregistration.json`, `results/selection.json`
- `results/p04_edge_discovery.csv`, `results/p05_validation.csv`
- `results/p06_montecarlo.csv`, `results/p06b_random_strategies.csv`, `results/p06c_size_sensitivity.csv`
- `results/p07_portfolio.json`, `results/p08_independent_trades.csv`
- Scripts : `scripts/p00a` à `p08`, bibliothèque : `lib/`
