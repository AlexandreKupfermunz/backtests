# p12 : politique funded avec le compteur de jours corrigé

28 novembre 2026. Hold-out non utilisé. Comptes : NQ_US, NQ_ASIA, GC_US, GC_ASIA.

## 1. Correction du backtest

Nouveau simulateur `lib/montecarlo_v3.py` (v2 gardé intact) :
- un jour à +150 $ compte dès le début du funded, en P1 comme en P2 (comme Lucid) ;
- le premier cycle commence à 50 000 $ (v2 le faisait commencer à l'entrée en P2) ;
- le compteur repart à zéro seulement après un payout.

Tests (`scripts/p12a_test_v3.py`, tous OK) :
- v3 en mode legacy == v2, compte par compte, sur 3 comptes et 2 flux ;
- v3 == un compte simulé à la main jour par jour, sur 600 comptes et 3 politiques.

Méthode : l'éval ne change pas, donc P(éval) est calculé une fois (100 000 évals, v2).
La partie funded est simulée seule (40 000 comptes funded par cas). Même graine pour toutes
les variantes d'un pool : les différences sont appariées et très précises.
EV par éval = 0,9 x P(éval) x E[payouts | funded] - 88,90 $.

## 2. Effet de la correction (politique actuelle, moyenne des 4 comptes)

| | B découverte | B validation | A validation |
|---|---|---|---|
| Ancien comptage | 151 | 181 | 195 |
| Comptage corrigé | 166 | 199 | 202 |

Le premier payout arrive vers le jour 10 du funded (avant : vers le jour 28).

## 3. La question : après un payout, revenir en P1 ou rester en P2 ?

Différence vs "rester en P2", $ par éval (± erreur Monte Carlo) :

| | B découverte | B validation | A validation |
|---|---|---|---|
| Revenir en P1 | -4,3 ± 0,8 | -1,3 ± 0,8 | -12,8 ± 0,8 |

**Rester en P2.** Revenir en P1 perd dans les 3 pools. C'est petit, mais le signe est stable.
(Par compte, GC_ASIA préfère P1, les 3 autres P2 : on garde une règle commune.)

## 4. Optimisation (192 variantes)

Réglages : objectif P1 (3 100 à 6 100), après payout (P1 / P2), quand demander
(seulement en P2 / dès que Lucid dit éligible), montant minimum (500 à 2 000),
P2 (micros 300/300, micros 500/500, minis refill).

- Meilleure sur la découverte : la politique actuelle (payout dès qu'éligible : +0,4 $, identique).
- Micros 500/500 : égal en découverte (+0,2), mieux en validation (+7 en B, +30 en A),
  mais le signe change selon le compte. Pas retenu : ça ne se voit pas en découverte.
- Objectif 6 100 : pire en découverte, mieux en validation. Pas retenu.
- Attendre un payout plus gros (min 1 500 ou 2 000) : pire en B partout.
- Objectif 3 100 : nettement pire partout.
- **Un seul mode funded (minis refill) : -18 à -28 $ par éval dans les 3 pools.** Abandonné.
- Corrélation des rangs découverte / B validation 0,74, découverte / A validation 0,39.

## 5. Décision

Politique funded inchangée (`policy_final.json`) :
- P1 : minis, risque 1 100 $, viser 55 100 $ ;
- P2 : micros 300 / 300 ;
- payout dès que Lucid dit éligible (même en P1, c'est rare) ;
- après un payout : **rester en P2**.

Aucun changement de code dans le bot.

Fichiers : `lib/montecarlo_v3.py`, `scripts/p12a_test_v3.py`, `scripts/p12_funded_grid.py`,
`scripts/p12b_select.py`, `results/p12/`.
