# ML order flow, horizon 60 minutes, NQ et ES (24 novembre 2026)

Suite de `reports/REPORT_FINAL.md` (trades de 3 minutes). Même code, même calendrier, mêmes jours, avec l'interrupteur `MLOF_HORIZON=60min` (fichiers dans `results/h60/` et `data_cache/h60/`).
Pré-inscription : `results/h60/preregistration_h60.json`, écrite avant tout résultat. **Hold-out jamais ouvert.**

**Pourquoi cette étude** : à 3 minutes, les coûts (≈ 3 ticks NQ, 5 MNQ) dépassaient toute l'information trouvée. Sur 60 minutes, le mouvement typique est beaucoup plus grand, donc le coût pèse peu.

---

## 1. Le verdict

**Non. Allonger l'horizon ne crée pas d'edge, ni en NQ ni en ES.**

- **NQ, découverte (hors échantillon)** : grille principale (32 réglages), meilleur t = **0,10** (p = 0,90). Grille étendue (4 160 réglages) : meilleur t = 2,00, **0 réglage avec t > 2, alors que le hasard en donne 4 en médiane** (p = 0,73).
- **ES** : grille principale, meilleur t = 0,07 (p = 0,72), aucun réglage positif. Grille étendue : 19 réglages avec t > 2, le hasard en donne 2 en médiane (p = 0,14). Deflated Sharpe ≈ 0. Aucun réglage sélectionnable.
- **Validation** du réglage gelé (NQ, signal T4, seuil 4, sortie au temps 60 min) : +79,5 $ par jour, **t = 0,21**, drawdown max **−61 400 $**. Être long sur les mêmes trades faisait mieux (+97 $ par jour). Verdict technique « À SURVEILLER » (moyenne > 0), mais c'est du bruit.
- Les 3 meilleurs réglages de la découverte (pour information) sont **tous REJETÉS** en validation : −216, −162 et −329 $ par jour.

---

## 2. Ce qui a changé par rapport à 3 minutes

| | 3 minutes | 60 minutes |
|---|---|---|
| Durée max d'un trade | 180 s | 3 600 s |
| Entrée | +100 ms | +100 ms |
| Dernière entrée | 15:52 | 14:55 |
| Seuil CUSUM (≤ 300 puis ≤ 100 événements/jour en médiane) | NQ 56, ES 11 ticks | **NQ 96, ES 19 ticks** |
| Événements NQ (découverte / validation / hold-out) | 176 186 / 137 722 / 98 088 | 58 069 / 46 591 / 33 567 |
| Événements ES | 184 083 / 60 498 / 54 431 | 61 379 / 20 748 / 18 975 |
| Fenêtres en barres (tes features cumulées) | 3, 5, 10, 20, 50 | **20, 100, 500, 1 500** |
| Fenêtres en temps (et autre marché) | 30 s, 1 min, 5 min | **5, 15, 30, 60 min** |
| Grille des sorties NQ | 12 à 60 ticks | **40, 60, 80, 120, 160, 240 ticks** (10 à 60 points) |
| Grille des sorties ES | 3 à 16 ticks | **10, 16, 24, 32, 48, 64 ticks** |
| Sorties au temps | 30, 60, 120, 180 s | 15, 30, 45, 60 min |
| Features par marché | 137 | 131 |
| `min_child_samples` | 2 000 | 300 (15 fois moins d'événements) |

Tout le reste est identique : 6 familles de sorties (130 réglages), 8 modèles LightGBM par marché, walk-forward en 6 blocs, même poids par jour, test du hasard, BH, Deflated Sharpe, règle de sélection (≥ 100 trades au lieu de 300).

---

## 3. Ce que montre le modèle

**Classement par décile** (résultat brut réel en ticks, découverte hors échantillon, NQ) :

| Modèle | Tous | Décile du bas | Décile du milieu | Décile du haut |
|---|---|---|---|---|
| T4 long (sortie 60 min) | +12,1 | **+52,0** | +1,1 | **−18,8** |
| T4 short | −16,1 | +14,8 | −1,6 | −56,0 |
| T1 long (TP 80 / SL 80) | −1,0 | −1,7 | −1,6 | −4,0 |
| T3 short (TP 160 + trailing 80) | −4,8 | −7,6 | −6,3 | −6,1 |

- Le modèle **ne classe plus rien**. Pour T4 long, il est même **à l'envers** : les trades qu'il juge les pires sont les meilleurs.
- Explication probable : sur 60 minutes, le résultat dépend surtout de la **tendance du moment** (régime haussier ou baissier). Le modèle apprend le régime des blocs passés, et ce régime change dans le bloc suivant.
- « Tous T4 long » = +12 ticks : c'est la dérive haussière de la découverte, pas un signal.

**Test de retard** (pré-inscrit, fait **avant** la validation) : le réglage gelé n'est pas fragile (+27,5 $ par jour à 100 ms, +40 $ à 1 s, +32 $ à 30 s), et les autres non plus. C'est attendu : à 60 minutes, quelques secondes ne changent rien. Le problème de cette étude n'est pas l'exécution, c'est l'**absence de signal**.

---

## 4. Contrôles

| Contrôle | Résultat |
|---|---|
| CUSUM, table des trajets, 7 features, autre marché (recodés à la main) | 150 / 150 par marché et par contrôle |
| Moteur de sorties, toutes familles, entrée retardée, contre une boucle à la main | 0 écart sur 31 200 trades (60 événements × 130 sorties × 2 sens × 2 marchés) |
| Trades de validation du réglage gelé, recodés à la main | 2 104 / 2 107 identiques. Les 3 écarts forment une seule chaîne le 16/10/2025 : le moteur arrondit l'heure de sortie au dixième de seconde et autorise un trade 0,01 s trop tôt. Effet négligeable. |

---

## 5. Ce que j'en retiens

1. **L'information de l'order flow est très courte.** À 3 minutes, elle existait (classement de 1 à 3 ticks) mais elle coûtait trop cher. À 60 minutes, le coût n'est plus un problème, mais l'information a disparu. Il n'y a pas d'horizon intermédiaire évident où les deux se croisent sur ces données.
2. **Tes features cumulées sur de longues fenêtres** (volume par tick, imbalances, delta sur 500 à 1 500 barres ou 15 à 60 minutes) ne prédisent pas le mouvement de l'heure suivante.
3. **Un modèle qui apprend le régime** paraît bon sur une période et devient anti-prédictif sur la suivante. Toujours regarder le classement par décile, pas seulement le meilleur réglage.
4. Prochaine étape prévue : la **stratégie de l'open** avec le modèle comme filtre (meta-labeling), à pré-inscrire séparément.

---

## 6. Relancer

Toutes les commandes avec `MLOF_HORIZON=60min` (l'entrée à 100 ms est alors automatique) :
`m02_days.py`, `m03_cusum_threshold.py`, `m04_events_paths.py`, `m05_features.py`, `m06_independent_check.py`, `m09_exit_labels.py`, `m10_check_exits.py`, `m11_walk_forward.py`, `m12_evaluate.py`, `m12b_calibration.py`, `m16_delay_test.py` (nouveau), `m13_validation.py`, `m15_hand_check_validation.py`.
Durée totale dans mon espace cloud : environ 10 minutes.
