# Stratégie « tendance + noise band » sur NQ et ES (15 décembre 2026)

Dossier : `Backtests/trend_noise_band/` (config, lib, scripts s01 à s03, results).
Données : barres de 1 seconde Sierra Chart (`NQ_1S_1000D.txt`, `ES_1S_1000D.txt`), du 4 mars 2024 au 27 novembre 2026, converties de Bruxelles en heure de New York. Le plus gros saut de volume tombe à 09:30 NY : le fuseau est bon.
Origine : règles publiées par un membre d'une communauté (rebuild WiseQuant). Testées par lui de 2020 à novembre 2026.

---

## 1. Le verdict

**Sur NQ, la reconstruction tient. Mais presque tout l'avantage vient des entrées entre 09:40 et 09:55.**

| | NQ | ES |
|---|---|---|
| Trades | 396 | 430 |
| Total | **+127,9R** | +52,1R |
| R moyen par trade, t | +0,32R, **t = 3,63** | +0,12R, t = 1,39 |
| Profit factor | 1,68 | 1,22 |
| Gagnants, R médian | 41 %, −0,40R | 35 %, −0,66R |
| Max drawdown | 8,2R | 17,9R |
| Sans les 5 % meilleurs trades | +13,8R | −75,9R |
| Années | 2024 +57R, 2025 +26R, 2026 +44R | 2024 +32R, 2025 −6R, 2026 +26R |
| Trimestres positifs | 11 sur 12 | 8 sur 12 |

- **Ça ressemble à ses chiffres.** Lui : environ 146 trades par an, 40 % de gagnants, médiane −0,44R. Ici : environ 145 trades par an, 41 %, −0,40R. La période 2024-2026 a été meilleure que sa moyenne : environ 47R par an ici, contre environ 28R par an sur ses 7 ans.
- **NQ passe tous les tests de hasard.** Avec le sens tiré au hasard sur les mêmes entrées (2 000 tirages), la médiane est de +30R et le meilleur tirage fait +125R. Aucun tirage n'atteint +128R. Avec des heures d'entrée au hasard, la moyenne est de −0,01R par trade, contre +0,32R pour la stratégie.
- **ES ne se distingue pas du hasard** (p = 0,08 pour le sens au hasard). Il devient nul avec 1 point de glissement.
- **C'est le premier résultat de tout le projet qui bat le hasard nettement.** Mais il y a de vraies réserves : section 4.

---

## 2. D'où vient le gain (NQ)

| Entrées | Trades | Total | R moyen | t | Sens au hasard (p) | Sans les 5 % meilleurs |
|---|---|---|---|---|---|---|
| **09:40-09:55** | 137 | **+100,6R** | **+0,73R** | **3,77** | **0,000** | +52,2R |
| 10:00-15:00 | 259 | +27,3R | +0,11R | 1,23 | 0,11 | −25,3R |

- **79 % du gain vient des 20 premières minutes.** C'est positif chaque année : 2024 +31,5R, 2025 +23,6R, 2026 +45,6R.
- **Après 10:00, il ne reste rien depuis 2025** (2024 +26R, 2025 +2,7R, 2026 −1,3R).
- Une entrée au hasard entre 09:40 et 09:55 rapporte +0,05R en moyenne. Le gain vient donc bien du **filtre**, pas de l'heure seule.
- Lecture : c'est un **suivi de l'impulsion d'ouverture**. Si le prix sort de sa zone de bruit habituelle dès les premières minutes, en ligne droite, il continue souvent dans la journée. C'est l'idée du papier de Zarattini.
- Détail qui compte : à 09:40, l'ATR(14) de 5 min contient encore des bougies calmes de la nuit. Le stop est donc serré par rapport à la vraie volatilité. Les gains en R sont grands, mais les coûts pèsent plus en R.

---

## 3. Robustesse (NQ)

| Test | Résultat |
|---|---|
| Grille de 80 réglages (MA 12-24, cassure 6-12, ER 0,30-0,50) | **80 sur 80 positifs, tous avec t > 2.** Pire +89R, médiane +129R, meilleur +154R |
| 1 point de glissement par ordre (4 ticks) | +117,6R, t 3,35 |
| Sortie simple (stop initial puis flat 15:55) | +131,1R, PF 1,62, DD 11,4R (lui aussi trouvait la sortie simple aussi bonne) |
| Sortie simple + 1 point | +120,4R |
| Noise band sans ajustement du gap | 546 trades, +129,6R, PF 1,48, DD 16,8R |
| Longs / shorts | +66,4R / +61,5R : les deux sens gagnent, ce n'est pas la dérive haussière |
| Recodage indépendant (boucle bougie par bougie) | 396 trades identiques, même R au 1e-13 près |

**Ce que chaque règle apporte** (on retire une règle, on garde les autres) :

| Retirée | Trades | R moyen | t |
|---|---|---|---|
| (aucune) | 396 | +0,32 | 3,63 |
| SMA 16 montante | 396 | +0,32 | 3,63 : **ne filtre jamais rien** |
| Cassure des 8 bougies | 464 | +0,29 | 3,65 : presque inutile |
| Efficiency ratio | 653 | +0,18 | 2,66 |
| Noise band | 781 | +0,15 | 2,38 |

La stratégie, c'est donc surtout **noise band + efficiency ratio**. Les deux autres règles sont redondantes.

---

## 4. Les réserves

1. **Pas de données neuves.** 2024-2026 est dans sa période de test. On a reproduit son résultat, on ne l'a pas validé hors échantillon. Seul 2026 est peut-être hors échantillon pour l'auteur, si ses règles étaient figées fin 2025 (son test CFD s'arrêtait en 2025). Sur 2026, on trouve +44R, dont +45,6R avant 10:00.
2. **Biais de sélection.** On teste une stratégie parce qu'elle a été partagée, et elle a été partagée parce qu'elle marchait. Lui a fouillé 3 750 combinaisons. La grille de 80 n'efface pas ce biais.
3. **2,7 ans seulement, et une période de forte volatilité.** Le vrai test demande NQ 2015-2023, comme pour la box pré-ouverture.
4. **Dépendance aux gros trades.** Sans les 20 meilleurs trades, il reste +13,8R sur NQ (+4R avec 1 point de glissement). Avant 10:00 seulement, il reste +52R : c'est plus solide.
5. **Exécution à l'ouverture.** Le glissement réel entre 09:40 et 09:55 n'est pas mesuré. Le test à 1 point montre que ça résiste.
6. **Max drawdown petit ici** (8,2R), mais lui trouvait 21R sur 7 ans, avec 304 jours sans nouveau plus haut. Il faut s'attendre à ça.

---

## 5. En argent (1 MNQ, commission 1,50 $ aller-retour)

| Version | Total sur 2,7 ans | Par an | Max drawdown | Pire trade |
|---|---|---|---|---|
| Règles complètes | +13 675 $ | ~5 000 $ | 2 772 $ | −614 $ |
| Entrées 09:40-09:55 seulement | +10 520 $ | ~3 850 $ | 1 064 $ | −402 $ |

Risque médian par trade : 63 points NQ, soit environ 125 $ par MNQ (de 78 $ à 237 $). Le drawdown des règles complètes dépasse la limite d'un compte prop de 50K (environ 2 000 $) avec 1 MNQ. La version « avant 10:00 » tient.

---

## 6. Pistes

1. **Pré-inscrire la version « entrées 09:40-09:55 »** et la suivre en papier dès maintenant. Kill switch écrit avant. C'est une hypothèse construite en regardant les données, donc elle doit être confirmée sur des jours neufs.
2. **Obtenir NQ 2015-2023** (1 minute suffit) et rejouer exactement le même code, sans rien changer.
3. Mesurer le glissement réel à l'ouverture en paper trading sur Sierra.
4. Simplifier : noise band + ER + sortie simple. Moins de règles veut dire moins de risque de surajustement.

---

## 7. Tour 2 (15 décembre) : mean reversion dans la bande, sorties partielles, combinaison

Pré-inscription : `results/preregistration_round2.json`, écrite avant tout calcul. Découverte 04/03/2024 → 25/08/2025, validation 26/08/2025 → 23/06/2026, **hold-out non ouvert**.
Ce que j'attendais (écrit avant) : mean reversion REJETÉE.

### 7.1 Verdict

| Question | Réponse |
|---|---|
| Le prix revient-il vers l'ouverture quand il est dans la bande ? | **Non. Il continue même un peu** dans le sens du mouvement |
| Mean reversion dans la bande (variante principale : jours sans tendance avant 9:55) | **REJETÉE** : +0,01R par trade en découverte, −0,03R en validation |
| Les 32 variantes (16 jours calmes + 16 tous les jours) | 0 positive à la fois en découverte et en validation, aucune avec t > 2. ES : 0 sur 32 positive |
| Sorties partielles | Taux de gain de 43 % à 62 %, mais un tiers du gain perdu. Ne vaut pas le coup |
| Combinaison tendance + mean reversion | **Pire** : drawdown en validation de 5,7R à 30,8R |

### 7.2 Le test sans paramètres (déciles)

z = mouvement depuis l'ouverture / taille habituelle à cette heure. Dans la bande, z va à peu près de −1 à +1. Score de retour = mouvement suivant × (−signe de z), pour |z| ≥ 0,5 dans la bande, en ATR, t groupé par jour :

| | 15 min | 30 min | 60 min |
|---|---|---|---|
| NQ découverte | −0,045 (t −2,4) | −0,071 (t −2,0) | −0,082 (t −1,3) |
| NQ validation | −0,033 (t −1,4) | −0,059 (t −1,3) | −0,115 (t −1,5) |
| NQ, jours calmes après 9:55, validation | −0,025 (t −1,0) | −0,064 (t −1,3) | −0,096 (t −1,1) |
| ES découverte | −0,057 (t −3,0) | −0,107 (t −3,0) | −0,159 (t −2,3) |

**Négatif partout** : dans la bande, le prix ne revient pas vers l'ouverture. Il a même une petite tendance à continuer. Un mean reversion ne peut pas gagner sur cette base. C'est cohérent avec l'étude *previous range* (50,1 %, le hasard).

Hors de la bande (déciles 1 et 9, z ≈ ±1,3 à ±2,7), il y a de la continuation en découverte (décile 9 : +0,18 ATR à 30 min, t 3,1). Mais elle est faible en validation (t 0,9). Le décile 10 (z ≈ 2,4) ne continue plus : un mouvement très étendu est déjà « fini ».

### 7.3 Mean reversion (variante principale, NQ)

Règles : jour sans trade de tendance entre 9:40 et 9:55, signal entre 9:55 et 14:55, prix dans la bande, |z| ≥ 0,5, ER < 0,30. On joue le retour : objectif l'ouverture du jour, stop au bord de la bande (au moins 0,5 ATR), sortie après 60 min.

| | Trades | R moyen | t | $ par trade (1 NQ) | Max DD |
|---|---|---|---|---|---|
| Découverte | 1 097 | +0,013 | 0,33 | −46 $ | 24,9R |
| Validation | 663 | −0,026 | −0,46 | −75 $ | 35,9R |

- Sens au hasard (découverte) : p = 0,25. En validation, **le sens inverse (suivre le mouvement) fait +27R**, la stratégie −17R.
- Sorties : 41 % au temps, 40 % au stop, **18 % seulement à l'objectif**.
- Ton idée « seulement les jours où rien ne s'est passé avant 9:55 » perd un peu moins que « tous les jours », dans presque toutes les variantes. Mais elle reste à zéro ou négative.
- Recodage indépendant : 2 103 trades identiques.

### 7.4 Sorties partielles (tendance, entrées 9:40-9:55)

| Variante | R moyen (tout) | Gagnants | Sans les 5 % meilleurs | Découverte / validation (R moyen) |
|---|---|---|---|---|
| Base (trailing seul) | **+0,73** | 43 % | +52R sur +101R (52 %) | +0,58 / +0,76 |
| Moitié à +1R | +0,50 | 62 % | +41R sur +68R (60 %) | +0,39 / +0,49 |
| Moitié à +1,5R | +0,54 | 53 % | +45R sur +75R (61 %) | +0,47 / +0,49 |
| Moitié à +2R | +0,56 | 45 % | +45R sur +76R (59 %) | +0,49 / +0,53 |
| Moitié à +3R | +0,62 | 43 % | +50R sur +85R (59 %) | +0,54 / +0,60 |
| Avec breakeven | toujours égal ou pire | | | |

La part du gain qui survit sans les gros trades monte un peu (de 52 % à environ 60 %). Mais on perd 15 à 30 % du gain total, et le drawdown ne baisse pas. **Garder le trailing seul.** Le breakeven n'aide jamais.

### 7.5 Ce qu'on en retient

1. **Ce marché, à ces heures, ne revient pas à la moyenne.** Toutes nos études vont dans le même sens. Ce qui marche ici, c'est suivre un mouvement fort et propre, pas le contrer.
2. **La dépendance aux gros trades fait partie de l'avantage.** Ni les sorties partielles ni une stratégie au profil inverse ne la réduisent sans détruire le gain. La seule vraie solution : plus de paris indépendants (plus d'années de données, d'autres marchés où l'ouverture marche).
3. Piste qui sort des déciles, à pré-inscrire avant de la tester : la continuation est la plus forte **juste au-dessus du bord de la bande** (z ≈ 1 à 2), pas très loin au-dessus. Un plafond sur z à l'entrée pourrait enlever les trades trop tardifs. C'est une hypothèse issue des données de découverte, à confirmer.

Fichiers du tour 2 : `scripts/s04_preregistration.py`, `scripts/s05_round2.py`, `scripts/s06_recode_mr.py`, `lib/round2.py`, résultats dans `results/NQ/round2/` et `results/ES/round2/`.

---

## Fichiers

| Fichier | Contenu |
|---|---|
| `config.py` | Règles, grille, coûts |
| `lib/data.py` | 1 s → bougies 5 min, Bruxelles → New York |
| `lib/indicators.py` | SMA, cassure, efficiency ratio, ATR Wilder, noise band (Zarattini et al. 2024) |
| `lib/engine.py` | Résultat de chaque entrée possible dans les deux sens, puis une position à la fois |
| `scripts/s01_build_bars.py` | Bougies + contrôle du fuseau → `results/s01_bars_check.json` |
| `scripts/s02_run_all.py NQ` | Tous les tests → `results/NQ/results.json`, trades, grille |
| `scripts/s03_recode_check.py NQ` | Recodage indépendant → `results/NQ/recode_check.json` |

Règles appliquées : signal à la clôture de la bougie, entrée à l'ouverture de la suivante (entre 09:40 et 15:00). Indicateurs calculés sur toutes les bougies, nuit comprise. Stop initial 2 ATR(14). Trailing = plus haut depuis l'entrée − 3,5 ATR, mis à jour à chaque clôture. Flat à l'ouverture de la bougie de 15:55. 1 tick de glissement par ordre. Commission 4,50 $ aller-retour par contrat mini.
