# Inventaire des données (p00)

Source : `../data/Data_1S.zip` (lu en flux, jamais extrait, jamais modifié).
Cache : `data_cache/<SYM>_1s.parquet` (1 seconde) et `data_cache/<SYM>_1m_filetime.parquet` (1 minute).
Scripts : `scripts/p00a_convert.py`, `scripts/p00b_inventory_checks.py`. Sorties brutes : `results/p00b_*.txt`.

## 1. Format
- Texte, séparateur `", "` (virgule + espace), une ligne d'en-tête.
- Colonnes : `Date, Time, Open, High, Low, Last, Volume, NumberOfTrades, BidVolume, AskVolume`.
- Date `AAAA/M/J` (sans zéro devant), heure `HH:MM:SS`. Une ligne = une barre de 1 seconde
  (les secondes sans trade n'existent pas).
- Aucun timestamp en double, aucun retour en arrière. Tous les prix tombent sur la grille de tick.

| Actif | Lignes 1 s | Minutes | Tick | Valeur du point |
|---|---|---|---|---|
| NQ | 34 861 532 | 970 430 | 0,25 | 20 $ |
| ES | 32 040 822 | 970 248 | 0,25 | 50 $ |
| GC | 22 122 026 | 967 771 | 0,10 | 100 $ |
| CL | 3 597 430 | 162 137 | 0,01 | 1 000 $ |
| NG | 402 396 | 36 623 | 0,001 | 10 000 $ |

## 2. Fuseau horaire : **Europe/Brussels** (confirmé)
Test : volume moyen des 5 minutes après l'ouverture ÷ volume moyen des 10 minutes avant,
en plaçant l'ouverture selon chaque hypothèse de fuseau (médiane sur tous les jours).

| Actif (ouverture) | Bruxelles | UTC | New York | Chicago |
|---|---|---|---|---|
| NQ (09:30 NY) | **6,68** | 1,29 | 1,01 | 1,07 |
| ES (09:30 NY) | **6,63** | 1,32 | 1,02 | 1,08 |
| GC (08:20 NY) | **1,67** | 0,94 | 1,06 | 0,95 |
| CL (09:00 NY) | **2,26** | 1,36 | 1,93 | 1,46 |

Contre-épreuve sur les 59 jours où l'écart Bruxelles-New York n'est pas 6 h
(décalage des changements d'heure en mars et fin octobre) : NQ 6,26 et ES 6,07 avec Bruxelles,
contre moins de 1,9 pour les autres. Le fichier est donc en heure de Bruxelles, avec l'heure d'été.
Toutes les conversions passent par zoneinfo (`lib/timezones.py`).

## 3. Dates et jours manquants
| Actif | Première date | Dernière date | Jours de semaine avec données | Jours ouvrés absents |
|---|---|---|---|---|
| NQ | 2024-03-04 | 2026-11-27 (partiel) | 709 | 6 : Vendredi saint 2024 et 2025, Noël, Nouvel An |
| ES | 2024-03-04 | 2026-11-27 (partiel) | 709 | 6 : mêmes jours |
| GC | 2024-03-04 | 2026-11-27 (partiel) | 707 | 8 : mêmes + 2026-04-03, **2026-11-05** (trou ; 11-04 et 11-06 incomplets) |
| CL | 2026-06-16 | 2026-11-27 (partiel) | 119 | 0 |
| NG | 2026-09-22 | 2026-11-27 (partiel) | **29** | **20 : trou du 2026-10-23 au 2026-11-19** |

Points importants :
- "1000D" = environ 1 000 jours **calendaires**, soit environ **700 séances**, pas 1 000.
- Le dernier jour (2026-11-27, aujourd'hui) s'arrête vers 09:37 NY : à exclure.
- Jours fériés US avec séance Globex coupée à 13:00 NY (pas de séance cash) : 19 jours sur NQ
  (Memorial Day, Juneteenth, 4 juillet, Labor Day, Thanksgiving, MLK, Presidents Day). À exclure.
- Demi-séances (fin 13:15 NY) : 6 jours (3 juillet, Black Friday, 24 décembre). À traiter à part.
- 2026-04-03 (Vendredi saint) a des données NQ/ES : à vérifier (séance spéciale possible).
- **NG n'a que 29 séances**, pas 90. CL a environ 117 séances utilisables.

## 4. Rolls de contrat : série continue **ajustée (back-adjusted)**
- Aucun saut de roll visible. Les plus grands sauts à la pause quotidienne tombent sur des jours
  de news (2025-04-23, 2025-04-03, résultats Nvidia nov. 2026), pas sur les dates de roll
  trimestrielles (2e jeudi de mars, juin, sept., déc.). ES ne montre aucun saut ces jours-là.
- Les niveaux du début sont décalés vers le haut par rapport aux vrais prix de mars 2024
  (de mémoire : NQ réel vers 18 300 contre 21 103 ici, ES vers 5 140 contre 5 803,
  GC vers 2 120 contre 2 579). Ce décalage correspond au cumul des écarts de roll.
- Conséquence : les **écarts en points sont justes** (ce qui compte pour le bracket),
  mais les niveaux de prix anciens ne sont pas les vrais. Ne jamais utiliser de mesure
  en pourcentage du prix.
- CL : deux gros gaps de week-end consécutifs (2026-07-27 : 4,35 $ ; 2026-08-03 : 6,70 $)
  et un saut à la pause du 2026-07-23 (1,24 $). Probablement des news, mais je ne peux pas
  exclure un roll mal ajusté sans le vrai prix. À vérifier dans Sierra.

## 5. Range de la fenêtre de trading de chaque compte
Range = plus haut − plus bas entre l'ouverture de référence et la coupure.

| Compte | Fenêtre | Range moyen | Médiane | $ / mini | $ / micro | Séances |
|---|---|---|---|---|---|---|
| 1 NQ | 09:30-15:55 NY | 329,5 pts | 274,5 | 6 590 $ | 659 $ | 707 |
| 2 NQ Chine | 09:30 Shanghai - 08:45 Bruxelles | 120,8 pts | 90,3 | 2 415 $ | 242 $ | 709 |
| 3 GC | 08:20-15:55 NY | 48,3 pts | 38,0 | 4 834 $ | 483 $ | 706 |
| 4 CL | 09:00-15:55 NY | 2,46 pts | 2,39 | 2 463 $ | 246 $ | 119 |
| 5 NG | 09:00-15:55 NY | 0,11 pts | 0,10 | 1 085 $ | (pas de micro) | 29 |
| ES (référence) | 09:30-15:55 NY | 64,4 pts | 54,3 | 3 219 $ | 322 $ | 707 |

Fenêtre NQ Chine : 09:30 Shanghai = 02:30 Bruxelles en hiver, 03:30 en été.
Elle dure donc 6 h 15 en hiver et 5 h 15 en été. Elle ne croise jamais la fenêtre du compte 1
(15:30-21:55 Bruxelles) : la règle anti-hedging devrait être respectée par construction.

## 6. Premières conséquences pour le bracket (à confirmer en p02-p04)
Stop éval ≈ 2 000 $. Avec 1 contrat mini :
- NQ : 100 pts de stop, soit 30 % du range RTH moyen. Raisonnable.
- NQ Chine : 100 pts de stop pour un range moyen de 121 pts. Beaucoup de brackets non résolus.
- GC : 20 pts pour 48 pts de range. Raisonnable.
- CL : 2,00 $ pour 2,46 $ de range. Beaucoup de non résolus.
- NG : 0,20 $ pour 0,11 $ de range. Le stop dépasse presque toujours le range du jour :
  le bracket 2 000/1 200 ne sera presque jamais résolu dans la journée.
Plus de contrats = stop plus serré en points. 1 mini est déjà le plus serré utile pour
NQ Chine, CL et NG ; 2 ou 4 minis n'ont de sens que pour NQ et GC.

## 7. Décisions validées (27/11/2026)
- Jours fériés US exclus ; demi-séances gardées, coupure 5 min avant la fin (13:10 NY sur NQ/ES).
- Série back-adjusted confirmée par l'utilisateur.
- NG retiré des comptes (29 séances). Remplacé par GC Asie : ouverture 09:00 Asia/Shanghai
  (pic de volume SGE/SHFE), coupure 08:45 Bruxelles. CL gardé avec avertissement (bootstrap).
