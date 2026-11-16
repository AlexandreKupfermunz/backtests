# Test pré-inscrit sur NQ_4R_1000D (19 novembre 2026)

Pré-inscription : `results/nq_fresh/preregistration.json`. Scripts : `nq_fresh/` (n01 à n09).
Coûts : MNQ (1 tick de slippage par ordre au marché, 1,50 $ aller-retour). Les coûts NQ donnent presque les mêmes chiffres.

---

## 1. Le verdict

**Verdict pré-inscrit : COMPATIBLE partout. Rien n'est rejeté, rien n'est confirmé.**
Avec 36 à 40 trades neufs, le test ne peut voir qu'une catastrophe. Il en faudrait environ 280.

**Mais les données neuves vont contre l'avantage :**
- NY shorts : **−0,19R** sur 40 trades (B+D), **−0,17R** sur 56 trades avec C.
- Chine longs : **−0,07R** sur 36 trades (B+D), **−0,04R** sur 55 avec C.
- NY shorts sur B+D est à **−7,4R après 40 trades**. Le kill switch (−6R après 40 trades) aurait sauté.
- Ces résultats sont environ **3,6 fois plus probables si l'avantage est nul** que s'il vaut +0,30R (NY shorts, B+D). Avec C : 5,6 fois.

**L'avantage n'est pas prouvé. Les seules données vraiment neuves disent plutôt "petit ou nul".**

---

## 2. Le fichier

| Contrôle | Résultat |
|---|---|
| Période | 23 février 2024, 16:15 NY → 19 novembre 2026, 07:08 NY. 38,3 millions de barres. |
| Fuseau | **Bruxelles**. 99,9 % des réouvertures à 18:00 NY (100 % pendant les semaines de décalage US/UE). Saut de volume à 09:30 NY : ×4,9 en médiane, 99 % des jours. |
| Contrat | **Contrat principal partout** : médiane par mois entre 316 000 et 548 000 contrats par séance NY. Même volume que les anciens fichiers à 0,01 % près. |
| Août-septembre 2026 | Sur le **bon contrat** (septembre). L'ancien NQ_4R_test avait 300 à 1 300 fois moins de volume (médiane 580). Le bloc C est donc utilisable. |
| Prix | **Contrat continu ajusté** (back-adjusted). Les prix anciens sont décalés d'une constante qui change à chaque roll (par exemple +2 517 points au printemps 2024 par rapport à NQ_1min). Aucun effet sur les R (box, entrée, stop et objectif bougent ensemble). Ne pas comparer ces niveaux aux prix live. |
| Rolls | Aucun saut de prix pendant une séance. Les 40 plus grands sauts sont des réouvertures (week-end ou 18:00), plus le 9 avril 2025 à 13:20 (pause des tarifs) et le 10 novembre 2026 à 08:30 : de vrais mouvements. |
| Jours manquants | 6, tous des jours fériés NYSE. Trous > 10 min seulement les jours fériés et demi-séances. |
| Ordre du temps | 3 petites inversions (10 s au plus, 8 et 12 juin 2026). Triées. Une tombe pendant un trade NY ouvert (12 juin, sorti plus tard au stop), l'autre hors de toute position. Aucun effet. |

Blocs disponibles : **A (avant 2024) : vide.** B (13 avril-31 juillet 2026) : complet. C (3 août-11 septembre 2026) : complet, bon contrat. D : 17 et 18 novembre (NY), 17 à 19 novembre (Chine).

---

## 3. Le code

- Mon appel de `run_rule` sur les anciennes barres redonne **exactement** `results/multi/transfer_trades.csv` : 533/533 trades NY, 543/543 Chine.
- Jours déjà vus, mêmes barres range (NQ_4R, NQ_4R_test après le roll) : **mêmes trades**. NY : 100 % même R. Chine : 97,7 % (2 jours avec un petit écart : le premier jour de l'ancien fichier et un jour de roll).
- Jours déjà vus sur NQ_1min (2024 à début 2025) : même direction à 99,6 % (NY), mais d'autres prix d'entrée (barres 1 min contre barres range). R moyen proche : +0,28 contre +0,26.
- NY shorts recodé à la main, sans le code du projet : **108 jours sur 108 identiques** sur B, C, D.
- Toute la chaîne relancée une deuxième fois depuis `nq_fresh/` : résultat identique.

---

## 4. Résultats sur les jours neufs (coûts MNQ)

| Règle | Bloc | Trades | R moyen | t | Total R | Max DD | Dérive | Seuil | Verdict |
|---|---|---|---|---|---|---|---|---|---|
| NY shorts | B | 38 | −0,25 | −1,02 | −9,4 | −14,6 | −0,20 | −0,27 | COMPATIBLE |
| NY shorts | C | 16 | −0,14 | −0,47 | −2,2 | −4,4 | +0,02 | −0,59 | COMPATIBLE |
| NY shorts | D | 2 | +0,99 | | +2,0 | | | | COMPATIBLE |
| **NY shorts** | **A+B+D** | **40** | **−0,19** | **−0,76** | **−7,4** | **−14,6** | **−0,17** | **−0,26** | **COMPATIBLE** |
| Chine longs | B | 35 | −0,05 | −0,26 | −1,6 | −8,4 | −0,18 | −0,24 | COMPATIBLE |
| Chine longs | C | 19 | +0,04 | +0,15 | +0,7 | −3,1 | +0,11 | −0,43 | COMPATIBLE |
| Chine longs | D | 1 | −1,01 | | −1,0 | | | | COMPATIBLE |
| **Chine longs** | **A+B+D** | **36** | **−0,07** | **−0,42** | **−2,6** | **−8,4** | **−0,17** | **−0,24** | **COMPATIBLE** |

Seuil = avantage de référence − 2 × écart-type / √n. En dessous : incompatible.

Information (pas de verdict pré-inscrit) :

| Règle | Bloc | Trades | R moyen | t | Total R |
|---|---|---|---|---|---|
| NY shorts | B+C+D | 56 | −0,17 | −0,89 | −9,6 |
| Chine longs | B+C+D | 55 | −0,04 | −0,25 | −1,9 |
| Chine deux côtés (règle validée à l'origine) | B+C+D | 113 | +0,14 | +1,00 | +15,9 |
| NY longs (contrôle) | B+C+D | 52 | +0,17 | +0,77 | +8,9 |

---

## 5. Lecture

1. **NY shorts ne bat pas la dérive** sur les jours neufs : −0,19R contre −0,17R pour "être short à la même heure sans cassure". Sur B+C+D : −0,17 contre −0,12. Ce qui faisait l'intérêt de la règle (la cassure fait mieux que la tendance) n'apparaît pas.
2. **La période neuve est très haussière** (NQ +11 % sur le bloc B, avec un pic à +21 % début juin). NY longs, le contrôle censé faire ~0, fait +0,17R. Une règle "shorts seulement" souffre dans ce marché. C'est une explication possible, pas une excuse : un vrai avantage de cassure devrait battre la dérive même quand elle est négative.
3. **Par année, sur tout le fichier** (surtout déjà vu) : NY shorts 2024 +0,31R, 2025 +0,39R, **2026 +0,09R**. L'avantage baisse en 2026.
4. **Bloc C avec de bonnes données** : NY shorts −2,2R sur 16 trades (au lieu de −6,85R sur le contrat de décembre). Les mauvaises données exagéraient la perte, mais la période reste négative.
5. **Tout ce qui est après la fin des anciennes données** (13 avril → 18 novembre 2026, y compris 14 septembre-16 novembre déjà vu) : NY shorts 80 trades, −0,12R (t −0,71). Chine longs 80 trades, +0,05R. Chine deux côtés 159 trades, +0,18R (t 1,48).
6. **Chine deux côtés** est la seule version qui reste positive et bat la dérive et le fade sur les jours neufs. C'est la règle validée à l'origine. Mais t = 1,0 : ce n'est pas une preuve. Les shorts Chine font +0,31R sur 58 trades neufs : ne pas en tirer une nouvelle règle (choix après coup).

---

## 6. Ce qu'il faut maintenant

- Le **vrai test (bloc A, 2015-2023)** n'est pas dans ce fichier. Un export Sierra "1000 jours" ne peut pas remonter avant février 2024. Il faut une autre source de données NQ en 1 minute.
- Interdit par la pré-inscription : changer la bougie, l'objectif, le stop, les horaires, ajouter un filtre, retirer des périodes.

## 7. Fichiers

| Fichier | Contenu |
|---|---|
| `verdicts.csv` | Tous les blocs, les 4 règles, coûts MNQ et NQ |
| `trades_fresh_BCD.csv` | Les trades des jours neufs (B, C, D) |
| `code_check.csv` | Ancienne chaîne contre nouveau fichier sur les jours déjà vus |
| `timezone.csv`, `days_quality.csv`, `months_quality.csv`, `top_jumps.csv` | Contrôles des données |
| `compare_old_days.csv`, `compare_old_months.csv` | Contrat et niveau de prix contre les anciens fichiers |
| `verdict_opened.json` | Date de l'exécution du test |
