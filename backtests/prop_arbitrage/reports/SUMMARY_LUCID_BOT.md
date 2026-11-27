# Résumé complet : backtest prop firm Lucid + bots Sierra Chart

Document de reprise pour un nouveau chat. Dernière mise à jour : 28 novembre 2026, 17:35 (Bruxelles).
Auteur du projet : Alexandre (étudiant, projet quant perso).
Ce document remplace toutes les versions précédentes.

---

## 0. Règles de travail (préférences d'Alexandre)

- Répondre dans la langue du message (français ou anglais). Première ligne de chaque réponse : "Alexandre".
- Pas de tirets longs (em dash). Phrases simples et courtes.
- Code écrit par Claude : if/else explicites style Java, **pas de ternaires**, pas de one-liners condensés. Dossiers clairs.
- **Ne jamais modifier `data/`** (lecture seule).
- **Hold-out (2026-05-12 au 2026-11-25) jamais calculé.** On l'ouvre une seule fois, à la toute fin, avec une config figée. En Replay : dates **avant le 12 mai 2026**.
- Règles Lucid dans une seule source de vérité : `lib/lucid_rules.py` (Python), `sierra_bot/src/lucid_core.h` (C++).
- Fuseaux toujours via zoneinfo ou les règles DST codées et testées, jamais d'offset écrit à la main.
- Alexandre a 10 à 15 min par jour. Check le matin entre 10 h et 12 h (Bruxelles).
- Il veut un bot **le plus simple possible**, et des réponses honnêtes (dire quand une optimisation ne généralise pas).
- Il écrit parfois en anglais : répondre alors en anglais simple.
- Autres docs du Project : `claude/PROMPT_NTFY_HEARTBEAT.md` (prompt prêt à coller pour installer ntfy + healthchecks).

---

## 1. Contexte et objectif

- "Arbitrage prop firm" : acheter des évals **LucidFlex 50K** (88,90 $ dans le modèle ; option DLL ON environ 15 $ moins chère que DLL OFF). Les règles Lucid donnent une EV positive même sans edge.
- **Décision actuelle : 4 comptes, NQ et GC seulement** (CL et NG abandonnés, ES n'est qu'un contrôle) :

| Bot | Actif | Ouverture | Coupure | Contrats EVAL / P1 / P2 |
|---|---|---|---|---|
| NQ_US | NQ (P2 : MNQ) | 09:30 New York | 15:55 New York | 1 / 1 / 1 |
| NQ_ASIA | NQ (P2 : MNQ) | 09:30 Shanghai | 08:45 Bruxelles | 4 / 4 / 4 |
| GC_US | GC (P2 : MGC) | 08:20 New York | 15:55 New York | 2 / 2 / 2 |
| GC_ASIA | GC (P2 : MGC) | 09:00 Shanghai | 08:45 Bruxelles | 2 / 2 / 4 |

- Les tailles viennent du pré-enregistrement (`results/selection.json`), pas du P&L.
- Les sessions US et Asie d'un même produit ne se chevauchent jamais : pas de risque de hedging entre comptes.
- Alexandre a confirmé : **4 minis max** en LucidFlex 50K funded (pas de limite à 2 minis au départ).

---

## 2. Stratégie

- **Stratégie A = pre-open box** : box = plus haut / plus bas des 6 bougies de 5 min avant l'ouverture.
- Entrée : première bougie de 5 min qui **clôture** hors de la box, entrée à l'open suivant (+1 tick de slippage dans le backtest). Limite : ouverture + 120 min. Un trade par jour.
- Stop et objectif dépendent de **l'état du compte Lucid**, pas de la stratégie.
- La stratégie B (opening range 15 min) a été testée puis abandonnée.

---

## 3. Données

- Exports Sierra en barres de **1 seconde**, heure **Europe/Brussels**, séries continues **back-adjusted** (écarts en points justes, niveaux non).
- NQ, ES, GC : environ 700 séances (687 jours NY). Split : découverte 343 (jusqu'au 2025-07-16), validation 206 (jusqu'au 2026-05-11), hold-out 138.
- ⚠️ **CL : ses 114 séances (16 juin au 25 nov 2026) sont toutes dans la période du hold-out.** Le premier backtest de CL a donc utilisé du hold-out. CL est abandonné de toute façon.
- Zip jamais extrait : parquet dans `data_cache/` (+ `book_*.npz`, `days_*.csv` par compte et stratégie).

---

## 4. Moteur de backtest (pessimiste)

- Prix en ticks entiers. Stop et objectif dans la même seconde = stop.
- Stop possible dès la barre d'entrée, objectif seulement à partir de la suivante.
- Stop : 1 tick de slippage, rempli à l'open en cas de gap. Objectif : limite sans slippage. Coupure forcée + 1 tick.
- Commissions par côté : NQ 1,75 $, GC 2,30 $, CL 2,00 $, MNQ 0,50 $, MGC 0,80 $ (confirmées par Alexandre pour NQ, GC, CL).
- Max 4 minis ou 40 micros. `TradeBook.query(rows, stop_ticks, target_ticks)` donne le résultat de n'importe quel bracket (records MAE/MFE + recherche binaire).

---

## 5. Règles LucidFlex 50K (vérifiées)

**Drawdown** : plancher = plus haute clôture EOD - 2 000 $. Bloqué à 50 100 $ dès une clôture à 52 100 $ ou plus (et après un payout).

**Éval** : objectif +3 000 $, consistance 40 % (meilleur jour <= 40 % du profit). Pas de minimum de jours.

**Daily Loss Limit (DLL)** : option choisie à l'achat. DLL ON = 1 200 $ sur le 50K, en éval ET en funded. **Soft breach** : le compte reste valide, mais plus de trading jusqu'à la session suivante. On ne sait pas encore si Lucid liquide la position ouverte ni si le P&L latent compte (à vérifier par Alexandre).

**Payouts LucidFlex (page officielle "LucidFlex Payouts", 28 juillet 2026, collée par Alexandre)** :
1. **5 jours séparés avec au moins +150 $** (50K) dans le cycle. Le compteur repart à zéro après chaque payout approuvé.
2. **Profit net positif sur le cycle** (même 1 $).
- Montant : minimum 500 $, maximum **50 % du profit, plafonné à 2 000 $** sur le 50K (le plafond n'augmente pas).
- 5 payouts maximum, ensuite le compte passe en live. Split 90 / 10. Pas de buffer. Pas de fenêtre fixe, argent sous 2 jours ouvrés.
- ⚠️ "Si un trade fait passer le solde sous le montant requis avant le traitement du payout, la demande peut être refusée." Donc : **Phase = STOP** sur le bot pendant le traitement du payout.
- Il n'y a **pas de minimum de jours de trading**. Seuls les 5 jours en profit comptent. (Alexandre a cru le contraire, puis la page a confirmé les 5 jours à +150 $.)

**Autres** : bots autorisés, mais le trader est responsable. HFT et microscalping interdits. Hedging interdit, y compris entre comptes. Sierra Chart accepté.

---

## 6. Politique de trading (backtest = bot)

Formule commune (`lib/montecarlo_v2.bracket_one` = `lucid::ComputeBracket`, testées identiques sur 20 000 états) :
- risque = min(solde - plancher - 50, risque de la phase, DLL - buffer) ; DLL 1 200, buffer 100, donc 1 100 $ max ;
- stop_ticks = floor((risque - commissions) / valeur du tick) - 1 ;
- objectif_ticks = floor((objectif + commissions) / valeur du tick), ou ceil((manque + commissions) / valeur du tick) si le manque est plus petit (objectif net).

**Config figée actuelle (`results/policy_final.json`)** :
- **EVAL** : risque 1 100 $, objectif 1 200 $ (cap à cause de la consistance 40 %), minis. Exemple 1 NQ au départ : stop 218 ticks (54,5 pts, perte max 1 098,50 $), objectif 240 ticks (60 pts, gain 1 196,50 $).
- **FUNDED_P1** : risque 1 100 $, objectif = tout ce qui manque pour 55 100 $ (input 10 000 = toujours le manque), minis. Le plancher se bloque à 50 100 $ en chemin.
- **FUNDED_P2** : micros, risque 300 $, objectif 300 $ net. Exemple 1 MNQ : stop 597 ticks, objectif 602 ticks. Payout quand Lucid dit éligible.
- P1 et P2 sont **nos** étiquettes (même compte Lucid). Lucid compte les jours à +150 $ quelle que soit la "phase".

Pourquoi pas le max de contrats : le risque en $ est fixé, donc plus de contrats = stop plus serré en points (dans le bruit) et commissions x4, sans gain d'EV. La grille donnait 1 contrat comme meilleur en éval presque partout.
Pourquoi des minis en éval/P1 : pour la même exposition, 10 MNQ coûtent environ 3 fois plus de commissions que 1 NQ. Les micros servent seulement en P2 (300 $ de risque, sinon le stop serait à 15 points sur 1 NQ).

---

## 7. Pipeline Python

Dossier Mac : `~/Desktop/Coding/Personal/Quant/Backtests/prop_arbitrage/` (`Backtests` avec un s). Claude y accède via le dossier connecté (device bridge) ; Python 3.10 dans la VM (pas de pyarrow, mais les `.npz` et `.csv` suffisent).

**`lib/`** : `config.py`, `data_loader.py`, `bars.py`, `timezones.py`, `accounts.py`, `contracts.py`, `lucid_rules.py` (+ `DLL_ENABLED`, `DAILY_LOSS_LIMIT`, `DLL_BUFFER`, `dll_risk_cap()`), `bracket.py`, `signals.py`, `sessions.py`, `grid.py`, `evaluate.py`, `stats.py`, `montecarlo.py` (v1, gardé intact pour les anciens résultats), `cases.py`,
**`policy.py`** (PhasePlan avec `refill`, Policy, `old_policy`, `load_optimized`), **`montecarlo_v2.py`** (CaseV2 avec commissions paramétrables, `bracket_one`, `brackets` vectorisé, `simulate` par étape avec `start_phase` / `stop_at_phase`, compteur de DLL touchés).

**`scripts/`** : p00a à p08 (premier backtest, voir section 8), puis :
- `p09a_test_v2.py` : tests v2 (bracket vectorisé == scalaire, perte <= DLL - buffer, simulate == compte simple sur 300 comptes). Tous OK.
- `p09_dll_optimize.py <COMPTE>` : grilles sur la découverte, flux B (éval 120 configs, P1 112, P2 80). Sorties `results/p09/`.
- `p09b_select.py` : règle commune par étape -> `results/policy_dll.json`.
- `p10_dll_montecarlo.py` : 20 000 comptes, 3 politiques x 4 pools -> `results/p10_dll_montecarlo.csv`, `p10_net_per_eval.npz`.
- `p11_p2_variants.py` : variantes de la phase 2 -> `results/p11_p2_variants.csv`. Plus `results/p11b_p2_small_brackets.csv` (160/160 à 500/500, calculé en ligne).
- `p12a_test_v3.py` : tests de `lib/montecarlo_v3.py` (legacy == v2 compte par compte, v3 == compte à la main sur 600 comptes). Tous OK.
- `p12_funded_grid.py <COMPTE> <n> <POOL>` : 192 politiques funded, comptage corrigé -> `results/p12/<COMPTE>_<POOL>.csv`. Un pool par appel (moins de 180 s).
- `p12b_select.py` : synthèse -> `results/p12/summary_*.csv`.

**`lib/montecarlo_v3.py`** : funded seul, comptage Lucid correct (jours à +150 $ dès le début du funded, premier cycle depuis 50 000 $), `FundedPolicy` (goal_profit, after_payout P1/P2, payout_when P2_ONLY/ANY, min_payout, legacy). EV par éval = 0,9 x P(éval) x E[payouts | funded] - 88,90 (P(éval) calculé une fois avec v2).

**Rapports** : `reports/REPORT_PROP_ARBITRAGE.md` (premier backtest), `reports/REPORT_DLL.md` (DLL, optimisation, P2), `reports/REPORT_P12_FUNDED.md` (comptage corrigé, après payout).

Méthode stat : pré-enregistrement, test miroir, direction aléatoire, Benjamini-Hochberg, Monte Carlo avec bootstrap par blocs de 5 jours. Flux A = vrai signal, B = sens au hasard avec coûts, C = sans coûts. Même graine pour toutes les variantes d'un cas.

---

## 8. Résultats

**Premier backtest (sans DLL)** : aucun edge (0 test sur 72 ne passe BH). L'EV vient des règles Lucid. P(éval) environ 29 %, P(au moins 1 payout) 5 à 7 %. 5 évals : EV environ +800 $, mais P(total < 0) environ 75 %.

**Avec DLL (p10, validation, flux B, EV par éval)** :

| Compte | Ancien sans DLL | Ancien + DLL | Optimisé + DLL |
|---|---|---|---|
| NQ US | 200 | 209 | 254 |
| NQ Chine | 167 | 229 | 152 |
| GC US | 192 | 167 | 180 |
| GC Asie | 144 | 107 | 128 |
| ES (contrôle) | 142 | 159 | 117 |
| Moyenne | 169 | 174 | 166 |

- **Le DLL ne coûte presque rien.** 5 évals : EV environ +870 $, P(total < 0) environ 73 %.
- **L'optimisation ne généralise pas** : elle gagne en découverte, pas en validation (paysage plat). Config retenue = **ancienne config + DLL** (pré-enregistrée, aussi bonne).
- Optimum trouvé (pour info, `policy_dll.json`) : éval 1 100 / 1 200, P1 1 100 / tout le manque, P2 600 / 200 micros.

**Phase 2 (p11 et p11b, moyenne NQ US, NQ Asie, GC US, GC Asie, EV par éval)** :

| Variante P2 | B validation | B découverte | A validation |
|---|---|---|---|
| micros 300 / 300 (actuel) | 175 | 157 | 187 |
| minis, risque 1 100, viser 55 100 | 178 | 151 | 172 |
| minis, risque 600, viser 55 100 | 167 | 132 | 191 |
| micros, risque 300, viser 55 100 | 221 | 153 | 256 |
| micros 160 / 160 | 173 | 145 | 155 |
| micros 200 / 200 | 181 | 155 | 154 |
| micros 500 / 500 | 190 | 164 | 224 |

- La forme du bracket en P2 change très peu l'EV (environ ±5 $ d'erreur). Un compte arrivé en P2 touche environ 2,5 à 3 payouts en moyenne.
- Pourquoi : le montant du payout = 50 % du profit au-dessus de 50 000 $, quelle que soit la taille des trades. Sans edge, des trades plus petits ne rendent pas le cycle plus souvent positif. 160/160 laisse aussi une marge de seulement 10 $ au-dessus des 150 $.
- "Micros, viser 55 100" gagne en validation mais pas en découverte : pas retenu.
- ~~Le backtest remettait le compteur à zéro en entrant en P2~~ : **corrigé en p12** (`montecarlo_v3`).

**p12 (comptage corrigé, moyenne des 4 comptes, EV par éval)** :

| | B découverte | B validation | A validation |
|---|---|---|---|
| Politique actuelle, ancien comptage | 151 | 181 | 195 |
| Politique actuelle, comptage corrigé | 166 | 199 | 202 |
| Après payout : revenir en P1 (diff) | -4,3 | -1,3 | -12,8 |
| Un seul mode funded, minis refill (diff) | -19 | -18 | -28 |
| Micros 500/500 en P2 (diff) | +0,2 | +7,2 | +30,3 |

- Erreur Monte Carlo des différences : environ ±1 $ (appariées, 40 000 comptes funded).
- **Après un payout : rester en P2.** Revenir en P1 perd dans les 3 pools.
- **Un seul mode funded : abandonné** (perd partout).
- Micros 500/500 : égal en découverte, signe différent selon le compte : pas retenu. Objectif 6 100 : idem.
- Payout dès que Lucid dit éligible = identique à "seulement en P2". Attendre un payout plus gros (1 500 ou 2 000) : pire.
- Premier payout vers le jour 10 du funded. P(au moins 1 payout | funded) environ 25 %.

---

## 9. Les bots Sierra Chart (version simplifiée, actuelle)

**Environnement** : Windows, Sierra Chart x64, PC allumé 24/7, charts à l'heure de New York, barres 5 min, session 24 h. Le bot ne lit pas le solde Lucid : il l'estime depuis ses fills, Alexandre corrige le matin.

**Fichiers** (`prop_arbitrage/sierra_bot/`) :
- `src/LucidBots.cpp` (environ 1 300 lignes) : **une DLL, 4 studies** `scsf_Lucid_NQ_US`, `scsf_Lucid_NQ_ASIA`, `scsf_Lucid_GC_US`, `scsf_Lucid_GC_ASIA`, toutes appellent `RunBot(sc, config)`. 8 sections : 1 config fixe (fiches `BotConfig` + risques/objectifs RISK_EVAL, TARGET_EVAL, RISK_P1, TARGET_P1, RISK_P2, TARGET_P2), 2 réglages, 3 état, 4 outils, 5 signal, 6 ordres et fin de trade, 7 boucle, 8 les 4 studies.
- `src/lucid_core.h` : dates, fuseaux NY / Shanghai / Bruxelles avec DST, sessions (`BuildSession`, `SelectSession`), jours fériés et demi-séances US (coupure 13:10 NY), `BracketParams` + `ComputeBracket(phase, solde, plancher, tick_value, commission, params)`, `UpdateFloorEndOfDay`, `EvalPassed`.
- `tests/test_core.cpp`, `tests/make_reference.py` (sessions 2024-2035 vs zoneinfo, brackets vs `montecarlo_v2`, DLL ON et OFF), `tests/mock/sierrachart.h` (faux en-tête pour la syntaxe), `tests/compare_replay.py` (compare `log_<BOT>_REPLAY.csv` aux `days_<COMPTE>_A.csv`).
- `old/LucidBot_v1.cpp` : ancien bot (31 réglages, anti-hedging, roll, KILL, alertes), à ne plus utiliser.
- `README.md` : installation, réglages, Replay, routine.

**Les 11 réglages de chaque study** :

| # | Réglage | Défaut |
|---|---|---|
| 1 | Bot actif | Non |
| 2 | Ordres réels (Non = simulation / Replay) | Non |
| 3 | Phase Lucid (EVAL, FUNDED_P1, FUNDED_P2, STOP) | EVAL |
| 4 | Solde Lucid | 50 000 |
| 5 | Plancher Lucid | 48 000 |
| 6 | Commission mini par côté | NQ 1,75 / GC 2,30 |
| 7 | Commission micro par côté | MNQ 0,50 / MGC 0,80 |
| 8 | Daily Loss Limit (0 = pas de DLL) | 1 200 |
| 9 | Buffer sous le DLL | 100 |
| 10 | Topic ntfy (rapport du matin) | vide = rien |
| 11 | URL heartbeat healthchecks.io | vide = rien |

- Changer la phase, le solde ou le plancher : le bot reprend ces valeurs et se débloque.
- Le bot **se bloque tout seul** (ligne 5 en orange) : éval réussie, phase 1 réussie (55 100 $), compte cassé, P&L illisible.
- Gardé : contrôle 5 min, heure NY, bon symbole mini/micro selon la phase, valeur du tick, position sans stop 15 s -> sortie, coupure avec réessai toutes les 5 s, état sur fichier (`state_<BOT>.txt`, et `state_<BOT>_REPLAY.txt` à part en Replay), journal `log_<BOT>.csv`.
- Supprimé : anti-hedging, roll, fichier KILL, alertes à chaque événement, suivi des payouts et jours valides, contrôle du nom du compte.
- ntfy : seulement un rapport à 10 h Bruxelles, une notif par bot (phase, solde, plancher, dernier trade, OK ou BLOQUÉ + raison). Pas d'alerte immédiate (Alexandre a refusé de l'ajouter). Sans ntfy ni heartbeat : il regarde les 4 charts chaque matin.
- **Un bot = un seul chart** (sinon deux charts écrivent dans le même fichier d'état).
- Texte sur le chart : ligne 1 bot / phase / mode / solde / plancher ; ligne 2 box, limite, coupure (heure NY) ; ligne 3 contrats, stop, objectif ; ligne 4 état du jour ; ligne 5 "Pret a trader" ou "Bloque : raison".
- Vérifications : syntaxe OK avec le mock (`-Wall -Wextra`, aucun warning), `test_core` : tous les tests passent. **Compilé avec succès dans Sierra (Remote Build) le 28 nov 2026**, avec le fichier unique `build/LucidBots.cpp`.
- Nombre de contrats : fixé par le bot (`OrderQuantity` = taille de la phase, `MaximumPositionAllowed` = même taille). Alexandre ne choisit que le symbole du chart.
- Passage au micro : manuel, une fois par compte, quand le bot se bloque à 55 100 $ (symbole micro du même mois + Phase = FUNDED_P2). Après un payout on reste en P2 (micro).
- ntfy : le rapport ne contient rien sur les payouts ni les jours à +150 $. Décision d'Alexandre : regarder le dashboard Lucid, ne pas l'ajouter au bot.
- Heartbeat toutes les 300 s, rapport ntfy une fois par jour dès 10 h Bruxelles, les deux coupés en Replay. `sc.UpdateAlways = 1` : la study tourne même sans données. Le heartbeat prouve que Sierra tourne et que le PC a internet, pas que les données arrivent ni que le compte broker est connecté.
- ⚠️ **Fichiers d'état et journaux = nom du bot seulement** (`state_<BOT>[_REPLAY].txt`, `log_<BOT>[_REPLAY].csv`), pas le compte. Deux charts du même bot (ex. 3 chartbooks EVAL / P1 / P2 en Replay) écrivent dans les mêmes fichiers. Solution actuelle : un chartbook à la fois, et déplacer les fichiers entre deux runs. Option proposée (non faite) : ajouter le compte au nom du fichier (2 lignes).
- Avant de relancer un Replay à une date plus ancienne : déplacer `state_<BOT>_REPLAY.txt` et `log_<BOT>_REPLAY.csv`, sinon le bot rejoue les mêmes jours et compte le P&L deux fois.
- Ne jamais mettre 0 dans le réglage 5 (plancher) : toujours le plancher Lucid réel.
- Fichiers envoyés à Alexandre dans le chat : `LucidBots.cpp`, `lucid_core.h`, `README.md`, puis (28 nov) `build/LucidBots.cpp` (fichier unique pour le Remote Build).
- Claude ne peut pas compiler pour Sierra : pas de Windows, et sierrachart.com est bloqué par le réseau de la VM (donc pas de vrais en-têtes ACSIL). Options : Alexandre fait le Remote Build ; ou il copie les `.h` de `C:\SierraChart\ACS_Source\` dans le dossier Mac (ou autorise sierrachart.com dans les réglages) et Claude vérifie avec MinGW contre les vrais en-têtes.

**Installation** : copier **seulement `build/LucidBots.cpp`** (fichier unique fabriqué par `tools/make_single_file.py`, qui colle `lucid_core.h` dedans, car le Remote Build n'envoie que le .cpp) dans `C:\SierraChart\ACS_Source\`, supprimer l'ancien `LucidBot.cpp`, Analysis > Build Custom Studies DLL > Remote Build. Chart : contrat en cours, 5 min, fuseau NY (chart + global), session 24 h, Trade Account = compte Lucid, auto trading ON. Add Custom Study > LucidBots > Lucid <BOT>.

**Replay** : Trade Simulation Mode ON, réglage 2 = Non, dates avant le 12 mai 2026 (ex. 3 mars 2025 08:00 NY), 60x max. Attendu NQ_US : box 09:00-09:30, stop 218 ticks, objectif 240 ticks, coupure 15:55. Puis `python3 sierra_bot/tests/compare_replay.py ".../log_NQ_US_REPLAY.csv" NQ_US`. Tester un redémarrage pendant un trade. Tester NQ_ASIA (box 20:00-20:30 NY en hiver, coupure 02:45 NY).

**Routine du matin** : comparer solde / plancher au dashboard Lucid et corriger 4 et 5 ; si bloqué, faire ce que dit la raison ; payout : dès que Lucid dit éligible, Phase = STOP, demander sur Lucid, attendre le traitement, entrer le nouveau solde (et plancher 50 100), remettre FUNDED_P2 (on reste en P2 après un payout) ; roll : changer le symbole (NQ : mars, juin, sept, déc ; GC : tous les 2 mois).

---

## 10. Tests en Replay (28 nov 2026)

**Données disponibles dans le Sierra d'Alexandre** :
- NQ mini : à partir du 01/02/2026 (validation, pas de hold-out) -> Replay OK jusqu'au 11/05/2026.
- GC : seulement à partir du 29/07/2026 = hold-out -> **pas de Replay GC** (vérifier le GC en simulation temps réel).
- MNQ (micro) : seulement à partir du 14/11/2026. Du 16 au 25 nov = hold-out, à ne pas rejouer. Jours libres : séances Asie du 26 et 27 nov (Shanghai), NQ_US 26 nov (Thanksgiving, pas de séance) et **27 nov (demi-séance, coupure 13:10 NY)**.

**Setup** : 3 chartbooks avec les 4 bots (Sim1 = EVAL, Sim2 = FUNDED_P1, Sim3 = FUNDED_P2), contrat continu conseillé. P2 doit partir de 55 100 / 50 100 sur MNQ / MGC. Charts GC en Bot actif = Non pendant le Replay NQ.

**Heures NY attendues (NQ_ASIA)** : hiver box 20:00-20:30, limite 22:30, coupure 02:45 ; semaine 9-13 mars 2026 (US été, Europe hiver) box 21:00-21:30, limite 23:30, coupure **03:45** ; après le 29 mars box 21:00-21:30, coupure 02:45. NQ_US : box 09:00-09:30, limite 11:30, coupure 15:55.

**Valeurs ligne 3 au départ** : EVAL/P1 NQ_US 218 / 240 ticks, NQ_ASIA 53 / 60 ticks (P1 : objectif = tout le manque, ex. 1 021 ticks NQ_US, 256 ticks NQ_ASIA). P2 : NQ_US 1 MNQ 597 / 602 ticks, NQ_ASIA 4 MNQ 147 / 152 ticks.

**Résultats EVAL (fenêtres févr., mars, avril 2026) et P1 (2 au 10 févr.)** :
- `compare_replay.py` : **NQ_US 9 / 9 identiques, NQ_ASIA 20 / 20 identiques** (jour, sens, heure d'entrée). Logs copiés dans `sierra_bot/tests/replay_logs/`.
- Presidents Day (16 févr.) : NQ_US ne trade pas, NQ_ASIA trade le soir. Vendredi saint (3 avr.) : NQ_US ne trade pas.
- Brackets conformes à la formule (stop réduit près du plancher : 41, 42, 43, 47, 169 ticks ; objectif = manque : 28 ticks en EVAL, 1 240 / 311 / 350 / 305 ticks en P1).
- Blocages vus : éval réussie (53 090 $), compte cassé (47 992 $), phase 1 réussie (+5 101,50 $ et +5 106 $), "plancher trop proche pour un stop" (solde 48 058 $, marge 8 $ : compte mort, nouvelle éval).
- Stop de 2 ticks quand la marge est minuscule (82 $) : logique (ticket de loterie, l'argent restant ne vaut rien sinon), comme le backtest. Garder en tête la règle anti-microscalping de Lucid.
- Fills du simulateur Sierra : 1 à 5 ticks mieux ou moins bien que le backtest. Normal.
- Ligne EN POSITION parfois absente quand entrée et stop arrivent entre deux mises à jour : P&L quand même lu correctement.

**Questions ouvertes** : NQ_US n'a rien fait du 9 au 13 mars en EVAL (le chart tournait-il ?) ; pas de trade NQ_ASIA le jeudi 2 avril au soir alors que le backtest en a un (Replay sans doute lancé plus tard) ; **la coupure n'a encore jamais servi** (tous les trades ont touché stop ou objectif) ; test de redémarrage pendant un trade pas encore fait.

---

## 11. Où on en est (28 nov 2026, 17:35)

**Décidé** : politique funded inchangée (P1 minis jusqu'à 55 100 $, puis P2 micros 300 / 300, payout dès que Lucid dit éligible, rester en P2 après un payout). Aucun changement de code dans le bot. Le bot compile dans Sierra.

**Prochaines étapes** :
1. Replay P2 (chartbook 3, MNQ) à partir du mercredi 25 nov 18:00 NY : séances Asie du 26 et 27 nov, NQ_US Thanksgiving et demi-séance du 27 nov (coupure 13:10). Envoyer les logs à Claude : vérification des heures, brackets, P&L (pas de backtest après le 25 nov ; pour le sens, il faut un export 1 s du NQ de ces jours).
2. Test de redémarrage de Sierra pendant un trade.
3. À partir du dimanche 29 nov au soir : **simulation en temps réel 1 à 2 semaines** des 4 bots (Trade Simulation Mode ON, Ordres réels = Non). Teste aussi le GC, la coupure, ntfy et le heartbeat (prompt `claude/PROMPT_NTFY_HEARTBEAT.md`).
4. Ensuite seulement : acheter les évals et passer en réel.

**À vérifier par Alexandre** : comportement exact du DLL (liquidation de la position ouverte ? P&L latent compté ?) ; définition du microscalping chez Lucid.

**Plus tard (non demandé)** : ouvrir le hold-out une seule fois, à la toute fin, avec la config figée (NQ_US, NQ_ASIA, GC_US, GC_ASIA). CL ne peut plus être testé proprement.
