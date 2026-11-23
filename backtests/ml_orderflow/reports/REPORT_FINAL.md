# ML order flow sur NQ et ES : rapport final (24 novembre 2026)

Dossier : `Backtests/ml_orderflow/` (lib, scripts m01 à m15, results). Étape 1 : `reports/REPORT_STEP1.md`.
Pré-inscriptions : `results/preregistration.json` (étape 1) et `results/preregistration_etape2.json` (étape 2, avec 2 amendements datés).
Un modèle par marché : **NQ** (barres range 4 ticks) et **ES** (barres range 1 tick). Trades de 3 minutes au plus.
Calendrier : découverte 26/02/2024 → 25/08/2025, validation 26/08/2025 → 23/06/2026. **Hold-out jamais ouvert** : rien n'a été confirmé.

---

## 1. Le verdict

**Non. Le ML ne trouve pas d'edge tradable sur ces données, ni en NQ / MNQ, ni en ES / MES.**

- Avec une entrée réaliste (ordre au marché 100 ms après le signal) :
  - NQ, grille principale (32 réglages pré-inscrits) : meilleur t = **0,22** (le hasard donne 0 en médiane, p = 0,27). Deflated Sharpe 0,01.
  - NQ, grille étendue (4 160 réglages : 4 signaux × 4 seuils × 130 sorties × 2 contrats) : meilleur t = 2,29, **p = 0,10**, Deflated Sharpe ≈ 0. Le meilleur réglage n'a que 26 trades en 310 jours.
  - ES : **aucun** réglage positif sur 4 160. Le modèle ne prédit presque jamais un trade qui paie la commission.
- Le réglage choisi par la règle gelée (NQ, signal T4, seuil 8 ticks, sortie au temps 180 s) est **REJETÉ** en validation : −11 $ par jour, t = −0,06, drawdown max −33 700 $. Être simplement long sur les mêmes trades aurait fait mieux (+192 $ par jour) : le choix du sens par le modèle n'apporte rien.
- Recodage à la main de la validation : **2 862 trades sur 2 862 identiques**.

---

## 2. Le piège qu'on a trouvé (le plus important du rapport)

La première version de l'étape 2 entrait au prix d'ouverture de la barre qui suit l'événement (+ 1 tick). Elle a donné le **premier résultat de tout le projet qui survivait à la validation** :

| Réglage (pour information) | Découverte (hors échantillon) | Validation |
|---|---|---|
| NQ, T3, seuil 2, TP 48 + trailing 24 | +17 $/jour, t 1,55 | **+92 $/jour, t 3,38**, 605 trades, +6,3 ticks nets par trade |
| NQ, T3, seuil 2, TP 48 / SL 24 | +35 $/jour, t 2,55 | +93 $/jour, t 2,87 |
| MNQ, T3, seuil 0, TP 48 / SL 24 | +2,6 $/jour, t 2,59 | +5,1 $/jour, t 2,23 |

Et ce n'était pas la dérive haussière : aux mêmes moments, toujours long perdait −4 à −6 ticks par trade, toujours short −10 à −12.

**Mais avec 1 milliseconde de retard, tout s'inverse** :

| Retard | 0 | 1 ms | 10 ms | 100 ms | 1 s | 5 s |
|---|---|---|---|---|---|---|
| NQ T3 TP48 TR24, validation, ticks nets par trade | **+6,3** | −10,0 | −8,4 | −5,9 | −6,2 | −4,9 |
| NQ T3 TP48 SL24, validation | **+6,5** | −10,7 | −10,0 | −7,9 | −3,3 | −4,1 |

**Pourquoi.** La barre qui suit l'événement s'ouvre souvent **dans la même milliseconde** que la clôture de la barre du signal (9,5 % des événements ont exactement le même timestamp). C'est souvent le début d'un balayage rapide. Le modèle avait appris à reconnaître ces moments. Sa feature la plus utilisée pour T3 était `gap_p0` (l'écart entre ce prix d'ouverture et la clôture précédente) : 11 % du gain total, contre moins de 2,5 % pour toutes les autres. Personne ne peut acheter à ce prix-là, même un market maker colocalisé.

**C'était une erreur de ma règle d'entrée à l'étape 1**, que j'avais jugée acceptable. Je l'ai corrigée (amendement 2, écrit avant de recalculer), puis j'ai tout refait avec une entrée à +100 ms : l'avantage disparaît (partie 1). Dans le modèle refait, `gap_p0` n'est plus dans le top 8 des features.

**La leçon pour tes futures études** : sur des barres range, ne jamais entrer au prix d'ouverture de la barre suivante sans tester un retard de 1 ms. Un résultat qui tient en validation peut quand même être faux s'il vient d'une erreur d'exécution, parce que la validation reproduit la même erreur.

---

## 3. Ce qui a été fait

### 3.1 Données et événements (étape 1)
- NQ : 38 M barres, 681 jours gardés. ES : 13,8 M barres, 513 jours gardés (**l'export ES n'a pas juin-août 2025 ni novembre 2025-février 2026**).
- Événements : filtre CUSUM (56 ticks NQ, 11 ticks ES), ~300 par jour en médiane. 412 000 événements NQ, 299 000 ES.
- 137 features par marché : tes idées 1 à 5 (volume par tick de mouvement, barres imbalance, nombre d'imbalances), delta, vitesse, taille des trades, niveaux, heure, et l'autre marché (seulement des barres déjà fermées).

### 3.2 Les sorties (130 par marché, long et short)
Grille NQ : 12, 16, 24, 32, 48, 60 ticks. Grille ES : 3, 4, 6, 8, 12, 16 ticks. Temps max 180 s pour toutes.

| Famille | Réglages |
|---|---|
| F1 TP fixe + SL fixe | 36 |
| F2 TP fixe + trailing stop | 36 |
| F3 trailing seul | 6 |
| F4 trailing par paliers | 12 |
| F5 TP + SL + breakeven à mi-chemin du TP | 36 |
| F6 sortie au temps (30, 60, 120, 180 s) | 4 |

Soit 107 millions de trades simulés pour le NQ et 78 millions pour l'ES, par version. Règles dans une barre : d'abord le stop (niveau des barres précédentes), puis le TP (doit être traversé d'1 tick), puis seulement la mise à jour du trailing.

**Sans modèle**, aucune des 260 combinaisons sortie × sens n'est positive : −1,7 à −2,5 ticks bruts par trade en NQ, −1,9 à −2,3 en ES.

### 3.3 Les modèles
- LightGBM, un par cible et par sens (8 par marché). Cibles pré-inscrites : T1 TP = SL (24 NQ / 6 ES), T2 trailing (24 / 6), T3 TP + trailing (48 + 24 / 12 + 6), T4 sortie à 180 s.
- Walk-forward sur la découverte : 6 blocs de jours, entraînement sur les blocs passés, 1 jour d'embargo, 5 blocs testés (310 jours NQ, 260 ES). Chaque jour a le même poids (sinon avril 2025 domine). Cible écrêtée aux centiles 1 et 99.
- Règle de trading : trader si la meilleure prédiction (long ou short) moins la commission dépasse un seuil. Une seule position à la fois.

### 3.4 Ce que le modèle sait faire (entrée réaliste)
Classement des événements par décile de prédiction (résultat brut réel, ticks, NQ) :

| Modèle | Décile du bas | Médian | Décile du haut |
|---|---|---|---|
| T1 long | −2,70 | −2,28 | −1,46 |
| T1 short | −2,82 | −2,40 | −1,58 |
| T2 long | −4,40 | −2,30 | −1,51 |
| T3 long | −3,25 | −2,15 | −1,52 |

Le modèle **classe un peu** (environ 1 à 3 ticks entre le bas et le haut), mais même le meilleur décile reste sous zéro **avant commission**. En v1 (entrée invalide), l'écart était de 4 à 5 ticks : la plus grande partie de « l'information » venait du prix inatteignable.

Les sorties au temps (T4) montrent parfois un décile du haut positif (+8,5 ticks en NQ long), mais c'est du bruit : le top 1 % est à −3,5, le top 0,1 % à +31, et la validation du réglage T4 donne t = −0,06.

---

## 4. Contrôles

| Contrôle | Résultat |
|---|---|
| Étape 1 : CUSUM, table des trajets, 7 features, recodés à la main | 400 / 400 par marché et par contrôle |
| Moteur de sorties F1 et F6 contre la table des trajets (autre code) | 0 écart sur 33 M (NQ) et 24 M (ES) comparaisons |
| Moteur de sorties, toutes familles, contre une boucle écrite à la main | 0 écart sur 78 000 trades (300 événements × 130 sorties × 2 sens × 2 marchés) |
| Trades de validation du réglage gelé, recodés à la main (entrée retardée, planning, sortie) | 2 862 / 2 862 identiques |
| Test du hasard (une pièce par jour inverse le sens) | 2 000 tirages, grilles principale et étendue |
| Benjamini-Hochberg, Deflated Sharpe | voir `chance_<marché>_d100.json` |

---

## 5. Ce que j'en retiens

1. **Le ML ne crée pas d'edge à partir de rien.** Il a trouvé exactement ce que les études manuelles avaient trouvé : un peu d'information sur le sens à très court terme, trop petite pour les coûts (≈ 3 ticks en NQ, 5 en MNQ, 2,3 en ES, 3,2 en MES).
2. **Le seul « edge » trouvé était un artefact d'exécution**, et il a passé la validation. Le test de retard (1 ms, 10 ms, 100 ms, 1 s) doit faire partie de toute étude future, **avant** la validation.
3. **Ton idée 1 (volume par tick, effort / résultat)** : pas de relation claire seule, et elle n'apparaît pas parmi les features importantes du modèle.
4. **L'ES est plus dur que le NQ** pour ce type de stratégie : 1 tick ES coûte 12,50 $ et le marché bouge peu en ticks, donc les coûts pèsent plus.
5. **Ne pas y revenir** avec plus de features ou d'autres modèles sur ces mêmes barres. Ce qui pourrait changer la réponse : des données de carnet d'ordres (MBO), un horizon beaucoup plus long (où 3 ticks de coût comptent peu), ou des coûts de membre CME.

---

## 6. Relancer

| Script | Rôle | Durée (cloud, 8 Go, 2 cœurs) |
|---|---|---|
| m01 à m08 | étape 1 (voir `REPORT_STEP1.md`) | ~10 min |
| `m09_exit_labels.py NQ` / `ES` | 130 sorties × 2 sens pour chaque événement | 15-35 s |
| `m10_check_exits.py` | contrôles du moteur de sorties | 10 s |
| `m11_walk_forward.py NQ` / `ES` | walk-forward, 8 modèles × 5 blocs | 2-5 min |
| `m12_evaluate.py NQ` / `ES` | grilles, test du hasard, BH, DSR, sélection | 1-1,5 min |
| `m12b_calibration.py NQ ES` | classement par décile | 1 min |
| `m12c_concentration.py` | répartition du gain par mois (v1) | 10 s |
| `m13_validation.py NQ` / `ES` | validation, une fois | 1,5 min |
| `m14_robustness.py` | retard et glissement (v1) | 15 s |
| `m15_hand_check_validation.py NQ` | recodage à la main de la validation | 30 s |

**Version** : la variable `MLOF_ENTRY_DELAY_MS=100` donne la version valide (fichiers `_d100`). Sans elle, on obtient la v1 (entrée invalide), gardée pour la trace.
Les gros fichiers (`data_cache/`, ~5 Go) sont dans mon espace cloud, pas sur ton Mac. La VM du Mac (3,9 Go) ne tient pas les étapes m02 à m13 en mémoire.
