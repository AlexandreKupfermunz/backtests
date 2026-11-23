# ML order flow, étape 1 : données, événements, trajets, features (24 novembre 2026)

Dossier : `Backtests/ml_orderflow/` (lib, scripts m01 à m08, results). Pré-inscription : `results/preregistration.json`.
Un modèle par marché : **NQ** (barres range 4 ticks) et **ES** (barres range 1 tick). Trades de **3 minutes max**.
Aucun modèle n'est encore entraîné. Validation et hold-out : jamais regardés (sauf leur nombre de jours et d'événements).

---

## 1. Ce qui est prêt

| | NQ | ES |
|---|---|---|
| Barres | 4 ticks, 38 M | 1 tick, 13,8 M |
| Jours gardés (découverte / validation / hold-out) | 372 / 205 / 104 | 313 / 97 / 103 |
| Seuil CUSUM | 56 ticks (14 points) | 11 ticks (2,75 points) |
| Événements (découverte / validation / hold-out) | 176 186 / 137 722 / 98 088 | 184 083 / 60 498 / 54 431 |
| Barres dans les 180 s qui suivent (médiane) | 440 | 223 |
| Features | 137 | 137 |

**Données ES incomplètes** : juin à août 2025 et novembre 2025 à février 2026 manquent ; septembre, octobre 2025 et mars 2026 sont partiels. La validation ES n'a que 97 jours.

**Jours retirés** : jours fériés et demi-séances (fin avant 15:50), plus 2 jours ES avant le début de la découverte.

---

## 2. Les règles (figées dans la pré-inscription)

- **Événements** : filtre CUSUM symétrique sur la clôture. On additionne les mouvements ; quand la somme des hausses atteint +h ticks, ou celle des baisses −h, on crée un événement et on remet à zéro. Plus le marché bouge, plus il y a d'événements. h = le plus petit seuil qui donne au plus 300 événements par jour en médiane (découverte). Choisi sur le **nombre** d'événements seulement.
- **Timing** : la barre i déclenche, on le sait à l'ouverture de i+1. Entrée à l'ouverture de i+1 plus 1 tick.
- **Fenêtre** : événements de 03:10 à 15:52 (New York), sortie forcée à 180 s, flat 15:55.
- **Remplissages** : TP en limite (le prix doit traverser d'1 tick), stop au marché (rempli au pire entre le stop et l'ouverture de la barre, moins 1 tick), stop d'abord si TP et stop dans la même barre, sortie au temps avec 1 tick de glissement.
- **Coûts** : commission 4 $ (NQ, ES), 1,50 $ (MNQ, MES) par aller-retour.

---

## 3. La table des trajets

Pour chaque événement, depuis P0 (ouverture de la barre d'entrée) :
- la première barre qui touche P0 + 1, + 2, ... + 64 ticks, et P0 − 1 ... − 64 (dans les 180 s) ;
- le prix de sortie au marché à 30, 60, 120, 180 s ;
- le plus haut et le plus bas atteints à ces horizons.

Avec cette table, **tous les TP/SL fixes se calculent sans resimuler**. Les trailings demanderont une simulation (étape 2).

---

## 4. Les features (137 par marché)

| Groupe | Exemples | Fenêtres |
|---|---|---|
| Ton idée 1 : volume par tick de mouvement | `askvol_per_tick_x`, `bidvol_per_tick_x`, `vol_per_tick_x` (divisés par max(mouvement, 1 barre) et par le volume normal de l'heure) | 3, 5, 10, 20, 50 barres |
| Tes idées 2 et 3 : barre imbalance | `bar_buy_imb`, `bar_sell_imb` (ratio 3:1 et volume ≥ normal), `bar_imb` continu | dernière barre |
| Tes idées 4 et 5 : nombre d'imbalances | `n_buy_imb_x`, `n_sell_imb_x`, `net_imb_x`, `imb_streak` | 3 à 50 barres |
| Delta | `delta_ratio_x`, `delta_rel_x`, delta cumulé depuis 03:00 et 09:30, divergence prix / delta | barres et 30, 60, 300 s |
| Prix | mouvement, efficacité, changements de direction | barres et secondes |
| Vitesse | durée des barres vs normale, accélération, taille moyenne des trades | barres |
| Niveaux | distances au plus haut / bas de séance, VWAP, box 09:00-09:30, veille | |
| Temps | minutes depuis 03:00 et 09:30, jour, fenêtres de news | |
| Autre marché | ES pour le modèle NQ, NQ pour le modèle ES : mouvement, delta, volume | 30, 60, 300 s |

« Normal » = médiane des 20 jours précédents, même demi-heure. Rien du jour même.

---

## 5. Contrôles

**Recodage à la main** (`m06_independent_check.py`, boucles Python simples) sur 400 événements tirés au hasard par marché :

| Contrôle | NQ | ES |
|---|---|---|
| CUSUM (l'événement se déclenche bien sur cette barre) | 400 / 400 | 400 / 400 |
| Table des trajets (64 niveaux haut et bas, prix à 30/60/120/180 s) | 400 / 400 | 400 / 400 |
| 7 features, dont l'autre marché (seulement barres déjà closes) | 400 / 400 | 400 / 400 |

Bug trouvé et corrigé pendant le travail : l'efficacité dépassait 1 (le mouvement et le chemin ne partaient pas du même point).

---

## 6. Premiers résultats (découverte seulement)

### 6.1 La barre à battre

Long ou short sur **chaque** événement, TP = SL = k ticks, sans signal :

| | Brut par trade | Net NQ / ES | Net MNQ / MES |
|---|---|---|---|
| NQ (k de 4 à 60) | −1,9 à −2,7 ticks | −2,7 à −3,5 ticks | −4,9 à −5,7 ticks |
| ES (k de 4 à 60) | −1,9 à −2,2 ticks | −2,2 à −2,5 ticks | −3,1 à −3,4 ticks |

Le brut est négatif sans signal : 2 ticks de glissement (entrée + sortie), plus la règle « le TP doit être traversé ». **Un modèle doit apporter environ +3 ticks par trade en NQ, +5 en MNQ, +2,3 en ES, +3,2 en MES, juste pour arriver à zéro.**

### 6.2 Un piège évité : le biais intra-journée

Première mesure (corrélation calculée dans chaque jour) : les distances au box, à la veille, au VWAP sortaient en tête avec des t de −20 à −38. **C'est un artefact.** Au sein d'un jour, ces distances ne sont que « le niveau du prix moins une constante ». Corréler le niveau du prix avec le mouvement suivant, à l'intérieur d'un jour, donne une corrélation négative même pour une marche au hasard (la moyenne du jour contient le futur). Avec des rangs globaux, ces mêmes features tombent à |t| < 2,3.

Les études suivantes utilisent donc uniquement la mesure globale.

### 6.3 Ce qui reste : un petit retour en arrière

Mesure globale, t calculé par jour :
- Le plus fort : après un mouvement (sens du CUSUM, direction de la barre, mouvement des 3 à 50 dernières barres, delta, imbalances nettes), le prix **revient un peu**. Spearman −0,015 à −0,024, t de −8 à −19.
- En ticks (déciles extrêmes, 180 s, sans coûts) : écart d'environ **5 ticks en NQ** et **1,5 tick en ES** entre le décile le plus bas et le plus haut. Une partie vient du rebond bid/ask (P0 est un prix de trade, souvent au ask après une hausse).
- **Ton idée 1 (volume par tick) seule** : pas de relation nette (t ≤ 2 par décile, pas de pente claire). L'idée « beaucoup de volume pour peu de mouvement = absorption = retournement » n'apparaît pas toute seule.
- **Vitesse** (NQ) : quand les 10 dernières barres sont très rapides, le prix revient davantage (−4,9 ticks dans le sens du mouvement, t −3,1).

Conclusion de l'étape 1 : **aucune feature seule ne passe les coûts**. Le meilleur écart univarié (~2,5 ticks de chaque côté de la moyenne en NQ) est sous la barre de ~3 ticks. Le ML n'a de chance que si les combinaisons ajoutent beaucoup. C'est possible, mais ce n'est pas l'hypothèse la plus probable.

---

## 7. Étape 2 proposée

1. **Sorties** : familles pré-inscrites (TP/SL fixes depuis la table ; TP + trailing ; trailing seul ; trailing par paliers ; breakeven ; sortie au temps 30/60/120/180 s), simulation numba pour les trailings.
2. **Cibles** : résultat net en ticks, long et short, pour 3 ou 4 sorties choisies à l'avance (pas les milliers).
3. **Modèle** : LightGBM, walk-forward dans la découverte (purge 3 min, embargo 1 jour), un poids par jour égal (sinon avril 2025 domine).
4. **Mesure** : résultat net par trade au-dessus d'un seuil de prédiction, contre la référence « même sortie, même heure, sans modèle », test du hasard, Deflated Sharpe.
5. Validation une seule fois sur les réglages gelés. Hold-out fermé.

---

## 8. Relancer

| Script | Rôle | Où | Durée |
|---|---|---|---|
| `m01_convert_es.py` | ES zip → parquet avec NumberOfTrades | Mac | 12 s |
| `m02_days.py NQ` / `ES` | jours gardés, barres 02:30-15:55 | cloud (8 Go) | 6-16 s |
| `m03_cusum_threshold.py` | choix du seuil CUSUM | cloud | 1 min |
| `m04_events_paths.py NQ` / `ES` | événements + table des trajets | cloud | 2-5 s |
| `m05_features.py NQ` / `ES` | features | cloud | 8-15 s |
| `m06_independent_check.py` | recodage à la main | cloud | 13 s |
| `m07_univariate.py` | barre à battre + corrélations | cloud | 5 min |
| `m08_deciles.py` | effets en ticks par décile | cloud | 30 s |

Le NQ parquet vient de `pre_open_backtest/data_cache/nq_imbalance/part0` + `part1` (concaténés). La VM du Mac (3,9 Go) ne tient pas `m02` à `m05` en mémoire. Les gros fichiers (`data_cache/`, ~3 Go) sont dans mon espace cloud, pas sur ton Mac.
