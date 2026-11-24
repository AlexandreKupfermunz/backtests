# Volume gap sur le NQ (25 novembre 2026)

Dossier : `Backtests/volume_gap/`. Scripts `scripts/v01` à `v06`, code commun dans `lib/`.
Pré-inscription : `results/preregistration.json` (00:10, avant tout PnL).
Calendrier (le même que `nq_footprint`) : découverte 26/02/2024 → 25/08/2025, validation 26/08/2025 → 23/06/2026, hold-out 24/06 → 18/11/2026 **jamais ouvert**.
Coûts MNQ : 0,75 point de commission aller-retour, 1 tick de glissement sur les stops et les sorties au marché. Les entrées et les objectifs sont des ordres limites, remplis seulement si le marché les dépasse d'1 tick. PnL en points pour 1 micro.

---

## 1. Le verdict

**Non. Telle qu'on peut la mesurer ici, l'idée ne donne pas d'avantage après coûts, ni sur le NQ ni sur l'ES.**

- **Ton réglage exact** (fixé avant les résultats : 1 min, n = m = 2, x = 25 %, test cumulatif ≥ 70 %, POC proches, 2 imbalances consécutives, entrée sur la pile) : **il perd sur 11 des 12 sorties en découverte** (−0,3 à −1,9 point par trade, environ 1 trade par jour). En validation, il gagne sur 7 sorties sur 12 (au mieux +2,1 points, t = 1,1). Il ne tient donc pas d'une période à l'autre.
- **Entrer au bord loin du gap** (le haut d'un gap baissier) **perd nettement**, sur les deux périodes (t de −1,4 à −5,8).
- **Grille** : 847 776 réglages évaluables sur le NQ. 4 179 ont t > 2, et le hasard en donne 3 051 en médiane : **p = 0,32**. **Aucune des 16 cellules ne passe BH** (meilleur p ajusté : 0,24). Sur l'ES (vrai footprint) : p = 0,70, aucune cellule.
- **Validation** (pour information) : les 3 réglages retenus sur le NQ retombent tous à zéro ou en négatif (+20 → +1,4 ; +11 → −2,6 ; +3,6 → −1,3 points par trade). Même chose sur l'ES. **Tous REJETÉS.**

---

## 2. La définition codée

À partir de ton message et de ta capture du 09/10/2026 à 15:35 (heure de New York, donc 21:35 à Bruxelles), que j'ai **retrouvée dans les données** :

| Élément | Règle |
|---|---|
| Bougie du gap | amplitude ≥ 1,5 ou 2 ATR, au moins 5 lignes, sens donné par O → C |
| Lignes | 1 point (4 ticks) sur le NQ, comme ton graphique ; 1 tick sur l'ES |
| Zones | x % des lignes en haut, x % en bas ; le gap = les lignes du milieu |
| Test volume « bougie seule » | part du volume de la bougie dans le haut + le bas ≥ seuil |
| Test volume « cumulatif » | même part, sur le profil cumulé des bougies i − n … i + m (ton idée du volume cumulatif) |
| POC | POC des n bougies avant au-dessus du gap (gap baissier), POC des m bougies après en dessous, tous deux à moins de D × hauteur de la bougie |
| Imbalances | diagonales, 400 %, volume ≥ 5, comptées dans le gap et dans le sens du gap |
| Entrée | ordre limite placé à la clôture de i + m, **dans le sens du gap** (vente dans un gap baissier quand le prix remonte) : bord proche, milieu, bord loin, ou bas de la pile d'imbalances |

Ce qu'on a appris en codant :
- **Ta capture utilise des lignes de 1 point, pas d'1 tick.** Une fois en lignes de 1 point, le footprint reconstruit colle très bien à ta capture : 63×16 et 83×29 contre 64×17 et 88×27, POC 66×66 contre 65×66. Les POC avant et après sont aux mêmes niveaux.
- **Le ratio des imbalances est 400 %** sur ton graphique (3,78× n'est pas en rouge, 4,65× l'est).
- **Sur ta propre bougie, seulement 49 % du volume est dans les 25 % hauts + bas.** Le test « bougie seule » rate donc ton exemple. Le test cumulatif l'attrape (73 à 80 %), comme tu le pensais.
- Ton exemple est détecté avec une pile de 3 imbalances vendeuses (31110 à 31112,75), celle où tu aurais placé ton ordre. Image : `results/examples/NQ_20261009_1535.png`. Ce jour est dans le hold-out : je ne l'ai utilisé que pour vérifier le dessin, aucun PnL.

---

## 3. Ton réglage, découverte et validation (NQ, une position à la fois)

PnL moyen par trade (points, après coûts), selon l'entrée. 375 à 383 trades en découverte, 201 à 212 en validation.

| Entrée | Découverte : min / médiane / max sur les 12 sorties | Validation : min / médiane / max |
|---|---|---|
| Pile d'imbalances | −1,90 / −0,97 / +0,22 | −1,84 / +0,53 / +2,13 |
| Milieu du gap | −1,67 / −0,67 / +0,43 | −2,44 / +0,55 / +3,34 |
| Bord loin | −2,96 / −1,77 / −0,74 | −5,43 / −1,98 / −1,41 |

- Le meilleur cas de validation (milieu, stop au-delà du gap, 1,5 R, sortie à 30 min : +3,1 points, t = 2,2) **perdait en découverte** (−0,6). C'est le comportement du bruit.
- Sur l'ES (vrai footprint), le même réglage perd presque partout : en découverte, les 12 sorties sont négatives avec l'entrée sur la pile.
- Le trade **miroir** (même entrée, sens inverse) ne gagne pas non plus de façon régulière : il n'y a pas d'avantage caché « dans l'autre sens ».

Fichiers : `NQ_reference.csv`, `NQ_reference_trades.csv` (chaque trade), et la même chose pour l'ES.

---

## 4. La grille et le test du hasard (découverte)

12 096 détections (volume × POC × imbalances × ATR, pour chaque t, n, m, x) × 4 entrées × 2 expirations × 12 sorties.

| | NQ (footprint reconstruit) | ES (vrai footprint) |
|---|---|---|
| Réglages évaluables (≥ 30 trades) | 847 776 | 717 720 |
| Part des réglages positifs | 26 % | 8 % |
| Réglage médian | −0,96 pt par trade (≈ les coûts) | −0,75 pt |
| Réglages avec t > 2 : réel / hasard (médiane) | 4 179 / 3 051 | 326 / 515 |
| p (nombre de t > 2) | **0,32** | **0,70** |
| Meilleur t : réel / hasard (médiane) | 4,7 / 4,0 (p = 0,17) | 3,7 / 3,5 (p = 0,40) |
| Cellules qui passent BH | **0 sur 16** | **0 sur 16** |

**Le footprint apporte-t-il quelque chose par rapport à l'impulsion seule ?** On compare chaque réglage au même trade pris sur toutes les bougies d'impulsion (sans test de volume, de POC ni d'imbalances) :

| Filtre | NQ : part qui bat l'impulsion seule | ES |
|---|---|---|
| Test volume « bougie seule » / « cumulatif » | 52 % / 49 % | 48 % / 47 % |
| POC proches (D 0,35 / 0,7) | 52 % / 52 % | 51 % / 48 % |
| 2 imbalances consécutives | **56 %** | **43 %** |
| 3 imbalances ou plus | 48 % | 38 % |

À peu près 50 % partout, c'est-à-dire pile ou face. Le seul filtre un peu meilleur sur le NQ (2 imbalances consécutives, 56 %) est **moins bon que le hasard sur l'ES**, où les imbalances sont vraies. Dans `nq_footprint`, on avait vu que les imbalances reconstruites sont la partie la moins fiable. Ce petit +6 % ressemble donc plutôt à un artefact de la reconstruction.

Fichiers : `*_discovery_cells.csv`, `*_discovery_null.json`, `*_discovery_grid.parquet`, `*_filters_vs_baseline.csv`.

---

## 5. Validation (pour information)

| Marché | Réglage gelé | Découverte | Validation | Verdict |
|---|---|---|---|---|
| NQ | 2 min, n 2, m 2, x 25 %, cumulatif ≥ 70 %, POC 0,35, ≥ 2 ATR, bord proche, stop gap 1,5 R, 30 min | 74 tr, +20,1 pts, t 4,7 | 32 tr, **+1,4**, t 0,2 | REJETÉ |
| NQ | 3 min, bougie seule ≥ 70 %, POC 0,35, ≥ 3 imbalances, bord loin, stop bougie 1 R | 86 tr, +11,4, t 3,6 | 55 tr, **−2,6** | REJETÉ |
| NQ | 1 min, n 1, m 2, x 33 %, cumulatif ≥ 60 %, pile de 3, milieu, TP/SL 20/20 | 202 tr, +3,6, t 2,6 | 176 tr, **−1,3** | REJETÉ |
| ES | 3 réglages | +1,2 à +5,0 | −1,2 à −2,8 | REJETÉS |

Le premier réglage NQ (+20 points par trade en découverte) est l'exemple typique de surapprentissage : c'est le meilleur parmi ~55 000 réglages de sa cellule, et il disparaît dès qu'on change de période.

---

## 6. Limites (à lire avant de conclure trop vite)

1. **Footprint reconstruit sur le NQ.** Les volumes par ligne et le POC sont bons (vérifié sur ton exemple), les imbalances le sont moins. L'ES avec des barres de 1 tick contrôle ce point, et il ne trouve rien non plus.
2. **Ma définition n'est pas ton œil.** Les gaps détectés au hasard (`results/examples/`) ressemblent à des volume gaps, mais beaucoup sont moins « propres » que ton exemple : il reste du volume au milieu. Si tu trouves des exemples qui ne te conviennent pas, dis-moi pourquoi et on resserre la définition.
3. **Une seule zone codée** (les lignes du milieu de la bougie). La zone « style FVG » (entre le bas des bougies d'avant et le haut des bougies d'après), que tu as tracée sur une capture, n'est pas testée.
4. **Sens du trade** : j'ai lu « ordres limites dans le sens opposé » comme « l'ordre est placé contre le mouvement, et on trade dans le sens du gap quand le prix revient » (vente dans un gap baissier). Le trade miroir, calculé partout, ne gagne pas non plus de façon régulière.

---

## 7. Ce que j'en retiens

1. **Le test de volume doit être cumulatif.** Sur la bougie seule, même ton exemple échoue.
2. **Le bord loin du gap est la pire entrée.** Quand le prix remonte jusqu'en haut d'un gap baissier, il a tendance à le traverser.
3. **Ni le creux de volume, ni les POC, ni les imbalances ne font mieux que l'impulsion seule.** Et l'impulsion seule perd à peu près les coûts.
4. Pour aller plus loin, il faudrait un **vrai footprint NQ** (barres de 1 tick ou ticks exportés depuis Sierra Chart), et une liste de tes gaps tradés à la main pour caler la définition sur ton œil.

---

## 8. Relance

```
cd volume_gap/scripts
python v01_candles.py NQ ES        # barres + bougies 1/2/3/5 min + footprints (≈ 30 s)
python v02_events.py NQ            # candidats + toutes les sorties, 48 groupes (≈ 10 min)
python v02_events.py ES
python v03_discovery.py NQ 200     # grille + test du hasard (≈ 5 min ; en morceaux sur ta VM)
python v03_discovery.py ES 200
python v04_reference.py NQ ES      # ton réglage, découverte + validation
python v05_validation.py NQ ES     # sélection gelée + validation
python v06_plot_gaps.py NQ 12      # images de gaps détectés
python v06_plot_gaps.py NQ 0 "2026-10-09 15:35"   # une bougie précise (t = 1)
```
Les fichiers de travail (`data_cache/`) ne sont pas copiés sur ton Mac (plusieurs centaines de Mo) : `v01` et `v02` les recréent.
