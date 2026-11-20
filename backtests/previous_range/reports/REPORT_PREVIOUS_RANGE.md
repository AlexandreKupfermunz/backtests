# Previous range : à l'ouverture, le prix retourne-t-il dans la range de l'ancienne ouverture ? (20 novembre 2026)

Dossier : `Backtests/previous_range/` (scripts `p00` à `p08`, code commun dans `lib/`).
Pré-inscription : `results/preregistration.json` (22:43, avant tout résultat). Sélection gelée à 23:00 (`selection.json`). Aucun amendement.
Calendrier : découverte 26/02/2024 → 25/08/2025, validation 26/08/2025 → 23/06/2026, hold-out 24/06 → 17/11/2026 **jamais ouvert**.
Coûts : 1 tick du micro par ordre au marché ou stop, commission 1,50 $ par micro aller-retour (BTC 3,50 $). Résultats en ticks, puis en $ pour 1 micro.

---

## 1. Le verdict

**Non. Le prix ne retourne pas plus souvent vers la range de l'ancienne ouverture qu'il ne s'en éloigne. Aucune façon de trader l'idée ne tient.**

- **Le test direct** : quand le prix est hors de l'ancienne range à l'ouverture, il touche cette range avant la fin de la session dans **37,2 %** des cas. Mais il touche le niveau à la même distance **de l'autre côté** dans **37,2 %** des cas aussi. Celui qui est touché en premier : la range dans **50,1 %** des cas. C'est exactement le hasard.
- **235 224 réglages** (4 actifs × 3 ouvertures × 54 signaux × 363 sorties) : 1 197 ont un t > 2, le hasard en donne 633 en médiane. **p = 0,20.** Aucune des 12 cellules ne passe Benjamini-Hochberg.
- **Validation** : les 3 meilleurs réglages (tous à New York) perdent : −44 $, −34 $ et −5 $ par trade et par micro. Et sur les 1 197 réglages avec t > 2 en découverte, **seulement 8,5 % restent positifs en validation**, aucun avec t > 2.
- Sur CL, 6E et RTY (peu de données), les mêmes réglages ne font rien non plus.

---

## 2. Ce qui a été testé

**Actifs.** NQ, ES, GC, BTC pour la recherche (environ 700 ouvertures par session et par actif). CL et 6E n'ont des données que depuis juin 2026, RTY depuis septembre : ils servent seulement à tester les réglages gelés.

**Ouvertures** (heure locale, converties chaque jour en heure de New York) :
- Asie : Chine 09:30 Pékin (flat 14:55 Pékin) ;
- Europe : Londres 08:00, = Francfort 09:00 (flat 13:25 Londres) ;
- New York : 09:30 (flat 15:55).

**La range de l'ancienne ouverture** = plus haut / plus bas des L premières minutes (L = 15, 30 ou 60) :
- **même session, la veille** (le NY d'hier pour le NY d'aujourd'hui) ;
- **la session d'avant** (NY ← Europe du jour, Europe ← Asie, Asie ← NY de la veille).

**Entrée** (vers la range : short si le prix est au-dessus, long s'il est au-dessous) :
- **à l'ouverture** ;
- **après l'ouverture** (à la fin des L premières minutes) ;
- **sur cassure** : la range du jour est entièrement au-dessus (au-dessous) de l'ancienne, on attend la cassure de son plus bas (plus haut) ;
- avec une distance minimum au bord de la range : 0, 0,1 D ou 0,25 D (D = range moyen des 20 derniers jours).

**363 sorties** : objectif au bord de la range, à son milieu, à son autre bord, à 25 / 50 / 75 % du chemin, à 0,05 / 0,1 / 0,2 / 0,3 D, ou aucun ; stop à 0,05 à 0,5 D, à 0,5 / 1 / 2 / 3 fois l'objectif, derrière la range du jour, ou aucun ; sortie au flat, après 60 min ou après 120 min.

Données : NQ en barres range de 4 ticks, les autres en barres range de 1 tick. Le moteur est le même que dans les études précédentes (stop d'abord si stop et objectif dans la même barre, objectif rempli seulement si le prix le dépasse de 1 tick).

---

## 3. Le test direct : la range attire-t-elle le prix ?

Pour chaque ouverture où le prix est hors de l'ancienne range (modes "à l'ouverture" et "après") : d = distance au bord de la range. On regarde si le prix touche la range, s'il touche le niveau à d de l'autre côté (le miroir), et lequel vient en premier.

| Découverte | Touche la range | Touche le miroir | La range en premier |
|---|---|---|---|
| NQ | 36,9 % | 36,2 % | 51,2 % |
| ES | 37,6 % | 35,7 % | 51,3 % |
| GC | 37,0 % | 38,8 % | 48,1 % |
| BTC | 37,4 % | 38,3 % | 49,9 % |
| **Tous** | **37,2 %** | **37,2 %** | **50,1 %** |
| Validation, tous | 36,6 % | 38,9 % | 48,1 % |

| Découverte, par session et référence | Distance médiane | Touche la range | Touche le miroir | La range en premier |
|---|---|---|---|---|
| NY, range Europe du jour | 0,17 D | 62,5 % | 60,9 % | 51,5 % |
| NY, range NY de la veille | 0,36 D | 41,6 % | 40,6 % | 50,5 % |
| Europe, range Asie du jour | 0,10 D | 55,9 % | 59,4 % | 47,8 % |
| Europe, range Europe de la veille | 0,38 D | 22,8 % | 23,4 % | 49,1 % |
| Asie, range NY de la veille | 0,27 D | 28,3 % | 26,0 % | 52,4 % |
| Asie, range Asie de la veille | 0,41 D | 17,8 % | 18,4 % | 49,8 % |

**Pourquoi on a l'impression que "le prix rejoint souvent l'ancienne range"** : à l'ouverture de New York, la range de l'Europe n'est en moyenne qu'à 0,17 D du prix. Le prix la touche donc 62 % du temps. Mais il touche aussi 61 % du temps un niveau à la même distance dans l'autre sens. C'est la distance qui fait le "souvent", pas la range. On se souvient des fois où le prix y est allé, pas des fois où il est parti de l'autre côté de la même distance.

Sur 144 groupes (actif × session × référence × L × mode), 6 ont z > 2 en faveur de la range et 4 ont z < −2 contre elle : c'est ce que donne le hasard.

Fichier : `descriptive_touch.csv`.

---

## 4. La grille et le test du hasard (découverte)

Test principal par cellule : le nombre de réglages avec t > 2, comparé au hasard (pour chaque ouverture, une pièce remplace le trade par le trade miroir ; 2 000 tirages).

| Cellule | Réglages évaluables | t > 2 (réel) | t > 2 (hasard, médiane / 95e) | p | p BH | Part positive | Médiane par trade |
|---|---|---|---|---|---|---|---|
| NQ Asie | 18 360 | 0 | 1 / 447 | 1,00 | 1,00 | 15 % | −6,2 ticks |
| NQ Europe | 14 598 | 23 | 18 / 597 | 0,47 | 0,94 | 50 % | −0,1 tick |
| **NQ New York** | 15 903 | 481 | 117 / 828 | 0,13 | 0,42 | 66 % | +9,0 ticks |
| ES Asie | 18 360 | 0 | 0 / 15 | 1,00 | 1,00 | 0 % | −4,0 ticks |
| ES Europe | 14 598 | 0 | 0 / 99 | 1,00 | 1,00 | 15 % | −2,3 ticks |
| **ES New York** | 16 605 | 560 | 20 / 373 | 0,03 | 0,35 | 63 % | +1,6 tick |
| GC Asie | 18 009 | 25 | 1 / 334 | 0,24 | 0,58 | 30 % | −3,3 ticks |
| GC Europe | 16 956 | 2 | 5 / 291 | 0,63 | 1,00 | 15 % | −3,4 ticks |
| GC New York | 17 307 | 0 | 24 / 462 | 1,00 | 1,00 | 4 % | −6,6 ticks |
| BTC Asie | 18 360 | 7 | 0 / 54 | 0,14 | 0,42 | 22 % | −4,6 ticks |
| BTC Europe | 16 638 | 0 | 0 / 54 | 1,00 | 1,00 | 8 % | −10,1 ticks |
| **BTC New York** | 16 956 | 99 | 5 / 222 | 0,12 | 0,42 | 40 % | −2,8 ticks |

| Test global | Réel | Hasard (médiane / 95e centile) | p |
|---|---|---|---|
| Réglages avec t > 2 | 1 197 | 633 / 2 123 | **0,20** |
| Meilleur t | 3,77 | 4,52 / 8,78 | 0,76 |
| Cellules qui passent BH | 0 sur 12 | | meilleur p ajusté 0,35 |
| Deflated Sharpe du meilleur réglage | 0,05 | | il faut 0,95 |

- **New York est la seule session qui ressemble à quelque chose** en découverte (43 % des réglages positifs, contre 17 % en Asie et 21 % en Europe), surtout le mode "sur cassure". Mais même là, aucune cellule ne passe la correction pour tests multiples, et la validation (section 5) efface tout.
- L'or ne montre rien, à aucune session.

Fichiers : `discovery_cells.csv`, `discovery_by_signal.csv`, `discovery_by_exit.csv`, `discovery_top_configs.csv`, `selection.json`.

---

## 5. Validation (pour information)

Aucune cellule officielle. Les 3 meilleures (t lissé) sont regardées pour information.

| Réglage gelé | Découverte | Validation | Verdict |
|---|---|---|---|
| **NQ NY** : range du jour (30 min) entièrement au-dessus/au-dessous de celle d'hier → trade sur la cassure, objectif à 25 % du chemin, pas de stop, flat | 143 tr, +32 $/tr (MNQ), t 2,7, gagne 85 % | 71 tr, **−44 $/tr**, t −1,4, gagne 76 %, max DD −3 793 $ | REJETÉ |
| **ES NY** : même idée avec des ranges de 15 min, objectif 0,3 D, pas de stop, flat | 202 tr, +23 $/tr (MES), t 2,6 | 109 tr, **−34 $/tr**, t −2,0, max DD −4 372 $ | REJETÉ |
| **BTC NY** : à l'ouverture, range Europe du jour (15 min), distance ≥ 0,1 D, objectif le bord, stop 0,5 D, 60 min | 205 tr, +13 $/tr (MBT), t 2,5 | 124 tr, **−5 $/tr**, t −0,8 ; gain 48 % pour 68 % attendus au hasard | REJETÉ |

**Tous les "gagnants" ensemble** : sur les 1 197 réglages avec t > 2 en découverte, **8,5 %** sont positifs en validation et **aucun** n'a t > 2. Un vrai effet en garderait la majorité.

Robustesse : avec 2 ticks par ordre, les trois restent négatifs en validation. NQ et ES perdent en 2025 comme en 2026 ; BTC est à zéro en 2025 et perd en 2026.

Le hold-out reste fermé.

Fichiers : `validation.csv`, `validation_trades.csv`, `robustness.csv`, `top_configs_validation.csv`.

---

## 6. Transfert sur CL, 6E et RTY (information)

Les 3 réglages gelés, joués tels quels, à New York, sur toutes les données disponibles (juin ou septembre → novembre 2026) :

| Réglage | CL | 6E | RTY |
|---|---|---|---|
| NQ NY | 58 tr, −11 $/tr, t −0,9 | 50 tr, −0,4 $/tr, t −0,3 | 7 tr, +12 $/tr |
| ES NY | 63 tr, −21 $/tr, t −1,2 | 62 tr, −2,6 $/tr, t −0,9 | 11 tr, +0,9 $/tr |
| BTC NY | 57 tr, −0,0 $/tr, t −0,0 | 63 tr, −2,8 $/tr, t −1,6 | 15 tr, −12 $/tr |

Rien. (RTY : trop peu de trades pour conclure.)

Fichier : `transfer.csv`.

---

## 7. Contrôles

- **Recodage à la main** du réglage ES NY (`p07_independent_check.py`, sans `lib/`) : **311 trades sur 311 identiques** (202 en découverte, 109 en validation). Le meilleur réglage brut de la grille (même signal, objectif 0,05 D, stop 0,5 D) donne aussi exactement le même résultat (202 trades, +8,47 ticks).
- Moteur testé sur un chemin de prix inventé (objectif, stop, flat, miroir) avant tout résultat.

---

## 8. Ce que j'en retiens

1. **"Le prix rejoint souvent l'ancienne range" est vrai, mais il rejoint aussi souvent n'importe quel niveau à la même distance.** C'est la volatilité, pas un aimant.
2. **New York en découverte avait l'air prometteur, puis tout s'est retourné en validation.** C'est le même schéma que dans les études précédentes : avec des milliers de réglages, certains gagnent par chance.
3. **Les réglages "petit objectif, sans stop" gagnent souvent (85 %) jusqu'au jour où une seule perte efface tout** (NQ : −3 793 $ de drawdown en validation pour 1 MNQ).

---

## 9. Fichiers et relance

| Script | Rôle | Où |
|---|---|---|
| `p00_export.py NQ ES GC BTC CL 6E RTY` | Copies légères des barres (et `split 4 NQ`, `split 3 GC` pour la copie) | Mac |
| `p01_events.py <actifs>` | Ouvertures, ranges, références, D, événements | |
| `p02_descriptive.py NQ ES GC BTC` | Le test direct (range contre miroir) | |
| `p03_outcomes.py <actif> disc\|val\|all [slip=2]` | Les 363 sorties de chaque événement, normal et miroir | |
| `p04_grid.py NQ ES GC BTC` | Grille et test du hasard | |
| `p05_selection.py` | BH, Deflated Sharpe, sélection gelée | |
| `p06_validation.py` | Validation, robustesse, transfert | |
| `p07_independent_check.py` | Recodage à la main | |
| `p08_top_in_validation.py` | Tous les réglages t > 2 en validation | |

Le calcul a tourné dans mon espace cloud (copies des barres depuis ton Mac). Chaque script prend moins de 30 secondes.
