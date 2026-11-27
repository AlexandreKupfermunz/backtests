# Ajout du Daily Loss Limit (LucidFlex 50K, option DLL ON)

Date : 27-28 novembre 2026. Hold-out jamais utilisé.

## Règle
- DLL 1 200 $, soft breach (compte valide, plus de trading jusqu'à la session suivante).
- Politique : perte max d'un trade (stop + 1 tick + commissions) <= DLL - buffer = 1 100 $.
- Risque réel = min(solde - plancher - 50, risque de la phase, DLL - buffer).
- Code : `lib/lucid_rules.py` (DLL), `lib/policy.py`, `lib/montecarlo_v2.py`. Tests : `scripts/p09a_test_v2.py`.

## Optimisation (p09, p09b)
- Découverte, sens au hasard (flux B), grille par compte : éval 120, phase 1 112, phase 2 80 configs.
- Règle commune retenue par l'optimisation : éval 1 100 / 1 200, phase 1 1 100 / tout le manque, phase 2 600 / 200 (micros). Taille par compte. Fichier : `results/policy_dll.json`.

## Validation (p10, 20 000 comptes, jours de validation, flux B), EV par éval en $

| Compte | Ancien sans DLL | Ancien + DLL | Optimisé + DLL |
|---|---|---|---|
| NQ US | 200 | 209 | 254 |
| NQ Chine | 167 | 229 | 152 |
| GC US | 192 | 167 | 180 |
| GC Asie | 144 | 107 | 128 |
| ES | 142 | 159 | 117 |
| Moyenne | 169 | 174 | 166 |

Erreur standard environ 8 $. 5 évals : EV environ +870 $, P(total < 0) environ 73 %.

## Conclusions
1. Le DLL ne coûte presque rien en EV. L'option DLL ON est en plus moins chère.
2. L'optimisation ne bat pas l'ancienne config hors échantillon : paysage plat, écarts = bruit.
3. Config retenue pour le bot : ancienne config + DLL (`results/policy_final.json`), vérifiée identique à p10 "old_dll_on".
4. CL : toutes ses séances sont dans la période du hold-out. Le backtest précédent de CL utilisait donc du hold-out. CL non testé ici. Remplacement conseillé : ES.

## Phase 2 : micros 300/300 ou viser directement 55 100 $ ? (p11)

EV moyenne par éval sur NQ US, NQ Asie, GC US, GC Asie (20 000 comptes, `results/p11_p2_variants.csv`) :

| Variante P2 | B validation | B découverte | A validation |
|---|---|---|---|
| micros 300 / 300 (actuel) | 175 | 157 | 187 |
| minis, risque 1 100, viser 55 100 | 178 | 151 | 172 |
| minis, risque 600, viser 55 100 | 167 | 132 | 191 |
| micros, risque 300, viser 55 100 | 221 | 153 | 256 |

Conclusion : viser 55 100 $ avec des minis donne la même EV que les micros 300/300. La variante "micros, viser 55 100" gagne en validation mais pas en découverte : pas assez robuste pour la choisir.
