# Pre-open box breakout : résumé complet pour les prochains tests (NQ, ES, GC, BTC, CL, 6E, RTY)

Rédigé le 17 novembre 2026. À donner tel quel au prochain chat.
Projet : `~/Desktop/Coding/Personal/Quant/Backtests/pre_open_box/` (code Python + bot Sierra Chart dans `sierra_bot/`).

---

## 1. Le but des prochains tests

Télécharger environ 1000 jours de données pour **7 marchés**, puis **tout recommencer depuis le début** sur chaque marché :
- **NQ** (Nasdaq), **ES** (S&P 500), **GC** (or), **BTC** (Bitcoin CME) : le plan de départ ;
- **CL** (pétrole) : ajouté pour diversifier, avec sa propre ouverture (NYMEX 09:00 New York) ;
- **6E** (euro-dollar) : ajouté pour tester vraiment l'ouverture de Londres ;
- **RTY** (Russell 2000) : ajouté comme **test de robustesse**, pas pour diversifier (il est corrélé au NQ et à l'ES).

Concrètement :
- **les ouvertures qui ont un sens pour chaque marché** (tableau en 4.5) : New York, Chine, **Londres**, COMEX pour l'or, NYMEX pour le pétrole ;
- **les longs et les shorts testés séparément** ;
- **plusieurs R:R, plusieurs stops et plusieurs tailles de bougie** ;
- avec **la méthode apprise sur le NQ** (section 4.3).

Pourquoi :
1. **Plus de trades** et **moins de risque**, si les marchés ne sont pas trop corrélés entre eux.
2. **Un vrai test contre l'overfitting.** Appliquer les règles NQ **sans rien changer** sur d'autres marchés, c'est le test hors échantillon le plus propre qu'on puisse faire (test 1, à faire AVANT la grille).
3. **Trouver ce qui marche sur chaque marché**, même si c'est différent du NQ (par exemple les longs à Londres sur l'or ou l'euro).
4. **Plus d'historique sur le NQ.** Aujourd'hui on n'a que de janvier 2024 à novembre 2026, avec un trou d'avril à août 2026.

---

## 2. La stratégie actuelle (règles gelées, NE PAS modifier avant le test de transfert)

### Session New York (bot "PreOpenBox NY")
- Box : plus haut et plus bas de **09:00 à 09:30** heure de New York.
- Bougies de **5 minutes** reconstruites à partir de 09:30.
- Signal : la **première** bougie de 5 min qui **clôture** hors de la box. Une seule tentative par jour.
- **Shorts seulement** (les longs ne marchent pas sur le NQ, à aucun objectif).
- Entrée : **au marché**, à l'ouverture de la barre suivante.
- Stop : **l'autre côté de la box** (le haut de la box pour un short).
- Objectif : **3R**, avec R mesuré depuis le prix de remplissage réel.
- Signaux jusqu'à **15:00**, sortie forcée (flat) à **15:55** heure de New York. Jours de demi-séance : signaux jusqu'à 13:00, flat à 13:10. Pas de trade les jours fériés NYSE.

### Session Chine (bot "PreOpenBox China")
- Box : **09:00 à 09:30 heure de Pékin**. En heure de New York : 20:00-20:30 en hiver, 21:00-21:30 en été (Pékin n'a pas d'heure d'été).
- Bougies de **2 minutes**.
- Les deux côtés dans la règle validée. **Longs seulement** dans le plan prop firm (choix non validé, voir 5.3).
- Stop : l'autre côté de la box. Objectif : **5R**.
- Signaux jusqu'à **14:00 Pékin**, flat à **14:55 Pékin** (01:55 New York en hiver, 02:55 en été).

### Taille de position (comme le bot)
- Contrats = arrondi vers le bas de (risque $ ÷ (points de risque × $ par point)), **au moins 1**, **au plus 10**.
- Plafond : la perte au stop ne doit pas dépasser **1,6 × le risque** (par exemple $400 pour $250 de risque). Sinon le bot prend moins de contrats, ou saute le trade.
- Les points de risque sont mesurés de la clôture de la bougie signal jusqu'au stop.

### Coûts utilisés dans les backtests
- 1 tick de slippage sur chaque ordre au marché (entrée, stop, sortie au temps). Pas de slippage sur l'objectif (ordre limite).
- Commission : $4,50 par NQ aller-retour dans les études en R, $1,50 par MNQ dans les études en dollars.
- Moteur prudent : à chaque barre, d'abord la sortie au temps, puis le stop, puis l'objectif. Si le stop et l'objectif sont touchés dans la même barre, c'est le stop qui compte. Un stop déplacé ne compte qu'à partir de la barre suivante.

---

## 3. Les résultats obtenus sur le NQ (à garder comme référence)

Données : barres range de 4 ticks + barres 1 min, de janvier 2024 au 13 novembre 2026, **trou d'avril à août 2026**.
Découverte = jusqu'au 11 décembre 2025, validation = du 12 décembre 2025 au 13 novembre 2026.

| | Trades | R moyen | t | Max drawdown |
|---|---|---|---|---|
| NY shorts, 5 min, 3R | 328 | +0,30R | 3,07 | −20,7R |
| NY shorts, validation seule | 74 | +0,34R | 1,65 | |
| Chine les deux côtés, 2 min, 5R | 633 | +0,19R | 3,18 | −16,1R |
| Chine longs seulement | 361 | +0,27R | 3,42 | −7,3R |
| Chine shorts seulement | 272 | +0,08R | 0,91 | −25,7R |

Étude des 3 ouvertures sur le NQ (step 10, 643 jours). Grille : 12 tailles de bougie, 12 objectifs, 3 stops (box, milieu de box, ATR × 3), breakeven ou non, 2 sorties au temps.

| Ouverture | Réglages > 0, longs | Réglages > 0, shorts | Réglages avec t > 2 (découverte) | Par hasard (médiane) | p |
|---|---|---|---|---|---|
| Chine 09:30 Pékin | 91 % | 74 % | 596 | 36 | 0,08 |
| Londres 08:00 | 3 % | 9 % | 0 | 0 | 1,0 |
| New York 09:30 | 85 % | 99,7 % | 1028 | 13 | 0,02 |

- **Londres n'a aucun avantage sur le NQ** : suivre la cassure perd (−0,13R par trade en découverte). On le reteste quand même sur les autres marchés, surtout l'or.
- Le "meilleur" réglage NY de la grille utilisait un **stop ATR × 3** (les deux côtés, breakeven à 1R). Il n'a pas été retenu : il était choisi par la grille, donc plus fragile, et la règle simple (shorts, stop box, 3R) a aussi bien tenu en validation.

Tests anti-overfitting déjà faits :
- Validation hors échantillon et hold-out pré-enregistré : passés.
- Test du hasard (direction aléatoire) : le "meilleur" réglage de la grille n'est **pas** meilleur que le hasard (p = 0,18). Mais le nombre de réglages avec t > 3 l'est (p = 0,045). On garde donc la règle simple, pas le meilleur réglage de la grille.
- PBO : 0,27 à 0,35 pour les sorties, **0,52 pour les filtres d'indicateurs** (pile ou face). Donc pas de filtres.
- Plateau : presque tous les réglages proches sont positifs. Le 3R est stable dans des fenêtres glissantes de 2, 3 et 4 mois (le meilleur objectif bouge autant que le bruit, pas plus).
- Contrôle de dérive : être short à la même heure sans cassure fait +0,05R, la cassure fait +0,28R. Le signal compte.

Idées testées qui ont **échoué** sur le NQ :
- Filtres d'indicateurs (EMA, delta cumulé, etc.).
- Déplacer le stop : breakeven, escalier tous les 1R, "lock +1R à +2R", trailing en R, en ATR ou par bougie. 722 structures, aucune ne bat le stop fixe sur les deux périodes.
- Sorties partielles sur 2 ou 3 contrats.
- Entrées par ordre limite sur un pullback : **sélection adverse**. La limite rate les meilleurs trades. Les signaux qui clôturent loin de la box sont les **meilleurs** trades.
- Longs à New York, à n'importe quel objectif.

Point de vigilance : de août à novembre 2026, NY shorts a fait **−5,6R sur 39 trades**. C'est proche du kill switch (−6R après 40 trades).

---

## 4. Plan de test : tout recommencer depuis le début, sur chaque marché

On recommence **depuis zéro** sur les 7 marchés (NQ compris). On garde du NQ **la méthode et les leçons, pas les réglages**.

### 4.1 Données à télécharger (dans Sierra Chart)
- Mettre les fichiers dans `data/` du projet.
- **Barres de 1 minute** pour les 7 marchés (NQ, ES, GC, BTC, CL, 6E, RTY). Si possible, ajouter aussi des barres range ou des ticks pour NQ et ES (utile pour revérifier les stops serrés, voir 4.5).
- **Écrire le fuseau horaire de chaque fichier.** On a déjà eu un fichier en heure de Bruxelles et un autre en heure de New York. Idéal : tout en **heure de New York**.
- Session **24 h** (ne pas couper la nuit), sinon les sessions Chine et Londres n'existent pas.
- Contrat continu : noter s'il est **ajusté (back-adjusted)** ou non, et les dates de roll. **Le pétrole (CL) change de contrat chaque mois**, les autres tous les 1 à 3 mois : les rolls comptent donc plus pour lui.
- Format : date, heure, open, high, low, close, volume (comme les exports actuels).

### 4.2 Caractéristiques des contrats (à vérifier dans Sierra : Symbol Settings)

| Marché | Contrat | Micro | Tick | Valeur du point (standard / micro) | Tradeify / Bulenox | Remarque |
|---|---|---|---|---|---|---|
| Nasdaq | NQ | MNQ | 0,25 | $20 / $2 | oui / oui | Référence actuelle |
| S&P 500 | ES | MES | 0,25 | $50 / $5 | oui / oui | Très corrélé au NQ |
| Russell 2000 | RTY | M2K | 0,10 | $50 / $5 | oui / oui | Corrélé au NQ et à l'ES : test de robustesse |
| Or | GC (COMEX) | MGC | 0,10 | $100 / $10 | oui / oui | Mois actifs G, J, M, Q, V, Z |
| Pétrole | CL (NYMEX) | MCL | 0,01 | $1 000 / $100 | oui / oui | Roll chaque mois. Stocks EIA le mercredi 10:30 NY |
| Euro-dollar | 6E (CME) | M6E | 0,00005 (6E) / 0,0001 (M6E) | $125 000 / $12 500 | oui / **à vérifier** | 1 tick M6E = $1,25 |
| Bitcoin | BTC (CME) | MBT | 5,00 | $5 / $0,10 | **non** / oui | **Tradeify interdit toute crypto.** Prendre le BTC du CME, pas le spot. Le CME est fermé une heure par jour et le week-end. |

`config.py` est réglé pour le NQ (tick, valeur du point, commission). Il faudra une **config par marché**, avec la **commission réelle de chaque micro** chez la prop firm.

Remarques :
- La colonne "Tradeify / Bulenox" vient de sources tierces datées d'août 2026 (la page officielle de Tradeify n'a pas pu être ouverte). **La vérifier sur les sites des deux prop firms avant de compter sur un marché.**
- **Le BTC ne peut être tradé que chez Bulenox.** S'il marche, il ne sert pas pour un compte Tradeify.
- **Taille sur M6E :** la box fait souvent peu de ticks, donc 1 micro perd peu. Avec $250 de risque, le plafond de 10 contrats du bot peut bloquer la taille. Vérifier aussi la limite de contrats de chaque prop firm.

### 4.3 Ce qu'on garde du NQ (la méthode)
1. Le moteur prudent de la section 2 (ordre temps → stop → objectif, stop gagnant dans la même barre, 1 tick de slippage).
2. Une seule tentative par jour et par ouverture : la première bougie qui clôture hors de la box.
3. Entrée au marché à l'ouverture de la barre suivante. R mesuré depuis le prix réel.
4. Résultats en R d'abord, puis en dollars avec la taille exacte du bot (contrats entiers, min 1, plafond 1,6 × risque).
5. **Pas de filtres d'indicateurs** dans la grille (PBO 0,52 sur le NQ).
6. Choisir un **plateau** (une zone où les réglages voisins marchent aussi), jamais le meilleur réglage isolé.
7. Toutes les règles et tous les critères sont **écrits avant** de regarder les résultats.
8. Toujours comparer au hasard, à la dérive et au "fade" (l'inverse de la cassure).
9. Les idées qui ont échoué sur le NQ (stops déplacés, sorties partielles, entrées limite) ne sont **pas** dans la grille principale. On les revérifie vite à la fin, seulement sur les cases retenues (test 6).

### 4.4 Découpage des données (le même calendrier pour les 7 marchés)
- **Découverte** : les ~55 % de jours les plus anciens. On cherche ici, et seulement ici.
- **Validation** : les ~30 % suivants. On y vérifie les réglages gelés.
- **Hold-out** : les ~15 % les plus récents (environ 6 mois). On ne l'ouvre **qu'une seule fois**, à la fin (test 9).
- Même calendrier pour tous les marchés, pour tester le portefeuille sur les mêmes jours.
- Écrire les dates exactes dans `results/multi/preregistration.json` avant tout test.
- **Attention au NQ.** Les jours de janvier 2024 à novembre 2026 ont déjà été vus (sauf le trou d'avril à août 2026). Pour le NQ, les seuls jours vraiment neufs sont ceux **d'avant 2024** et ceux **du trou**. Le NQ sert donc surtout de **contrôle du code** : si la nouvelle chaîne ne retrouve pas "NY shorts" et "Chine longs" sur 2024-2026, il y a un bug.

### 4.5 La grille complète (identique pour chaque marché)

Une **case** = un marché × une ouverture × un côté. Chaque case est jugée seule.

| Dimension | Valeurs |
|---|---|
| Marchés | NQ, ES, RTY, GC, CL, 6E, BTC |
| Ouvertures | **seulement celles qui ont un sens pour le marché**, voir le tableau suivant (box de 30 min juste avant l'ouverture, en heure locale) |
| Côté | **longs seuls** et **shorts seuls**, jugés séparément (les deux ensemble seulement en information) |
| Bougie de signal | 1, 2, 3, 5, 10, 15 min |
| Objectif (R:R) | 1 ; 1,5 ; 2 ; 2,5 ; 3 ; 4 ; 5 ; 6 ; 8 ; 10 ; sans objectif (sortie au temps) |
| Stop initial | **autre côté de la box** (référence) ; milieu de la box ; extrême de la bougie signal (son plus bas pour un long) ; ATR(14) de la bougie × 1, × 2, × 3 |
| Sortie au temps | fin de session ; sortie courte |

Ouvertures testées par marché (choisies à l'avance, **ne pas en ajouter après avoir vu les résultats**) :

| Marché | New York 09:30 | Chine 09:30 Pékin | Londres 08:00 | Ouverture propre | Couples |
|---|---|---|---|---|---|
| NQ | oui | oui | oui | | 3 |
| ES | oui | oui | oui | | 3 |
| RTY | oui | oui | | | 2 |
| GC | oui | oui | oui | COMEX 08:20 NY | 4 |
| CL | | | oui | NYMEX 09:00 NY | 2 |
| 6E | | | oui | New York 08:30 (en option) | 2 |
| BTC | oui | oui | oui | | 3 |
| **Total** | | | | | **19** |

Boxes (30 min juste avant l'ouverture, heure locale) :
- New York 09:30 : box 09:00-09:30 NY.
- Chine 09:30 : box 09:00-09:30 Pékin.
- Londres 08:00 : box 07:30-08:00 Londres.
- COMEX (or) : box 07:50-08:20 NY.
- NYMEX (pétrole) : box 08:30-09:00 NY.
- New York 08:30 (euro, en option) : box 08:00-08:30 NY. 08:30 est l'heure des chiffres US (emploi, inflation). Si on garde cette ouverture, elle compte comme une case comme les autres.

Horaires (dernier signal / flat, heure locale), à confirmer et écrire dans la pré-inscription :

| Ouverture | Dernier signal | Flat | Sortie courte |
|---|---|---|---|
| New York 09:30 | 15:00 | 15:55 | 12:00 |
| Chine | 14:00 | 14:55 | 12:00 |
| Londres | 12:00 | 13:25 | 10:30 |
| COMEX (or) | 11:30 | 13:25 | 10:30 |
| NYMEX (pétrole) | 12:00 | 14:25 | 11:00 |
| New York 08:30 (euro) | 10:30 | 15:55 | 11:30 |

Remarques :
- Londres 08:00 = Francfort 09:00 : c'est la même minute. Cette ouverture couvre donc aussi l'ouverture des actions européennes.
- Le BTC n'a pas d'ouverture à lui. On teste les mêmes heures que les indices (c'est l'heure où les autres marchés bougent).
- **Pourquoi pas toutes les ouvertures partout :** chaque ouverture en plus, c'est 2 cases de plus, donc plus de chances de trouver un faux gagnant (voir 4.7). Le Russell ne prend pas Londres (rien sur le NQ à Londres, et le Russell est un indice US). Le pétrole et l'euro ne prennent pas la Chine.
- Pétrole : les stocks EIA du mercredi 10:30 tombent pendant le trade. Regarder le mercredi à part, **en information seulement**, pas pour choisir ou filtrer.
- Taille : 6 bougies × 11 objectifs × 6 stops × 2 sorties = **792 réglages par case**. 19 couples marché × ouverture, 2 côtés = **38 cases, environ 30 000 réglages** (au lieu de 48 cases si on testait toutes les ouvertures sur tous les marchés).
- **Stops serrés** (bougie signal, ATR × 1) : les coûts (slippage + commission) pèsent beaucoup plus en R. Les compter avec les vrais coûts de chaque marché. Écrire aussi un **risque minimum** par marché (par exemple 8 ticks), sous lequel on ne trade pas.
- Avec des barres de 1 min, si le stop et l'objectif sont touchés dans la même minute, on compte le stop. Pour les stops serrés avec un petit objectif, c'est pessimiste. Si une case n'est retenue qu'avec un stop serré, la revérifier sur des barres plus fines.

### 4.6 Ordre des tests

**Test 0 : contrôle des données**
- Fuseaux horaires, heures d'été (US, Europe, Chine), trous, rolls, jours fériés, demi-séances.
- Pour chaque marché, vérifier qu'il y a bien des barres dans chaque box de son tableau (NY, Chine, Londres, COMEX, NYMEX, NY 08:30).
- Pétrole : vérifier les rolls mensuels (pas de faux saut de prix dans une box un jour de roll).
- Euro : vérifier que le volume monte bien à 08:00 Londres et à 08:30 NY.
- Comparer le NQ des nouveaux fichiers avec l'ancien sur les jours en commun : les signaux doivent être identiques.

**Test 1 : transfert des règles NQ sans aucun changement (à faire AVANT la grille)**
- Pourquoi avant : une fois qu'on a vu la grille, on ne peut plus faire un test "à l'aveugle".
- Règles exactes du NQ :
  - NY shorts, 5 min, stop box, 3R ;
  - Chine, 2 min, stop box, 5R : longs, shorts, et les deux.
- Sur ES, RTY, GC, CL, 6E, BTC, et sur les jours neufs du NQ (avant 2024 et le trou de 2026). Les mêmes heures d'horloge que le NQ, même pour le pétrole et l'euro.
- Critères écrits à l'avance :
  - R moyen > 0 ;
  - même signe dans la première et la deuxième moitié des données ;
  - contrôle de dérive passé ;
  - t > 2 = "ça marche", t entre 1 et 2 = "à surveiller".

**Test 2 : la grille complète, sur la découverte seulement**
- Pour chaque case :
  - part des réglages avec R moyen > 0 ;
  - meilleur t ;
  - nombre de réglages avec t > 2 ;
  - cartes de chaleur bougie × R:R, une par type de stop.
- Ne **rien** regarder sur la validation à ce stade.

**Test 3 : le hasard et l'overfitting, case par case**
- **Test du hasard** : la même grille avec une direction aléatoire, 500 fois. Deux p : un pour le meilleur t, un pour le nombre de réglages avec t > 2.
- **Correction pour 38 cases** (Benjamini-Hochberg) sur le p "nombre de réglages t > 2". Sans ça, sur 38 cases, environ 2 passent par chance au seuil de 5 %.
- **PBO** (CSCV, 10 blocs). Attention : un PBO élevé ne tue pas une case quand presque tous les réglages sont positifs. Exemple : NY sur le NQ, PBO 0,65 mais 99,7 % des réglages shorts > 0. Ça veut dire que le "meilleur" réglage est du bruit, pas que l'avantage l'est.
- **Dérive et fade** : la cassure doit faire mieux qu'être positionné à la même heure sans cassure, et mieux que l'inverse.
- **Placebo d'horaire** : la même règle à des heures sans ouverture (par exemple box 10:30-11:00 et 12:30-13:00 NY). Si ça marche aussi bien, l'avantage ne vient pas de l'ouverture mais d'un effet général (la tendance du marché).
- **Stabilité** : signe du réglage choisi par semestre.
- **Box de 15 et 60 min** : seulement pour vérifier que 30 min n'est pas un pic isolé. Pas pour choisir.

**Test 4 : règle de décision (écrite à l'avance)**

Une case est **retenue** si tout est vrai sur la découverte :
1. au moins 100 trades ;
2. au moins 70 % des réglages avec le stop "box" ont un R moyen > 0 ;
3. le nombre de réglages t > 2 bat le hasard, après correction ;
4. la cassure bat la dérive et le fade ;
5. au moins 3 semestres sur 4 positifs avec le réglage choisi.

Choix du réglage dans une case retenue :
- Partir du stop "box". Lisser la carte bougie × R:R (moyenne avec les cases voisines) et prendre **le centre du meilleur plateau**.
- Un autre stop ne remplace le stop "box" que s'il fait mieux sur la carte lissée de la découverte **et** dans la comparaison trade par trade sur la validation.

Puis, sur la validation, avec le réglage gelé :
- R moyen > 0 et t > 1 = "confirmé" ;
- t > 2 = "fort" ;
- sinon la case est abandonnée (pas de nouveau choix).

**Test 5 : stabilité du R:R**
- Fenêtres glissantes de 2, 3 et 4 mois (pas d'un mois), comparées au bruit, comme `step21_rr_stability.py`.
- Le R:R retenu doit être celui qui "perd le moins" sur toutes les fenêtres, pas le meilleur d'une seule.

**Test 6 : revérifier vite les idées qui ont échoué sur le NQ**
- Seulement sur les cases retenues. Comparaison trade par trade, découverte et validation.
- Petite liste :
  - breakeven à 1R ;
  - escalier tous les 1R ;
  - "lock +1R à +2R" ;
  - trailing par bougie ;
  - entrée limite sur pullback (3 niveaux) ;
  - sortie partielle sur 2 contrats.
- Si rien ne bat le stop fixe sur les deux périodes, on garde la règle simple, comme sur le NQ.

**Test 7 : corrélations entre marchés**
- Corrélation des R journaliers entre les cases retenues.
- On s'attend à ce que **NQ, ES et RTY soient très corrélés**. ES et RTY risquent surtout de doubler les mêmes trades (même jour, même direction), donc presque pas de baisse du risque. **GC, CL, 6E et BTC** devraient diversifier davantage.
- Compter les jours où plusieurs cases donnent un signal dans le même sens.

**Test 8 : portefeuille**
- Combiner les cases retenues. Répartir le risque : même $ par trade, ou moins sur les cases corrélées.
- Résultats : Sharpe journalier, max drawdown, pires séries, mois positifs, Monte Carlo sur 12 mois.
- **Geler** le portefeuille (cases, réglages, poids) avant le test 9.

**Test 9 : hold-out (une seule fois)**
- Script qui refuse de tourner deux fois, comme `step07_holdout_test.py`.
- Résultats case par case et pour le portefeuille.

**Test 10 : prop firms**
- Moteur de `step22_prop_risk.py` et `pre_open/analysis/prop_rules.py`, sur toutes les données.
- Tradeify Select 50K et Bulenox 50K Option 2.
- Limites de contrats par marché, et limite de perte journalière (avec plusieurs marchés, plusieurs trades peuvent perdre le même jour).
- **Vérifier quels marchés chaque prop firm autorise** (tableau 4.2). Simuler chaque prop firm **seulement avec ses marchés permis** : pas de BTC chez Tradeify, et M6E à vérifier chez Bulenox.

**Test 11 : le bot**
- Étendre le bot Sierra Chart à plusieurs symboles : valeur du point et tick lus dans les réglages du symbole, et horaires par marché.
- Ajouter les sessions Londres, COMEX, NYMEX et NY 08:30, et les nouveaux types de stop, **seulement s'ils sont retenus**.
- Un chart par marché et par session. Revérifier que le moteur C++ donne les mêmes signaux que Python (comme pour le NQ : 100 % des jours).

### 4.7 Mise en garde : plus on teste, plus le hasard trouve des "gagnants"
- **Chaque marché ajouté crée plus de cases, donc plus de faux gagnants.** Avec 7 marchés : 38 cases et environ 30 000 réglages. Avec toutes les ouvertures sur tous les marchés, ce serait 48 cases.
- Au seuil de 5 %, environ 2 cases sur 38 "marchent" par pure chance. Sur le NQ, le hasard seul donnait déjà un meilleur t d'environ 2,4 par ouverture, et jusqu'à 36 réglages avec t > 2.
- Donc un t de 2,5 isolé ne prouve rien. Ce qui compte : un plateau large, le test du hasard corrigé pour 38 cases, la validation, puis le hold-out.
- **Pour limiter le problème :**
  - ne tester sur chaque marché que les ouvertures du tableau 4.5 ;
  - écrire ce tableau dans la pré-inscription **avant** de regarder un seul résultat ;
  - ne pas ajouter une ouverture ou un marché "pour voir" après coup. Si une nouvelle idée arrive, la tester sur le hold-out seulement si elle est écrite avant de l'ouvrir, sinon attendre de nouvelles données.
- La preuve la plus forte : **le même effet sur plusieurs marchés indépendants** (par exemple shorts NY sur NQ et sur GC). Un effet qui n'existe que sur un marché et une ouverture est plus suspect.
- **NQ, ES et RTY ne sont pas indépendants.** Si NY shorts marche sur ES et RTY, ça rend l'effet "ouverture US" plus crédible, mais ce n'est pas une preuve indépendante. Et en argent, c'est presque le même trade. **GC, CL, 6E et BTC** sont de vraies preuves indépendantes.
- **Les marchés doivent être tradables là où tu trades.** Un résultat sur le BTC ne sert à rien chez Tradeify. Vérifier les listes des prop firms avant de passer du temps sur un marché.

### 4.8 Résultats à produire
- `results/multi/preregistration.json` : dates, grille, critères, horaires (écrit avant tout test).
- `results/multi/transfer.csv` : test 1.
- `results/multi/cells_summary.csv` : une ligne par case (trades, part des réglages > 0, meilleur t, hasard, p corrigé, PBO, dérive, placebo, réglage choisi, validation).
- `results/multi_report.html` : cartes de chaleur par case et par stop, tableau de décision, corrélations, portefeuille.

---

## 5. Le plan prop firm actuel (avant les nouveaux marchés)

### 5.1 Comptes et réglages
- **Bulenox 50K Option 2 (drawdown en fin de journée)** : le plus rapide pour passer, car pas de règle de consistance dans l'évaluation et un drawdown de $2 500.
  - Évaluation : risque **$350 à $400** par trade, Max Loss 1,6 × le risque. Environ 45 % de chances de passer en un mois.
  - Une fois financé : **$250**, Max Loss $400.
- **Tradeify Select 50K** : $250 par trade dans les deux phases. Code NOV −30 % jusqu'au 30 novembre.
- Bot : New York shorts $250 ; Chine **Long Only** $250 (ou les deux côtés à $125 si on veut rester sur la règle validée).
- Paiements Tradeify Flex : ne retirer que ce qui laisse le solde à au moins $52 100 ($2 000 au-dessus du plancher bloqué).

### 5.2 Questions à poser à Bulenox avant d'acheter
1. Sierra Chart avec mon propre study ACSIL qui passe les ordres compte-t-il comme "third-party API / composite software" ($100 par mois) ? Si oui, Tradeify devient plus intéressant.
2. Le VPS est-il autorisé pour faire tourner le bot la nuit (session Chine) ?
3. Option 2, 50K : quelle est la limite de perte journalière, et le drawdown compte-t-il le profit ouvert ?

### 5.3 Ce qui reste incertain
- **Chine longs seulement** donne de meilleurs chiffres prop firm, mais la validation ne le confirme pas : les shorts ont fait mieux sur la période de validation. Une partie de l'avantage des longs vient de la hausse de nuit en 2024-2025.
- L'avantage réel peut être plus petit que dans le backtest. Toujours regarder aussi les chiffres avec **la moitié de l'avantage**.

---

## 6. Le code à réutiliser

| Fichier | Rôle |
|---|---|
| `config.py` | Constantes (à rendre par marché) |
| `pre_open/data/merge.py`, `candles.py` | Chargement, fusion range + 1 min, bougies, ATR |
| `pre_open/strategy/sessions.py` | Box, ouvertures (NY, Chine, Londres), heure d'été, fériés, demi-séances, cassures. **Ajouter COMEX 08:20, NYMEX 09:00 et NY 08:30**, et la liste des ouvertures par marché. |
| `pre_open/execution/simulator.py` | Simulateur numba. Stops existants : box, milieu de box, points, ATR (sur 5 min). **Ajouter : extrême de la bougie signal, ATR sur la bougie du signal.** |
| `step10_sessions.py`, `step11_sessions_report.py` | **Base de la nouvelle grille** : ouvertures × bougies × stops × objectifs × côtés, hasard, PBO, dérive. À rendre multi-marchés. |
| `pre_open/analysis/null_test.py`, `pbo.py` | Test du hasard et PBO |
| `step07_holdout_test.py` | Modèle de hold-out qui refuse de tourner deux fois |
| `pre_open/execution/managed_stops.py` | Moteur de trades (stop fixe, breakeven, trailing...) pour le test 6 |
| `pre_open/execution/staged_stops.py`, `limit_entry.py` | Stops par étapes, entrées limite (test 6) |
| `step21_rr_stability.py` | Stabilité du meilleur R:R en fenêtres glissantes (test 5) |
| `pre_open/analysis/prop_rules.py` | Règles Bulenox (Option 1 et 2) en numba |
| `step14_prop_firm.py` | Règles Tradeify et simulation (bootstrap par blocs de jours) |
| `step22_prop_risk.py`, `step23_phase_risk.py` | Risque par trade optimal pour les prop firms (test 10) |
| `sierra_bot/` | Bot C++ (x64 et ARM64), tests et README |
| `tests/` | Tests unitaires (simulateur, stops, limites, règles prop) |

Le `README.md` du projet liste toutes les étapes (1 à 23) et leurs résultats.

---

## 7. Phrase à coller au début du nouveau chat

> Je continue le projet pre_open_box (~/Desktop/Coding/Personal/Quant/Backtests/pre_open_box). Lis d'abord NEXT_TESTS_multi_markets.md et README.md. J'ai téléchargé environ 1000 jours de NQ, ES, RTY, GC, CL, 6E et BTC dans data/ (fuseau horaire : ..., format : ..., contrat continu ajusté : oui/non). On recommence tout depuis le début sur chaque marché : les ouvertures du tableau 4.5 (New York, Chine, Londres, COMEX pour l'or, NYMEX pour le pétrole), longs et shorts séparés, plusieurs R:R, stops et bougies, avec la méthode de la section 4 et la mise en garde de la section 4.7. Commence par écrire la pré-inscription, puis le test 0 (données), puis le test 1 (transfert des règles NQ sans changement), puis les tests 2 à 11 dans l'ordre.
