# VWAP acheteur / vendeur et régimes bull / bear / range sur NQ (5 décembre 2026)

Dossier : `Backtests/vwap_regimes/` (lib, scripts r01 à r08, results).
Pré-inscription : `results/preregistration.json`, écrite avant de calculer la moindre feature.
Données : `NQ_1S_1000D.txt` (barres de 1 seconde Sierra Chart).
Calendrier (le même que ml_orderflow) : découverte 04/03/2024 → 25/08/2025, validation 26/08/2025 → 23/06/2026. **Hold-out jamais ouvert.**

---

## 1. Le verdict

**Question.** Les VWAP acheteur et vendeur, leur delta (Δ = VWAP acheteur − VWAP vendeur) et le delta du delta apportent-ils de l'information pour prédire les 15 prochaines minutes du NQ, en plus de features simples ?

**Réponse courte : presque rien, et rien sur le sens.**

| Groupe ajouté | LightGBM, découverte (walk-forward) | LightGBM, validation | Règle pré-inscrite |
|---|---|---|---|
| M1 : VWAP classique | t = 0,10, 4 blocs sur 6 | t = 0,89 | **Rejeté** |
| M2 : Δ (VWAP acheteur − vendeur) | t = 1,25, 5 blocs sur 6 | **t = 3,01** | **Rejeté** (t < 2 en découverte), mais cas limite |
| M3a : delta du delta dans le temps | **t = 2,12**, 5 blocs sur 6 | t = −0,45 | **Rejeté** (négatif en validation) |
| M3b : delta du delta entre horizons | t = 1,79, 5 blocs sur 6 | t = 0,82 | **Rejeté** |

- **La taille du gain est minuscule.** Ajouter Δ améliore le log-loss de 0,09 % (découverte) à 0,19 % (validation). Pour comparaison, la baseline M0 fait 3,3 % à 4,3 % mieux que le hasard.
- **Tout le gain vient de « range ou tendance ».** Δ aide un peu à prédire si le prix va rester dans ±0,5 ATR. Il n'aide **pas du tout** à prédire le sens (bull ou bear). En validation, le gain « range ou tendance » de M2 a un t de 3,5. Le gain sur le sens a un t de 0,3.
- **Δ ne mesure pas ce qu'on pensait.** Il est presque indépendant du rendement récent et du volume delta. Il ressemble plutôt à une mesure de **calme du marché** (section 2).
- **Le delta du delta n'apporte rien de stable**, ni dans le temps, ni entre horizons.
- **Rien de tradable.** Le petit avantage de la baseline en découverte (+5,2 ticks par trade) devient −0,9 tick en validation. Ajouter Δ ne l'améliore pas (section 7).

**Ce que j'avais prévu avant de lancer** (écrit dans la pré-inscription) : le cas « Non / Non ». Le résultat est un peu différent. Δ contient une petite information réelle, mais sur l'**amplitude** du mouvement, pas sur sa direction. Le changement de Δ n'apporte rien.

---

## 2. Ce que Δ mesure vraiment (le résultat le plus utile)

Avec des bougies de 1 seconde, acheteurs et vendeurs ont le même prix dans une seconde. Δ dépend donc seulement de la répartition du volume entre les secondes.

**Ce qu'on observe (découverte) :**

- Δ est **presque toujours positif** : Δ / range vaut en moyenne +0,045 sur 1 min, +0,029 sur 5 min. Les secondes où les acheteurs dominent ont un prix plus haut, car un achat agressif se fait à l'ask et pousse le prix. C'est l'effet bid/ask et l'impact immédiat du flux.
- Δ n'est **presque pas corrélé au sens** : corrélation de Spearman avec le rendement de la même fenêtre entre 0,002 (1 min) et 0,049 (60 min), et pareil avec le volume delta.
- Δ / range est **négativement corrélé à la volatilité** : −0,28 avec le range des 15 dernières minutes, −0,33 avec le ratio de volume (5 min contre la moyenne de l'heure).

**Interprétation.** Δ / range est grand quand l'effet bid/ask représente une grande part du range. C'est le cas quand le marché est calme : le prix fait des allers-retours de quelques ticks au rythme du flux, sans vraie direction. Et un marché calme reste souvent calme (la volatilité persiste). D'où l'effet sur la classe range :

| Décile de Δ_norm 5 min | 1 | 3 | 5 | 7 | 9 | 10 |
|---|---|---|---|---|---|---|
| Part de range (15 min suivantes) | 28,1 % | 27,3 % | 28,0 % | 30,2 % | 31,3 % | 32,1 % |
| \|rendement futur\| / ATR | 0,49 | 0,48 | 0,47 | 0,46 | 0,44 | 0,43 |
| Part de bull | 34,7 % | 35,5 % | 34,4 % | 33,5 % | 33,3 % | 32,8 % |
| Part de bear | 37,2 % | 37,3 % | 37,6 % | 36,3 % | 35,4 % | 35,1 % |

Bull et bear baissent **ensemble**. Δ ne choisit pas un côté. Il dit seulement « moins de mouvement ».

C'est pour ça que le gain est petit avec LightGBM : la baseline contient déjà le range récent et le ratio de volume, qui disent presque la même chose. Avec une régression logistique, le gain de Δ est beaucoup plus visible (t = 8,7 en découverte, 6,3 en validation), car le modèle linéaire exploite mal ces features de volatilité. Mais même avec Δ, la logistique reste moins bonne que LightGBM sans Δ (log-loss 1,0663 contre 1,0595 en découverte).

---

## 3. Le setup

**Données.** Les fichiers 1 s sont exportés en **heure de Bruxelles**, pas en heure de New York. Je les ai convertis (avec les changements d'heure de chaque pays). Contrôle : le volume par minute passe de 1 020 à 5 087 contrats exactement à 09:30 New York.

- Colonnes utilisées : High, Low, Last, AskVolume (acheteurs agressifs), BidVolume (vendeurs agressifs).
- Grille de 08:00 à 16:00 New York, une ligne par seconde. Close reporté sur les secondes sans trade.
- Jours gardés : 681 sur 709 (découverte 367, validation 205, hold-out 109). Filtre : début avant 08:05, fin après 15:59, pas de trou de plus de 5 min dans la séance.

**Temps de décision.** Toutes les minutes de 10:00 à 15:44 (345 par jour). Les features utilisent seulement les secondes avant T. **Entrée au close de la seconde T**, soit 1 seconde après la dernière donnée vue.

**ATR.** Moyenne du range des 8 blocs de 15 minutes précédents. Médiane en découverte : 184 ticks (46 points). 10e et 90e centiles : 107 et 339 ticks.

**Labels.** Première barrière touchée à ±k × ATR pendant les 900 secondes suivantes. Aucune touchée = range.

| k | Bear | Range | Bull |
|---|---|---|---|
| 0,5 | 36,7 % | 29,3 % | 34,1 % |
| 0,75 | 21,3 % | 61,0 % | 17,7 % |
| 1,0 | 11,9 % | 79,8 % | 8,4 % |
| 1,25 | 6,8 % | 89,3 % | 3,9 % |

- **k = 0,5** choisi par la règle pré-inscrite (part de range la plus proche de 1/3, sur les labels seulement). La barrière vaut 92 ticks en médiane (23 points), donc bien plus que les ~3 ticks de coûts.
- Les deux barrières dans la même seconde : **1 cas sur 126 615** en découverte, 0 en validation. Comme tu le pensais, c'est négligeable.
- Bear est plus fréquent que bull alors que le NQ a monté sur la période. Une explication probable : les baisses sont plus rapides, donc elles touchent plus souvent la barrière en premier.

**Les groupes de features** (fenêtres 1, 5, 15 et 60 min) :

| Modèle | Contenu |
|---|---|
| M0 | Rendements / ATR, volume delta normalisé (B − S)/(B + S), range 15 min / ATR, ratio de volume, ATR / prix, heure, position dans le range du jour |
| M1 | M0 + distance du prix au VWAP classique (en ATR) |
| M2 | M1 + Δ / range de la fenêtre, et Δ / (ATR × √(w/15)) |
| M3a | M2 + Δ_norm de la fenêtre précédente (sans chevauchement) et le changement Δ_norm(maintenant) − Δ_norm(avant) |
| M3b | M2 + Δ_norm 1 − 5, 5 − 15, 15 − 60, 1 − 60 min |

Prix utilisé pour les VWAP : (high + low + close) / 3 de chaque seconde.

---

## 4. Test univarié (découverte)

Spearman avec rangs globaux contre le rendement des 15 minutes suivantes (en ATR). t calculé sur les moyennes journalières (`results/r03_univariate.csv`).

- **Aucune feature Δ ne prédit le sens.** Toutes ont |t| < 1, et leurs résidus après M1 ont |t| < 1,5.
- Les seules features de sens un peu significatives sont les rendements récents : ret_1 (t = −3,3), ret_5 (t = −2,1), et vwapdist_5 (t = −2,2). C'est le même **petit retour en arrière** que dans le projet ml_orderflow.
- Contre l'**amplitude** future |R|, les features Δ ont des t d'environ −5 à −7. Mais le range récent (t = +15,6) et le ratio de volume (t = +10,8) font beaucoup mieux, et Δ leur est corrélé.

---

## 5. Modèles emboîtés

LightGBM multiclasse, paramètres fixés avant de lancer, 3 seeds moyennées. Walk-forward sur la découverte : 7 blocs de jours, 6 blocs de test (314 jours), 1 jour d'embargo. Puis validation en une seule fois (entraînement sur toute la découverte).

**Log-loss hors échantillon** (plus bas = mieux ; le hasard fait 1,0986) :

| | Prior | M0 | M1 | M2 | M3a | M3b | M3 |
|---|---|---|---|---|---|---|---|
| LightGBM, découverte | 1,0955 | 1,0595 | 1,0595 | 1,0586 | 1,0574 | 1,0582 | 1,0577 |
| LightGBM, validation | 1,0989 | 1,0512 | 1,0508 | 1,0488 | 1,0491 | 1,0487 | 1,0486 |
| Logistique, découverte | 1,0955 | 1,0737 | 1,0733 | 1,0663 | 1,0657 | 1,0663 | 1,0657 |
| Logistique, validation | 1,0989 | 1,0649 | 1,0648 | 1,0598 | 1,0590 | 1,0598 | 1,0590 |

**Gains par jour, LightGBM** (`results/r05_nested_lgb.csv`, `results/r06_validation_lgb.csv`) :

| Comparaison | Gain découverte | t | Blocs positifs | Gain validation | t |
|---|---|---|---|---|---|
| Prior → M0 | 3,28 % | 13,2 | 6/6 | 4,34 % | 13,6 |
| M0 → M1 | 0,00 % | 0,10 | 4/6 | 0,03 % | 0,89 |
| M1 → M2 | 0,09 % | 1,25 | 5/6 | 0,19 % | 3,01 |
| M2 → M3a | 0,11 % | 2,12 | 5/6 | −0,02 % | −0,45 |
| M2 → M3b | 0,04 % | 1,79 | 5/6 | 0,01 % | 0,82 |
| M0 → M3 (tout) | 0,17 % | 1,91 | 5/6 | 0,24 % | 2,81 |

**Ce que ça veut dire pour les 4 cas dont on a parlé :** on est dans le cas « M2 : un peu oui, M3 : non ». Le niveau de Δ porte une petite information. Son changement n'ajoute rien de stable. Le M3a qui passe en découverte puis devient négatif en validation est un exemple typique de faux positif.

---

## 6. D'où vient le gain : range ou sens ?

J'ai séparé la prédiction en deux : « range ou tendance » et « bull ou bear sachant qu'il y a tendance » (`results/r05_subproblems.csv`, `results/r07_validation_subproblems.csv`).

| Comparaison | Range ou tendance, découverte (t) | Validation (t) | Sens, découverte (t) | Validation (t) |
|---|---|---|---|---|
| M1 → M2 | +2,79 | **+3,53** | −1,29 | +0,27 |
| M2 → M3a | +2,28 | +0,35 | +0,36 | −0,98 |
| M2 → M3b | +3,01 | +1,57 | −0,03 | −0,62 |
| M0 → M3 | +3,62 | **+4,07** | −1,24 | −0,92 |

Le message est net : **les features VWAP aident un peu à prévoir l'amplitude, et jamais la direction.**

---

## 7. Contrôle économique (pour information)

Dans chaque bloc de test, je prends les 10 % de décisions où |P(bull) − P(bear)| est le plus grand, et je trade dans ce sens. Sortie à la barrière ou après 15 min, coût de 3 ticks par aller-retour. Les trades d'un même jour se chevauchent. Le seuil est calculé sur le bloc de test lui-même. Le résultat est donc indicatif.

| Modèle | Découverte, ticks nets par trade | t (jours) | Validation, ticks nets par trade | t |
|---|---|---|---|---|
| M0 | +5,2 | 2,6 | −0,9 | −0,2 |
| M2 | +3,1 | 1,6 | −2,4 | −0,6 |
| M3 | +2,9 | 1,6 | −3,9 | −1,0 |

- En découverte, M0 fait mieux que « toujours short » ou « toujours long » sur les mêmes moments (−3,2 et −2,8 ticks). Mais cet avantage **disparaît en validation**.
- **Ajouter les features VWAP dégrade le résultat**, ce qui est logique : elles parlent d'amplitude, pas de sens.
- 5 ticks sur une barrière de ~105 ticks, c'est 5 % du risque par trade. Même s'il était réel, ce serait fragile.

---

## 8. Vérifications

- **Recodage indépendant** (`scripts/r08_recode_check.py`) : 300 lignes tirées au hasard, recalculées avec de simples boucles sur les secondes brutes (sans la grille). Δ_norm 5 min, volume delta 60 min et labels : **identiques sur 300 lignes**. ATR et distance au VWAP 15 min : identiques sur 297 lignes. Sur les 3 autres, l'ATR diffère d'au plus 0,25 tick (0,1 %). La grille donne au début d'un bloc le close d'une seconde sans trade, ce qui peut élargir le range d'un tick. C'est sans effet sur les conclusions.
- Hold-out : construit dans le dataset, jamais lu par aucun script de test.

---

## 9. Limites

- **Bougies de 1 seconde** : dans une seconde, acheteurs et vendeurs ont le même prix (typique). Avec les ticks, Δ mesurerait vraiment le prix payé par chaque côté. C'est peut-être là que serait l'information.
- NQ seulement, séance 10:00 à 15:45, horizon 15 min et k = 0,5 seulement.
- Hyperparamètres fixes, non optimisés (c'est voulu, pour une comparaison juste).
- Les labels d'un même jour se chevauchent. C'est pris en compte en calculant les t sur les jours, pas sur les observations.

---

## 10. Pistes

1. **Utiliser Δ comme mesure de calme, pas de direction.** Tester s'il ajoute quelque chose à un modèle de volatilité simple (range récent, ratio de volume, heure) pour prédire |R|. Si oui, ce serait un filtre utile : par exemple, ne prendre des cassures que quand le marché n'est pas « calme » selon Δ.
2. **Classer les régimes puis trader selon eux** : la classe range est la seule que ces features aident à prévoir. Une stratégie à tester serait « mean reversion quand P(range) est haute, rien sinon ». Il faudrait la pré-inscrire, avec une baseline sans modèle.
3. **Données tick** pour recalculer Δ avec le vrai prix de chaque trade, sur quelques mois d'abord.
4. Pour la thèse DACS : ce dataset (régimes, labels par barrière, features stables) est un bon terrain pour comparer modèle figé, fenêtre glissante et poids décroissants. Mais le signal est faible, donc il faudra beaucoup de jours pour voir une différence.

---

## Fichiers

| Fichier | Contenu |
|---|---|
| `scripts/r01_convert.py` | Conversion Bruxelles → New York, 08:00–16:00, ticks |
| `lib/data.py`, `lib/features.py` | Grille par seconde, features, labels par première barrière |
| `lib/models.py`, `lib/evaluate.py` | LightGBM et logistique, comparaisons emboîtées, contrôle économique |
| `scripts/r02_build.py` | Dataset, choix de k → `results/r02_build.json` |
| `scripts/r03_univariate.py` | Spearman global, résidus, déciles → `results/r03_*.csv` |
| `scripts/r04_walkforward.py`, `r05_analyse_wf.py` | Walk-forward découverte → `results/r05_*.csv` |
| `scripts/r06_validation.py`, `r07_validation_subproblems.py` | Validation en une fois → `results/r06_*.csv`, `results/r07_*.csv` |
| `scripts/r08_recode_check.py` | Recodage indépendant |

Le dataset (`cache/dataset.pkl`) n'est pas copié dans ton dossier. Il se recrée avec r02 à partir de `cache/nq_1s_ny.npz`. Les scripts ont tourné dans un environnement Linux avec Python 3.13, LightGBM 4 et scikit-learn.
