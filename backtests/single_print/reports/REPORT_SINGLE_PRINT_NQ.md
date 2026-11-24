# Single prints NQ : y a-t-il un avantage ? (25 novembre 2026)

Dossier : `Backtests/single_print/`. Code dans `sp/`, scripts `s01` à `s04`, détails dans `README.md`.
Données : cache `pre_open_box/data_cache/nq_imbalance` (NQ, barres range 4 ticks, bid/ask),
709 séances du 23/02/2024 au 19/11/2026, 38 255 023 barres.
Calendrier : découverte 60 %, validation 20 %, hold-out 20 % **jamais calculé**.
Coûts dans tous les résultats nets : 0 tick sur une limite touchée, 1 tick sur un stop ou une sortie au marché, commission 4,40 $ (0,88 tick). TP compté seulement si le prix le traverse de 1 tick.

---

## 1. Le verdict

**Non. Les niveaux de single prints ne donnent aucun avantage, ni avant ni après coûts.**

- Chaque niveau (HIGH, LOW, MID, POC, IMB), dans chaque sens, perd **la même chose qu'un niveau placebo** (la même SP décalée au hasard de 10 à 40 points).
- **4 830 réglages** testés (niveau x sens x sortie) : **0** avec t > 2 en réel, **0** en placebo. Aucun réglage ne passe la règle de sélection, donc rien à valider.
- **Même sans aucun coût**, à la toute première touche d'une SP, le prix ne rebondit pas plus souvent qu'ailleurs (48,6 % contre 48,3 % pour +16 avant -16 ticks).
- **Ta question sur la mémoire** : il n'y a rien à "oublier". Même une SP d'une seule séance ne fait pas mieux que le placebo. L'âge ne change rien.
- **Ton exemple POC -> MID** (SP baissière, prix qui remonte dedans, POC au-dessus du MID) : 650 trades, de -2,8 à -0,8 tick net par trade, pas mieux que le placebo.
- Le résultat ne dépend pas de la définition : même conclusion avec un profil RTH (09:30-16:00) et avec des lignes TPO de 5 points.

---

## 2. Ce qui a été testé

**Single print.** Profil TPO par séance Globex (18:00-17:00 New York = 00:00-23:00 Bruxelles), lettres de 30 min, lignes de 1 tick. Une SP = une suite de prix touchés par une seule lettre, hors queues aux extrêmes, au moins 4 ticks. Active dès la séance suivante (la SP du vendredi est là le lundi avant l'ouverture), gardée 60 séances.
**576 SP**, 0,81 par séance, taille médiane 74 ticks (18,5 points).

**Direction.** Haussière si la lettre créatrice finit plus haut qu'elle n'a ouvert (333 haussières, 243 baissières).

**Niveaux.** HIGH, LOW, MID, POC (volume max dans la zone), IMB (delta max dans le sens de la SP). POC et IMB sont approximatifs : le volume de chaque barre de 4 ticks est réparti sur ses 5 prix.

**Entrée contrarian.** Ordre limite au niveau : long si le prix descend dessus, short s'il monte. Rempli seulement si le prix traverse de 1 tick. Le niveau se réarme quand le prix s'éloigne de 4 points, au plus 3 trades par niveau et par séance.

**Sorties.** TP/SL fixes (4 à 160 ticks), TP/SL en taille de SP, en ATR 5 min, en ATR journalier, avec un temps maximum de 30 min, 120 min ou fin de séance ; trailing en ticks, en ATR, en taille de SP ; breakeven puis objectif ; objectif = autre niveau de la même SP.

**Placebo.** Chaque SP copiée 2 fois, décalée de 40 à 160 ticks au hasard, passée dans le même moteur.

---

## 3. Les résultats (découverte)

### 3.1 Par niveau et par sens

37 337 trades réels. Avec TP16/SL16, **tous** les niveaux perdent entre -2,9 et -3,3 ticks par trade (t de -9 à -11). Le placebo perd entre -2,9 et -3,1. L'écart réel - placebo est entre -0,4 et +0,2 tick.

Avec TP30/SL30 et la direction de la SP en plus (20 cellules) : toutes négatives, de -2,0 à -4,7 ticks.

### 3.2 La grille

| | Réel | Placebo |
|---|---|---|
| Réglages avec t > 2 | 0 | 0 |
| Meilleur t | 1,75 | 1,47 |

Le meilleur (short sur IMB, trailing 2 ATR 5 min) a aussi un placebo positif : c'est la dérive de la sortie, pas la SP.

### 3.3 Première touche, sans coûts

Seulement le premier trade de chaque niveau, sans touche ratée avant, zone jamais traversée. Part des trades où le prix fait +k ticks avant -k ticks :

| | n | +16 / -16 | +30 / -30 | +60 / -60 |
|---|---|---|---|---|
| Réel | 1 471 | 48,6 % | 48,8 % | 48,1 % |
| Placebo | 2 951 | 48,3 % | 50,4 % | 50,6 % |

Moins de 50 % partout : c'est la sélection adverse du fill (on n'est rempli que si le prix traverse le niveau). Elle touche le réel et le placebo de la même façon.

### 3.4 Mémoire (âge de la SP)

TP30/SL30, réel - placebo, en ticks : âge 1 : +0,6 ; 2-3 : -2,2 ; 4-7 : +0,1 ; 8-15 : -1,1 ; 16-30 : +0,3 ; 31+ : -1,0. Pas de pente, pas d'effet au départ. Garder les SP en mémoire n'apporte rien, mais c'est parce qu'elles n'apportent rien dès le premier jour.

### 3.5 Le reste

- Taille de la SP (en ticks ou en ATR), heure d'entrée, numéro du trade, zone déjà traversée ou non : aucune tranche ne bat le placebo de façon nette.
- 91 % des trades arrivent sur une zone déjà traversée. Le premier trade sur un niveau n'est pas meilleur (-3,0 ticks contre -0,9 pour le placebo).
- Niveau vers niveau : le meilleur des centaines de combinaisons a t = 1,46. C'est ce que le hasard donne.

---

## 4. Variantes de définition

| Variante | SP | Trades réels | Réglages t > 2 réel / placebo | 1re touche +30 avant -30 réel / placebo |
|---|---|---|---|---|
| Globex, lignes 1 tick (principal) | 576 | 52 299 | 0 / 0 | 48,8 % / 50,4 % |
| RTH 09:30-16:00, lignes 1 tick | 354 | 43 750 | 0 / 0 | 47,1 % / 49,6 % |
| Globex, lignes 5 points | 441 | 51 715 | 0 / 1 | 51,5 % / 49,8 % |

Lignes de 5 points : la première touche fait un peu mieux que le placebo (+1,7 point), sur 1 097 trades, ce qui est dans le bruit après autant de tests. Même à 51,5 %, un TP30/SL30 ne paie pas : il faudrait environ 52,2 % rien que pour couvrir le tick de glissement du stop et la commission.

---

## 5. Contrôles

- **Recodage à la main** (`s03_independent_check.py`, boucles Python tick par tick, sans le moteur) sur les 45 premières séances réelles : fills identiques sur **2 010 niveaux sur 2 010**, sorties identiques sur **13 460 sur 13 460** (TP/SL et trailing).
- Test du profil TPO sur un cas fait à la main (`tests/test_tpo.py`).
- Même calendrier, mêmes coûts, même moteur pour le réel et le placebo.

---

## 6. Ce que j'en retiens

1. **Une single print n'est pas un niveau spécial sur le NQ.** Le prix s'y comporte comme sur n'importe quel prix à la même distance.
2. **Le coût du contrarian sur limite est la sélection adverse.** On est rempli surtout quand le niveau casse. Ça coûte environ 1 à 2 points de probabilité, avant même la commission.
3. **La mémoire n'est pas la question.** Il n'y a pas d'information à garder, même pour la SP de la veille.
4. Ne pas y revenir sans un ingrédient nouveau : un filtre de contexte qui marche déjà seul (par exemple une tendance du jour), ou une donnée de nature différente (carnet d'ordres).

## 7. Relancer

| Script | Rôle | Durée (cloud 8 Go) |
|---|---|---|
| `s01_build.py` | SP, niveaux, fills, table des trajets | 100 s |
| `s02_analyse.py` | tableaux A à F, grille, sélection, rapport | 26 s |
| `s03_independent_check.py cache 10 45` | recodage à la main | 4 min |
| `s04_first_touch.py` | test de la première touche sans coûts | 5 s |

Variantes : `SP_PROFILE_MODE=RTH SP_RESULTS=results_rth` ou `SP_ROW_TICKS=20 SP_RESULTS=results_row5pts` devant chaque script.
La VM du Mac (environ 3 Go) risque de manquer de mémoire pour `s01` : il a tourné dans mon espace cloud.
