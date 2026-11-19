# Écart NQ / ES : la convergence est-elle exploitable ? (19 novembre 2026)

Dossier : `Backtests/nq_es_spread/` (à côté de `pre_open_backtest/`). Scripts `scripts/s01` à `s08`, code commun dans `lib/`.
Pré-inscription : `results/preregistration.json` (écrite à 17:20, avant tout résultat ; 1 amendement daté à 17:41, avant la validation).
Calendrier : découverte 26/02/2024 → 25/08/2025 (376 jours), validation 26/08/2025 → 23/06/2026 (201 jours), hold-out 24/06/2026 → fin (103 jours) **jamais ouvert**.
Coûts : 1 tick de glissement par ordre et par contrat, 1,50 $ de commission aller-retour par micro. Taille : 4 MNQ contre b MES (b ≈ 7).

---

## 1. Le verdict

**Non. L'écart NQ / ES converge un peu, mais pas assez pour payer les coûts. Rien ne bat le hasard, rien ne tient en validation.**

- Il y a bien un retour à la moyenne de l'écart en séance (variance ratio 0,50 à 60 min). Mais après un écart de 2 ou 3 σ, l'écart ne se referme en moyenne que de 0,1 à 0,8 σ. Il faudrait 0,3 à 1,8 σ pour payer les coûts d'une paire (environ 38 $ par aller-retour).
- Grille de 475 200 réglages : 785 ont t > 2, le hasard en donne 753 en médiane. **p = 0,44.** Meilleur t : 4,61, le hasard donne 3,79 en médiane : p = 0,06.
- **Aucune cellule ne passe Benjamini-Hochberg** (meilleur p ajusté : 0,072). Deflated Sharpe du meilleur réglage : 0,001 (il faudrait 0,95).
- **Les paires perdent presque toujours** : 0 à 4 % des réglages sont positifs selon l'horizon. Le réglage médian perd 34 à 40 $ par trade, soit à peu près les coûts.
- Validation (pour information, rien n'était officiel) : les 5 réglages regardés sont **REJETÉS**. La meilleure paire de la découverte (+38 $ par trade) fait **−97 $ par trade** en validation (t = −2,0).
- Et même si ça marchait : **Apex et Tradeify interdisent d'être long ES et short NQ en même temps.**

---

## 2. Les données : les pièges traités avant tout résultat

| Piège | Ce que j'ai fait | Résultat |
|---|---|---|
| NQ ajusté | Décalage par jour = médiane de (NQ ajusté − NQ_1min non ajusté), arrondi à la valeur de la période de roll | 9 rolls mesurés (207 à 298 points chacun). Décalage 2 767 points en février 2024, 0 depuis le 14/09/2026. 584 jours de référence, 100 % à 1 point près. Le trou de NQ_1min (avril → septembre 2026) cache 2 rolls : 590 points répartis 296 / 294 au prorata du prix. |
| ES ajusté ? | Sauts à la réouverture de 18:00 comparés au NQ | **Oui, ajusté** : aucun saut de ~1 % aux rolls. ES_1R et ES_4R ont exactement le même ajustement (écart médian 0 point, 100 % à 1 point près). |
| Niveau vrai de l'ES | Pas de fichier ES non ajusté. Écart de chaque roll ES = prix × (fraction de l'écart NQ au même roll − δ). δ calé sur 3 clôtures connues du S&P 500 (+ portage jusqu'à l'échéance) | δ = 0,134 % par trimestre (0,54 % par an : l'écart de dividende S&P 500 / Nasdaq 100, cohérent). Erreurs aux 3 ancres : −5, +7 et −1 point (moins de 0,12 %). Décalage ES : 664 points en février 2024. |
| Rendements à travers un roll | r = log(1 + Δprix ajusté / prix vrai au départ) | Aucun calcul ne traverse un roll sans correction, y compris les horizons sur plusieurs jours. |
| Alignement | Dernier prix connu à chaque minute (signaux) et à chaque seconde (exécution). Dernier prix connu = ouverture de la dernière barre commencée. Remplissage = ouverture de la première barre qui commence après l'ordre | Signaux sur la minute seulement, jamais sur le bruit de la seconde. Jamais de remplissage à un prix passé. |
| ES_4R | Signalé, résultats refaits sans ces jours | 60 jours en découverte, 104 en validation. Aucun effet net clair (section 9). |
| Calendrier | Jours fériés NYSE exclus, demi-séances (entrées jusqu'à 12:55, flat 13:10), trou > 60 min exclu | 680 jours gardés sur 681. Exclu : 28/11/2025 (trou de 647 min dans les deux fichiers). La semaine du 9 au 13 mars 2026 manque dans l'ES : jours absents. |

Fichiers : `levels_rolls.csv`, `levels_check.json`, `levels_es1r_vs_es4r.csv`, `days_quality.csv`.

---

## 3. Comment NQ et ES bougent ensemble (découverte)

- **β du NQ sur l'ES** (rendements log) : 1,1 à 1,3 selon l'heure (0,94 à 1 min juste après 18:00). Glissant 60 jours (30 min) : 1,27 en médiane. Taille de couverture : 1,8 MES par MNQ.
- **Corrélation** : à 1 min, de 0,84 (18:00) à 0,96 (14:00). À 5 et 15 min, la plus basse est 09:00-10:00 (0,87-0,89), la plus haute 13:00 (0,97-0,98).
- **Régimes** (RTH, 5 min) : vol basse corr 0,88, vol haute 0,96. β : jours de CPI 1,13, FOMC 1,23, lendemains de résultats tech 1,26, autres jours 1,19.
- La version en points donne le même z que la version log (corrélation 0,996). La version β = 1 est un autre signal (corrélation 0,72-0,81) : elle contient un morceau du mouvement du marché.
- σ par tranche de 30 min est indispensable : avec un σ global, 24 % des minutes de 09:30-10:30 seraient "|z| > 2", contre 1 % l'après-midi.

Fichiers : `desc_beta_corr.csv`, `desc_versions.csv`.

---

## 4. Retour à la moyenne

| Mesure (découverte) | Résultat | Lecture |
|---|---|---|
| Variance ratio de l'écart (incréments de 1 min) | VR(5) 0,79 · VR(15) 0,65 · VR(30) 0,59 · VR(60) 0,50 (IC 95 % : 0,44-0,55) | Vrai retour à la moyenne en séance : l'écart bouge deux fois moins sur 1 h qu'une marche au hasard. |
| Autocorrélation d'une fenêtre à la suivante | 1 min −0,10 · 5 min −0,05 · 15 min 0,00 · 30 min −0,05 · 60 min −0,05 | Petit, surtout à 1 min (en partie microstructure). |
| AR(1) ancré à 09:30 | φ ≈ 0,999 à tous les pas | L'écart ne revient **pas** à son niveau de 09:30. Ce qui revient, c'est le bruit autour, pas le niveau. |
| AR(1) centré par jour | demi-vie ≈ 30 min | **Biaisé** : centrer chaque jour sur sa propre moyenne crée du retour à la moyenne artificiel. Je ne m'en sers pas. |
| Cointégration journalière (16:00, 376 jours) | Engle-Granger p = 0,22 ; Johansen trace 11,5 < 15,5 | Pas de cointégration détectée sur 18 mois. Demi-vie du résidu journalier : environ 20 jours. |
| Écart sur D jours puis les D jours suivants | D1 +0,04 · D2 +0,08 · D3 +0,01 · D5 −0,07 | Pas de convergence sur plusieurs jours. |

Fichiers : `desc_mean_reversion.csv`, `desc_summary.json`.

---

## 5. Le tableau central : à partir de quel écart ?

**Piège évité.** Avec un z glissant, z retombe **mécaniquement** quand le choc sort de la fenêtre, même si les prix ne convergent pas. Après |z| > 2, le z glissant repasse sous k/2 dans 100 % des cas en 60 min (horizons 1 à 15 min), contre 58 à 83 % pour l'écart réel. J'ai donc suivi l'écart **ancré** au début de la fenêtre du signal : c'est ce que gagne vraiment une paire.

Version β glissant global, W = 60 jours. Délai H = 60 min. Paire 4 MNQ contre b MES, prix aux clôtures de minute (sans remplissage).

| Horizon | k | Événements | Revient à 0 | Revient à k/2 | Atteint k+1 | Convergence moyenne | Brut $ | Net $ | Point mort |
|---|---|---|---|---|---|---|---|---|---|
| 1 min | 1 | 28 559 | 80 % | 86 % | 86 % | 0,35 σ | +7,8 | −29,6 | 1,7 σ |
| 1 min | 2 | 6 574 | 73 % | 83 % | 84 % | 0,55 σ | +12,2 | −25,2 | 1,7 σ |
| 1 min | 3 | 1 499 | 70 % | 82 % | 86 % | 0,63 σ | +13,6 | −23,9 | 1,8 σ |
| 5 min | 2 | 4 291 | 54 % | 71 % | 79 % | 0,24 σ | +10,5 | −27,3 | 1,0 σ |
| 5 min | 3 | 1 040 | 50 % | 69 % | 83 % | 0,80 σ | +29,6 | −8,1 | 1,0 σ |
| 15 min | 2 | 2 745 | 35 % | 58 % | 69 % | 0,19 σ | +15,0 | −23,1 | 0,6 σ |
| 15 min | 3 | 682 | 30 % | 56 % | 76 % | 0,45 σ | +33,2 | −4,9 | 0,6 σ |
| 30 min | 2 | 2 196 | 23 % | 48 % | 58 % | 0,20 σ | +21,7 | −16,5 | 0,4 σ |
| 30 min | 3 | 499 | 23 % | 44 % | 65 % | 0,45 σ | +43,0 | +4,7 | 0,4 σ |
| 60 min | 2 | 1 682 | 15 % | 35 % | 44 % | 0,08 σ | +13,2 | −25,4 | 0,3 σ |
| 60 min | 3 | 356 | 14 % | 35 % | 49 % | 0,06 σ | +11,3 | −27,2 | 0,3 σ |

Base "même horizon, sans seuil" (toutes les minutes, sens du z) : +2 à +5 $ brut. Le seuil aide un peu, mais pas assez.

**Réponse à ta question :**
- **Probable, oui** : après |z| > 2 sur 1 à 5 min, l'écart revient à mi-chemin dans 70 à 83 % des cas en une heure. Mais il touche aussi k + 1 aussi souvent : l'écart ancré s'élargit avec le temps dans les deux sens. Le taux de "convergence" seul ne dit rien.
- **Rentable, non** : le gain brut moyen (5 à 43 $) est presque toujours sous les coûts (~38 $). Sur 250 lignes du tableau complet (au moins 100 événements), **4 seulement** sont positives après coûts, entre +0,1 et +6,7 $, sans test de significativité, et avant le remplissage réel.
- Le point mort est de 1,7 σ à 1 min et de 0,3 σ à 60 min. La convergence moyenne obtenue reste en dessous, quel que soit le seuil k de 1 à 3.

Fichier complet (12 horizons × 5 seuils × 5 délais) : `desc_central_table.csv`.

---

## 6. Qui fait la convergence ?

Décomposition du gain brut de la paire en ses deux jambes (k = 3, H = 60 min) :

| Horizon | Jambe du meneur (contre son mouvement) | Jambe du retardataire (dans le sens du meneur) | Paire |
|---|---|---|---|
| 1 min | +101 $ | −87 $ | +14 $ |
| 5 min | +117 $ | −88 $ | +30 $ |
| 15 min | +119 $ | −85 $ | +33 $ |
| 30 min | +117 $ | −74 $ | +43 $ |
| 60 min | +8 $ | +3 $ | +11 $ |
| depuis 18:00 | −14 $ | +28 $ | +15 $ |

- **Horizons courts (1 à 30 min)** : après un mouvement brusque, **tout le marché se retourne**. Le meneur revient plus fort que le retardataire. Le retardataire ne "rattrape" pas, il suit le retour. La paire ne garde que la petite différence.
- **Horizons longs (60 min, depuis 18:00)** : c'est plutôt le retardataire qui rattrape, mais le gain de la paire reste petit.
- Les jambes seules gagnent ou perdent ~100 $ en moyenne avec un énorme écart-type : c'est de l'exposition au marché, pas de la convergence. La dérive moyenne à la même heure ne change presque rien à ces chiffres.

Fichier : `desc_who_converges.csv`.

---

## 7. La grille de stratégies et le test du hasard (découverte)

12 horizons (1, 5, 15, 30, 60 min ; depuis 09:30 ; depuis 18:00 ; box 09:00-09:30 ; 1, 2, 3, 5 jours) × 3 types (paire, retardataire seul, meneur seul) × 2 côtés = 72 cellules.
Dans chaque cellule : β (=1, global, par heure) × W (20, 60, 120 j) × k (1 à 3) × fenêtre (pré-ouverture, 09:30-10:30, milieu de journée, après-midi) × objectif (0 ou k/2) × stop (aucun, k+1, k+2, 1 σ en $ à la seconde) × temps (5, 15, 30, 60 min, fin de séance).
**475 200 réglages, 278 029 évaluables** (au moins 50 trades). Entrée 1 s après la clôture de la bougie, une position à la fois, il faut repasser sous k pour réarmer.

| Test | Réel | Hasard (médiane / 95e centile) | p |
|---|---|---|---|
| Réglages avec t > 2 | 785 | 753 / 1 199 | 0,44 |
| Meilleur t | 4,61 | 3,79 / 4,70 | 0,06 |
| Cellules qui passent BH | 0 sur 72 | | meilleur p ajusté 0,072 |
| Deflated Sharpe du meilleur réglage | 0,001 | | il faut 0,95 |

| Type | Part des réglages positifs (selon l'horizon) | $ médian par trade |
|---|---|---|
| Paire | 0 % à 3,9 % | −34 à −40 $ |
| Retardataire seul | 1 % à 43 % | −46 à −8 $ |
| Meneur seul | 19 % à 71 % (box, 280 réglages seulement) | −30 à +15 $ |

Au total, 16 % des réglages évaluables sont positifs (11 % avec 2 ticks). Le meilleur t (4,61, "meneur seul, 5 min, NQ fort") correspond à ce que le hasard donne une fois sur 16.

Fichiers : `discovery_cells.csv`, `discovery_top_configs.csv`, `discovery_by_horizon_type.csv`, `selection.json` (gelé à 17:39).

---

## 8. Validation (pour information seulement)

Rien n'était officiel. Comme prévu, les 3 meilleures cellules (t lissé) sont regardées pour information. L'amendement 1 (17:41, avant la validation) ajoute les 2 meilleures cellules **paire**, parce que ta question porte sur la paire.

| Réglage gelé | Découverte | Validation | Max DD validation | Référence (dérive) | Verdict |
|---|---|---|---|---|---|
| Retardataire seul, 2 jours, NQ fort, β global, k 1, 14:00-15:30, k/2, stop k+1, fin de séance | 61 tr, +239 $, t 2,92 | 46 tr, **−73 $**, t −0,83 | −5 158 $ | −28 $ | REJETÉ |
| Retardataire seul, 30 min, NQ fort, β = 1, k 1, 09:30-10:30, objectif 0, stop $, fin de séance | 291 tr, +108 $, t 3,11 | 184 tr, **−30 $**, t −0,75 | −9 670 $ | −17 $ | REJETÉ |
| Meneur seul, 5 min, NQ fort, β = 1, k 3, 09:30-10:30, objectif 0, sans stop, 30 min | 53 tr, +308 $, t 3,04 | 53 tr, +42 $, t 0,41 | −4 290 $ | −20 $ | REJETÉ (t < 1) |
| **Paire**, 15 min, ES fort, β = 1, k 3, pré-ouverture, objectif 0, sans stop, 30 min | 55 tr, +50 $, t 1,97 | 39 tr, **−13 $**, t −0,39 | −1 180 $ | −35 $ | REJETÉ |
| **Paire**, 1 min, ES fort, β global, k 3, pré-ouverture, k/2, sans stop, fin de séance | 106 tr, +38 $, t 2,68 | 83 tr, **−97 $**, t −2,02 | −8 447 $ | −40 $ | REJETÉ |

Les "gagnants" de la découverte à une jambe sont des paris sur la direction du marché (NQ fort = souvent marché haussier). Ils se retournent en validation.
**Le hold-out reste fermé** : aucun réglage n'est confirmé. Il reste disponible pour une étude NQ / ES future.

Fichiers : `validation.csv`, `validation_trades.csv` (trades de découverte et de validation, avec la référence).

---

## 9. Exécution réaliste (sur ces 5 réglages)

| Effet | Ordre de grandeur par trade |
|---|---|
| Délai 2, 3 ou 5 s au lieu de 1 s | −13 à +1 $ (paires), jusqu'à −38 $ (meneur seul, 5 s) |
| Une jambe remplie 1 à 5 s après l'autre | ±15 $ |
| Jambe ES ratée (remplie 30 s plus tard) | −11 à +7 $ ; si ça arrive 10 % du temps : ~1 $ |
| **2 ticks au lieu de 1** | **−18 à −22 $ par paire**, −5 à −16 $ par jambe seule |
| Version en points | même conclusion (paires en validation : −34 $ et −71 $) |
| Sans les jours ES_4R | aucun réglage ne devient positif et significatif en validation |

**Erreur de couverture due à l'arrondi** (1,8 MES par MNQ en médiane) :

| Taille | Erreur médiane | 90e centile |
|---|---|---|
| 1 MNQ contre 2 MES | 11 % | 23 % |
| 2 MNQ contre 3 ou 4 MES | 9 % | 13 % |
| 4 MNQ contre 7 MES (taille du test) | 4,4 % | 6,8 % |
| Meilleure paire ≤ 10 contrats (souvent 5 contre 9, ou 4 contre 7) | 1,6 % | 3,1 % |

L'arrondi change le résultat de 1 à 10 $ par trade : ce n'est pas lui qui tue la stratégie, ce sont les coûts.

Fichiers : `robustness.csv`, `hedge_rounding.csv`.

---

## 10. Contrôles

- **Recodage à la main** (`s08_independent_check.py`, sans `lib/` ni `pre_open/`, depuis les barres) : paire 1 min, **189 trades sur 189 identiques**, même PnL au centime. Meneur seul 5 min : **106 sur 106**.
- Le moteur numba et la version "trade par trade" donnent les mêmes sommes (80 réglages tirés au hasard, 0 écart).
- **La grille relancée sur ton Mac donne exactement les mêmes chiffres** que celle de mon espace de calcul (12 horizons, mêmes sommes au centime, même test du hasard).
- Grille relancée après l'ajout de la version points dans le moteur : résultats identiques.

---

## 11. En pratique pour toi (prop firm, micros)

- Une paire 4 MNQ + 7 MES coûte **38 $** par aller-retour (10 $ côté MNQ, 28 $ côté MES). Ça fait 4,75 points NQ à rattraper à chaque trade.
- Meilleure paire en découverte : +38 $ par trade, +11 $ par jour, max DD −913 $. En validation : **−97 $ par trade, −40 $ par jour, max DD −8 447 $**. Sur un compte prop de 50K (DD ~2 000 à 2 500 $), le compte saute.
- **Règles des prop firms** (pages d'aide officielles, novembre 2026) :
  - **Apex** : interdit. Exemple donné par Apex lui-même : "être short NQ et long ES". Fermeture du compte.
  - **Tradeify** : interdit, **même dans un seul compte**. ES et NQ sont dans le même groupe "Equity Index".
  - **Topstep** : interdit entre comptes, y compris "NQ et ES". Dans un seul compte, la page ne tranche pas : demander au support avant.
  - **Bulenox, MyFundedFutures** : pas de texte officiel clair trouvé sur ES contre NQ dans un seul compte. À vérifier avec eux.
  - Les trades à une jambe (retardataire ou meneur seul) sont autorisés partout, mais ils ne marchent pas non plus.

---

## 12. Ce que j'en retiens

1. **L'idée est juste sur le fond, mais l'effet est trop petit.** L'écart NQ / ES a bien un peu de retour à la moyenne en séance. Il vaut 5 à 40 $ par paire, et les coûts en prennent 38.
2. **Le "taux de convergence" est trompeur.** 70-80 % de convergence à mi-chemin ne veut rien dire quand l'écart touche aussi k + 1 dans 80 % des cas. Ce qui compte, c'est le mouvement moyen contre le coût.
3. **Les trades à une jambe ne sont pas de la convergence**, c'est de l'exposition au marché. Ce qui marchait en découverte s'est retourné en validation.
4. **Seule piste théorique** : payer moins de glissement. Sans glissement (ordres limites), les coûts tombent à ~16,5 $ et quelques cases (5 à 30 min, k = 3) deviendraient positives sur le papier. Mais c'est exactement le cas où les ordres limites ratent les bons trades (sélection adverse, vu dans l'étude des entrées limites). Ça ne se teste pas honnêtement avec des barres range sans modèle de file d'attente.
5. Le hold-out (24/06 → 17/11/2026) n'a pas été utilisé. Il reste vierge pour une prochaine idée NQ / ES.

---

## 13. Fichiers et relance

| Fichier | Contenu |
|---|---|
| `preregistration.json` | Pré-inscription et amendement daté |
| `levels_*.csv/json`, `days_quality.csv` | Niveaux vrais, rolls, contrôles de données |
| `desc_*.csv/json` | Partie descriptive (découverte seulement) |
| `discovery_*.csv`, `selection.json` | Grille, test du hasard, sélection gelée |
| `validation*.csv` | Validation pour information |
| `robustness.csv`, `hedge_rounding.csv` | Exécution, arrondi des tailles |
| `independent_check.csv` | Recodage à la main, trade par trade |

Ordre de relance (chaque commande dure moins de 3 min sur ta VM, `s04` se lance par morceaux) :
`s01_levels.py` → `s02_align.py` → `s03_descriptive.py` → `s04_grid.py R1 R5 R15` (puis R30 R60, A0930, A1800, BOX D1 D2, D3 D5) → `s05_selection.py` → `s06_validation.py` → `s07_robustness.py` → `s08_independent_check.py`.
Attention : relancer `s05` réécrit l'heure de gel de `selection.json`.

Sources des règles prop firm :
- Apex, Hedging and Correlated Instruments Rule : https://apextraderfunding.com/help-center/legacy-helpful-items/hedging-and-correlated-instruments-rule/
- Tradeify, Rules: Hedging & Correlated Products : https://help.tradeify.co/en/articles/10495868-rules-hedging-correlated-products
- Topstep, Understanding Hedging : https://help.topstep.com/en/articles/13747047-understanding-hedging
