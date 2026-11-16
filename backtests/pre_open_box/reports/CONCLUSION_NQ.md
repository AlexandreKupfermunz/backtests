# Pre-open box breakout sur le NQ : conclusion (19 novembre 2026)

Projet : `~/Desktop/Coding/Personal/Quant/Backtests/pre_open_box/`. Résume les steps 1 à 23, l'étude multi-marchés (`multi/`, `results/multi_report.html`) et le test des stops en fraction de box.

---

## 1. Le verdict

Deux règles simples ont un avantage positif et régulier sur le NQ de 2024 à 2026 : **New York shorts** et **Chine longs**.

Mais cet avantage **n'est pas prouvé** :
- il n'existe que sur le NQ ;
- il ne couvre qu'une seule période (2024-2026) ;
- il ne passe pas le test du hasard strict ;
- toutes les dates NQ disponibles ont déjà servi à le trouver ou à le vérifier.

**Décision : on continue à le trader petit (prop firm, $250 par trade, kill switch), on ne grossit pas.** On attend d'abord le test sur des données NQ neuves (section 8).

---

## 2. Les règles gelées (ne rien changer)

### New York shorts
- Box : plus haut et plus bas de 09:00 à 09:30, heure de New York.
- Bougies de 5 minutes, ancrées à 09:30. Signal : la première qui **clôture** hors de la box. Une seule tentative par jour.
- **Shorts seulement.** Entrée au marché à l'ouverture de la barre suivante.
- Stop : haut de la box. Objectif : **3R**, avec R mesuré depuis le prix de remplissage.
- Signaux jusqu'à 15:00, flat à 15:55. Demi-séances : signaux jusqu'à 13:00, flat 13:10. Pas de trade les jours fériés NYSE.

### Chine longs
- Box : 09:00 à 09:30, heure de Pékin (20:00-20:30 NY en hiver, 21:00-21:30 en été).
- Bougies de 2 minutes. Première clôture hors de la box. **Longs seulement** dans le plan prop firm.
- Stop : bas de la box. Objectif : **5R**. Signaux jusqu'à 14:00 Pékin, flat 14:55 Pékin.
- La règle validée à l'origine prend les deux côtés. "Longs seulement" donne de meilleurs chiffres, mais la validation ne l'a pas confirmé.

### Taille (comme le bot)
- MNQ. Contrats = arrondi vers le bas de (risque $ ÷ (points de risque × $2)), au moins 1, au plus 10.
- Perte au stop au plus 1,6 × le risque, sinon moins de contrats ou pas de trade.

---

## 3. Ce qui va dans le bon sens

| Mesure | NY shorts | Chine longs |
|---|---|---|
| Ancienne étude (2024-01 à 2026-11, coûts NQ) | 328 trades, +0,30R, t 3,07, max DD −20,7R | 361 trades, +0,27R, t 3,42, max DD −7,3R |
| Nouvelle chaîne, coûts MNQ (2024-02 à 2026-06) | 275 trades, +0,36R, t 3,35 | 311 trades, +0,27R, t 3,08 |
| Les deux moitiés de la période | +0,35R / +0,36R | +0,24R / +0,29R |
| Réglages voisins positifs (grille, stop box) | 100 % | 91 % |
| Bat "toujours short / long à la même heure" | +0,31R contre +0,14R | +0,23R contre +0,17R |
| Placebo : même règle 1h30 ou 3h30 plus tard | −0,05R / +0,06R | +0,02R / +0,02R |
| Box de 15 ou 60 min au lieu de 30 | +0,29R / +0,20R | +0,04R / +0,12R |

- L'effet est **lié à l'ouverture** : décalé dans le temps, il disparaît.
- Il ne vient **pas seulement de la tendance du marché** : la cassure fait mieux que d'être positionné à la même heure sans cassure.
- NY shorts tient aussi avec une box de 15 ou de 60 minutes. Chine longs est plus fragile sur ce point.
- Par année (ancienne étude, NY shorts) : 2024 +0,25R, 2025 +0,40R, 2026 +0,21R.
- La nouvelle chaîne redonne **exactement** les mêmes 289 trades que l'ancienne (même entrée, même R). Le code n'est donc pas en cause.

---

## 4. Ce qui va contre

1. **Le test du hasard strict ne passe pas.** Sur NY shorts, 58 réglages ont t > 2, alors que le hasard en donne 27 au 95e centile : p = 0,018 seul. Mais après correction pour les 38 cases testées sur 7 marchés, p devient 0,68. Pour Chine longs, p = 0,17 avant même la correction. Avec seulement 18 mois de découverte, il manque de données pour trancher.
2. **Ça ne se transfère sur aucun autre marché**, règles NQ appliquées sans rien changer :
   - **ES : −0,00R** (t −0,04) sur NY shorts, alors qu'il est très corrélé au NQ ;
   - GC : +0,07R ;
   - BTC : +0,01R ;
   - CL : −0,14R ;
   - 6E : −0,14R ;
   - RTY : +0,23R sur 30 trades, mais "toujours short" fait pareil.

   Si c'était un vrai effet "ouverture US", l'ES devrait le montrer. L'avantage est donc propre au NQ, ou en partie de la chance.
3. **Une seule période.** 2024-2026, c'est surtout un marché haussier tech avec de gros chocs (avril 2025). Le NQ n'a jamais été testé en marché baissier (2022) ni en marché calme (2017).
4. **Choix faits après coup.** "Shorts seulement" à NY et "longs seulement" en Chine ont été choisis après avoir vu les résultats. C'est un degré de liberté de plus.

---

## 5. Ce qu'on a testé et qui n'aide pas (ne pas y revenir sans données neuves)

- Filtres d'indicateurs (EMA, delta cumulé, VWAP, gap...) : PBO 0,52, donc pile ou face.
- Déplacer le stop (breakeven, escalier, trailing en R, en ATR ou par bougie, "lock +1R à +2R") : 722 structures, aucune ne bat le stop fixe sur les deux périodes.
- Sorties partielles sur 2 ou 3 contrats.
- Entrées limite sur pullback : sélection adverse, elles ratent les meilleurs trades.
- **Stop plus petit (1/4, 1/2, 3/4 de la box)** : pire. NQ NY shorts passe de 97 % de réglages positifs (stop 1 box) à 24 % (stop 1/4). Le prix revient souvent un peu vers la box avant de partir.
- Ouverture de Londres : rien, ni sur le NQ ni sur l'ES.
- NY longs : positif en découverte, mais −0,07R à −0,14R en validation.
- Autres marchés : rien sur ES, GC, BTC, CL, 6E, RTY. L'or Londres longs semblait prometteur (+0,16R en découverte, p 0,039), mais il perd en validation (−0,12R).

---

## 6. Erreurs de données trouvées

- **NQ_4R_test, du 3 août au 11 septembre 2026 : contrat de décembre**, presque sans volume (300 à 3 000 contrats par séance au lieu d'environ 400 000).
  - Les 16 trades NY shorts de cette période font **−6,85R**.
  - Les 23 trades suivants, sur le bon contrat (14 septembre au 13 novembre), font **+1,21R**.
  - **L'alerte "−5,6R sur 39 trades" venait donc surtout de mauvaises données**, pas de la stratégie.
- NQ_1min : changement de contrat non ajusté le 16 décembre 2024 à 15:15 NY (saut de 296 points). Ce jour est retiré.
- Les anciens steps 1 à 23 utilisent encore ces jours. La nouvelle chaîne (`multi/`) les exclut.

---

## 7. Comment trader en attendant

- Plan inchangé : **NY shorts $250 + Chine longs $250** (ou Chine les deux côtés à $125 pour rester sur la règle validée), en MNQ, avec le bot Sierra.
- Faire ses calculs avec **la moitié de l'avantage**. Step 22 (Tradeify / Bulenox) :
  - environ +$6 600 à $6 800 sur 12 mois avec l'avantage historique ;
  - environ **+$2 600 à $3 000 avec la moitié** ;
  - environ 0 sans avantage.
- **Kill switch** : arrêter si on est à −6R après 40 trades (sur données propres). Ne pas augmenter le risque par trade avant le test de la section 8.
- Vérifier la vraie commission des micros chez la prop firm. Toutes les études utilisent $1,50 aller-retour par MNQ.

---

## 8. Prochain test : des données NQ neuves (pré-inscrit)

Les règles et les critères sont écrits **avant** d'avoir les données, dans `results/nq_fresh/preregistration.json`.

**Attention aux "1000 jours".** 1000 jours calendaires jusqu'à aujourd'hui, ça commence vers le 22 février 2024, et c'est presque tout déjà vu. Les seuls jours neufs seraient alors :
- B : 13 avril au 31 juillet 2026 (le trou, environ 80 jours) ;
- C : 3 août au 11 septembre 2026, **si** le fichier est sur le contrat principal (semi-neuf) ;
- D : après le 16 novembre 2026.

Ça fait environ 50 à 60 trades NY shorts : assez pour voir une catastrophe, pas pour prouver l'avantage. **Le vrai test, c'est la période avant 2024** (A), idéalement 2015-2023 en 1 minute.

Nombre de trades nécessaire (80 % de chances de voir t > 2) :

| | Écart-type d'un trade | Si l'avantage est entier | Si c'est la moitié |
|---|---|---|---|
| NY shorts (~130 trades par an) | 1,77R | ~280 trades, environ 2 ans | ~1 100 trades, environ 8,5 ans |
| Chine longs (~140 trades par an) | 1,52R | ~260 trades, environ 2 ans | ~1 000 trades, environ 7 ans |

Verdicts écrits à l'avance :
- **200 trades neufs ou plus** :
  - CONFIRMÉ si R moyen > 0, t ≥ 2, et la cassure bat la dérive ;
  - À SURVEILLER si R moyen > 0 et 1 ≤ t < 2 ;
  - REJETÉ sinon.
- **Moins de 200 trades** : pas de "confirmé". On dit seulement si le résultat est **compatible** avec le backtest. Il est incompatible si R moyen < avantage de référence − 2 × écart-type / √n.
- Interdit après avoir vu les résultats : changer la bougie, l'objectif, le stop, les horaires, ajouter un filtre, retirer des années.

---

## 9. Fichiers

| Fichier | Contenu |
|---|---|
| `results/final_report.html` | Ancienne étude NQ (règles finales, Monte Carlo, prop firm) |
| `results/multi_report.html` | Étude multi-marchés : fuseaux, données, test 1, grille, hasard, stops en fraction de box |
| `results/multi/preregistration.json` | Pré-inscription multi-marchés et ses amendements datés |
| `results/nq_fresh/preregistration.json` | Pré-inscription du test sur NQ neuf (section 8) |
| `multi/` et `pre_open/multi/` | Nouvelle chaîne (fuseaux vérifiés, fusion des fichiers, erreurs de données exclues) |
| `README.md` | Toutes les étapes et leurs résultats |
