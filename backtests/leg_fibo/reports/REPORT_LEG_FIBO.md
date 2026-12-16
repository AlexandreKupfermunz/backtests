# Jambes + Fibonacci + volume profile sur NQ et ES (16 décembre 2026)

Dossier : `Backtests/leg_fibo/`. Pré-inscription : `results/preregistration.json`, écrite avant tout PnL.
Découverte 26/02/2024 → 25/08/2025, validation 26/08/2025 → 23/06/2026. **Hold-out jamais chargé.**
Jours gardés : NQ 372 + 205, ES 313 + 97. PnL en R net de coûts (MNQ 1,50 $ aller-retour, 1 tick par ordre au marché ou stop).

---

## 1. Le verdict

**Non. La zone 62-79 % se comporte comme n'importe quel autre niveau, et le POC de la jambe n'y change rien de stable.**

| Question | Réponse |
|---|---|
| Au retour à 70,5 %, le prix revoit-il le haut de la jambe plus souvent que le hasard ? | **Non.** NQ 29,1 % (découverte) et 28,9 % (validation). Hasard : 29,5 % |
| Ton réglage exact (tendance 15 min, réaction, près du POC et de 70,5 %) | **REJETÉ.** NQ −0,08R (89 trades) puis −0,37R (39 trades) |
| La tendance 10-15 min aide-t-elle ? | **Non.** |
| Filtres delta profile et order flow | Rien de stable |
| TPO (POC TPO dans la zone) | Le seul filtre qui améliore un peu partout, mais pas assez pour gagner |
| Grille (NQ) | 107 142 réglages différents, 292 avec t > 2, le hasard en donne 254. **p = 0,44.** 0 cellule sur 9 passe BH |

---

## 2. Ce qui a été codé

| Élément | Règle |
|---|---|
| Jambe | zigzag : le prix monte de L à H, puis revient de k × ATR(14). t = 1, 2, 3 min ; k = 2, 3, 5 |
| Profils | seulement le volume échangé entre L et H. POC, value area 70 %, delta par ligne, TPO |
| Tendance | EMA20 sur 10 ou 15 min, ou plus hauts et plus bas montants sur 10 ou 15 min |
| Entrées | limite à 70,5 % ; limite au POC (s'il est dans la zone) ; **réaction** (bougie haussière fermée, plus bas dans la zone, clôture dans sa moitié haute) |
| Stops | sous L ; à 88,6 % ; serré |
| Objectifs | 38,2 % ; H ; extensions 27 % et 62 % ; 1R, 2R, 3R |

Shorts symétriques. Exemples dessinés : `results/examples/NQ_exemples.png`.
Le POC tombe dans la zone 62-79 % dans seulement 16 % des jambes qui reviennent.

---

## 3. Le test le plus parlant : sans stop ni objectif choisis

Pour un marché sans mémoire, si le prix est à 70,5 % de retracement, il touche le haut avant le bas dans 29,5 % des cas. C'est de la géométrie. Écart mesuré avec cette référence, en points de % (NQ, toutes les jambes) :

| Retracement | 38,2 % | 50 % | 62 % | **70,5 %** | 79 % | 90 % |
|---|---|---|---|---|---|---|
| Découverte | −0,3 | −0,5 | −0,2 | **−0,4** | −0,6 | 0,0 |
| Validation | +2,0 | +1,6 | +0,3 | **−0,6** | +0,1 | 0,0 |

**Aucun creux ni bosse autour de 62-79 %.**

Gain moyen après un toucher de 70,5 % (en % de la taille de la jambe, avant coûts, t groupé par jour) :

| Groupe | NQ déc. | NQ val. | ES déc. | ES val. |
|---|---|---|---|---|
| Toutes les jambes | +0,9 (t 2,0) | +0,5 (0,9) | −0,1 (−0,2) | +1,0 (1,1) |
| Avec la tendance EMA 15 min | +0,1 (0,1) | −0,2 (−0,2) | −0,7 (−0,9) | +0,6 (0,4) |
| POC à ± 5 points de 70,5 % | +1,3 (0,8) | +0,7 (0,3) | −2,1 (−1,3) | −0,5 (−0,2) |
| Tendance + POC à ± 5 | +0,7 (0,3) | −2,2 (−0,7) | −1,5 (−0,6) | +1,5 (0,4) |

Le +0,9 % du NQ vaut environ 0,7 point. Un aller-retour coûte environ 1 point.

---

## 4. Ton réglage (fixé avant les résultats)

1 min, k = 3, EMA 15 min, réaction qui touche le POC et 70,5 %, POC dans la zone. Stop sous L, objectif H, une position à la fois.

| | Découverte | Validation |
|---|---|---|
| NQ, ton réglage | 89 trades, **−0,08R**, t −0,6 | 39 trades, **−0,37R**, t −1,9 |
| NQ, Fibo + tendance, sans POC | 886 trades, −0,10R, t −2,4 | 479 trades, −0,07R, t −1,4 |
| NQ, Fibo seul | 1 280 trades, −0,05R, t −1,3 | 702 trades, −0,08R, t −1,9 |
| ES, ton réglage | 89 trades, −0,14R, t −1,1 | 24 trades, −0,13R, t −0,5 |

Sur le NQ, 3 sorties sur 21 sont positives en découverte, au mieux +0,01R. 2 sur 21 en validation, au mieux +0,08R.

**Limite** : avec 89 trades, on ne peut voir qu'un avantage d'au moins ~0,25R. Un petit avantage resterait invisible ici. C'est pour cela que la section 3, avec des milliers de touchers, compte plus.

---

## 5. Les filtres

Part des réglages de la grille améliorés par le filtre (50 % = pile ou face) :

| Filtre | NQ déc. | NQ val. | ES déc. | ES val. | Lecture |
|---|---|---|---|---|---|
| Tendance EMA 15 | 43 % | 63 % | 49 % | 51 % | rien |
| POC dans la zone | 38 % | 44 % | 47 % | 39 % | rien |
| POC près de 70,5 % | 59 % | 74 % | 64 % | 32 % | instable |
| 70,5 % dans la value area | 47 % | 47 % | 64 % | 57 % | instable |
| Delta de la zone > 0 | 45 % | 60 % | 66 % | 65 % | instable |
| Plus gros delta acheteur dans la zone | 68 % | 64 % | 68 % | 28 % | instable |
| **POC TPO dans la zone** | **62 %** | **62 %** | **67 %** | **63 %** | aide un peu partout |
| Pas de single print dans la zone | 59 % | 61 % | 47 % | 43 % | instable |
| Réaction avec delta > 0 | 54 % | 48 % | 47 % | 59 % | rien |
| Absorption (delta < 0, clôture haussière) | 46 % | 52 % | 50 % | 40 % | rien |
| 2 imbalances empilées | 83 % | 51 % | 58 % | trop peu | disparaît |
| Volume ≥ 1,5 × la moyenne | 58 % | 37 % | 48 % | 64 % | instable |

Les réglages se ressemblent entre eux : ces pourcentages ne sont pas des tests indépendants.
Avec le POC TPO seul, l'entrée sur réaction (stop sous L, objectif H) passe sur le NQ de −0,04R à 0,00R, puis de −0,05R à −0,02R. C'est mieux, mais ce n'est pas un gain.

---

## 6. Le meilleur réglage en validation

Les 3 réglages NQ retenus restent positifs en validation, mais faiblement : +0,10R (t 1,0), +0,20R (t 1,6) et +0,05R (t 0,3). Les 3 de l'ES y perdent. Voici le meilleur.

NQ, 2 min, k = 3, **limite à 70,5 %**, EMA 15 min, 70,5 % dans la value area, POC TPO dans la zone, stop sous L, objectif 38,2 %.

| | Trades | R moyen | t | Gagnants |
|---|---|---|---|---|
| Découverte | 160 | +0,27 | 3,4 | 63 % |
| Validation | 63 | +0,20 | 1,6 | 59 % |

**Verdict pré-inscrit : REJETÉ** (t < 2 en validation, et sa cellule ne passe pas BH : 0,31). Les contrôles faits ensuite (`neighbours.csv`) :

- **Pour** : longs et shorts positifs sur les deux périodes ; plusieurs sorties voisines positives ; sans le TPO, le gain tombe à zéro ; contre la tendance, il est négatif.
- **Contre** : en 1 min avec k = 3, −0,04R puis +0,02R. Avec k = 2, −0,05R en découverte. Sur l'ES, −0,06R puis +0,05R. Avec une tendance mesurée par la structure 15 min, −0,06R en validation.
- C'est le meilleur réglage choisi parmi des milliers : une partie du +0,27R est forcément de la chance.

---

## 7. Vérifications

- Recodage indépendant (boucles simples, shorts codés directement, 25 jours au hasard) : NQ 498 jambes sur 498 et 277 trades sur 277 identiques. ES 520 sur 520 et 279 sur 282. Les 3 écarts viennent d'une règle du moteur : pas de trade si l'objectif est à moins de 4 ticks.
- Deuxième recodage (longs, 25 autres jours) : POC, POC TPO et minimum de TPO de la zone identiques sur 264 jambes NQ et 246 jambes ES. Trades sur réaction : 79 sur 79 (NQ) et 76 sur 76 (ES).
- Non recodés : value area, tendance, delta par ligne, imbalances, et le test du hasard lui-même.
- Entrée sur réaction 100 ms après la clôture, pour éviter le faux avantage vu dans `ml_orderflow`.

## 8. Limites

1. **Ma jambe n'est pas ton œil.** Le zigzag prend toutes les jambes assez grandes, même les moins propres.
2. Footprint NQ reconstruit : POC et delta fiables, imbalances beaucoup moins. L'ES (vrai footprint) ne trouve rien non plus.
3. Séance de 08:00 à 15:30 New York seulement. Pas d'Asie ni de Londres.

## 9. Suite possible

1. Le réglage de la section 6 peut être gelé et testé **une seule fois** sur le hold-out (24/06 → 18/11/2026, environ 100 jours, donc environ 30 trades). C'est trop peu pour confirmer, mais assez pour repérer un effondrement. Il faudrait environ 100 trades à 0,2R pour atteindre t = 2, soit un peu plus d'un an.
2. Donner 20 à 30 jambes que tu aurais tradées à la main, pour mesurer ce que ton œil garde et que le zigzag ne voit pas.

## 10. Relance

```
cd leg_fibo/scripts
python j00_minutes.py NQ ES       # bougies 1 min 24 h
python j01_build.py NQ ES         # jambes, profils, trades (≈ 15 s)
python j02_plot.py NQ 6           # images
python j03_no_exit.py NQ ES       # test sans sortie
python j04_reference.py NQ ES     # ton réglage
python j05_grid.py NQ             # grille + test du hasard (puis ES)
python j06_validation.py NQ ES
python j07_neighbours.py
python j08_recode_check.py NQ     # (puis ES)
python j09_recode_profile.py NQ   # (puis ES)
```

## 11. Tour 2 : la méthode du prof (value areas des jambes précédentes)

Pré-inscription : `preregistration_round2.json`, écrite après le calcul des fréquences et avant tout PnL. Les périodes sont les mêmes qu'au tour 1. Hold-out jamais ouvert.

**Règles** : Fibonacci 62-79 %, value area 70 % des 3 mouvements précédents du zigzag (hausses et baisses, même jour depuis 07:00), tendance EMA20 sur 30 min, 1 h ou 4 h. Pas de POC. Stop sous L, objectif H.

**Verdict : REJETÉ. Les 12 réglages perdent, en découverte et en validation, sur le NQ et sur l'ES.**

| NQ (3 tendances : 30 min / 1 h / 4 h) | Trades par jour | R découverte | R validation |
|---|---|---|---|
| 1 min, k 3, limite 70,5 %, au moins une VA couvre la moitié de la zone | 3,1 à 3,3 | −0,12 / −0,10 / −0,09 | −0,08 / −0,06 / −0,09 |
| 1 min, k 2, limite, au moins deux VA | 4,3 à 4,6 | −0,09 / −0,09 / −0,08 | −0,09 / −0,07 / −0,03 |
| 2 min, k 2, limite, au moins une VA | 3,6 à 3,8 | −0,12 / −0,09 / −0,06 | −0,06 / −0,04 / −0,01 |
| 1 min, k 2, réaction, au moins une VA | 2,6 à 2,8 | −0,04 / −0,06 / −0,07 | −0,08 / −0,10 / −0,05 |

ES : −0,17 à −0,30R en découverte, −0,01 à −0,21R en validation. Test du hasard : p = 0,34 (NQ), 0,86 (ES).

**Pourquoi la value area n'aide pas :**
- **Elle est presque toujours là.** Au moins une des 3 jambes précédentes couvre la moitié de la zone dans environ 80 % des cas. Un critère presque toujours vrai ne trie presque rien.
- **Quand elle est là, le prix ne réagit pas mieux.** Après un toucher de 70,5 % sur le NQ (jambes 1 et 2 min), il revoit le haut en premier dans 29,5 % (découverte) et 28,6 % (validation) des cas avec une VA, contre 28,4 % et 31,8 % sans VA. Le sens s'inverse d'une période à l'autre.
- **Un critère plus strict** (la moitié de la VA dans la zone) donne 28,9 % puis 29,5 %. Deux VA sur trois : 29,2 % puis 28,4 %. Le hasard : 29,5 %.
- **Sur le NQ, seul 1 réglage sur 12 fait mieux avec le filtre que sans, sur les deux périodes.**
- **Les tendances 30 min, 1 h et 4 h** ne rendent aucun réglage positif.

**Précision du test** : avec 970 à 1 718 trades par réglage en découverte, l'erreur type est d'environ 0,04R. Un avantage de 0,1R après coûts aurait été visible.

**Vérification** (`j13_recode_areas.py`) : recouvrements identiques sur 277 jambes NQ sur 278 et 289 jambes ES sur 289. Le seul écart vient d'un mouvement de quelques secondes à 08:30 et ne change pas le critère pour cette jambe.

**Règle d'arrêt appliquée** : la version automatique est abandonnée. Ce qui n'est pas testé : le choix des jambes à l'œil, les value areas des jours précédents, et des jambes précédentes d'une unité de temps plus grande.

Scripts : `j10_previous_areas.py`, `j11_frequency.py`, `j12_round2.py`, `j13_recode_areas.py`, code commun `lib/previous.py` et `lib/round2.py`.
