# Modélisation du risque d'arrêt dans les deux prochains tours

Ce document décrit le protocole, les scores, la calibration et les limites du
modèle de risque d'arrêt (`pit_within_2_laps`, mise à jour du 14 décembre 2026).
Il prédit la probabilité d'un arrêt **observé** au tour n+1 ou n+2 après la fin
du tour n ; il ne recommande pas le moment optimal pour s'arrêter.

### Données et protocole

Les six endpoints `laps`, `pit`, `weather`, `race_control`, `stints` et
`intervals` couvrent **86 courses** : 16 en 2023, 24 en 2024, 24 en 2025 et 22 en
2026 (`stints` et `intervals` couvrant 86/86 courses incluses).
Six courses initiales de 2023 sont exclues parce qu'OpenF1 ne renvoie pas de
labels d'arrêt. Sur 96 508 tours sources, 92 728 ont un label observable.
Un positif nécessite un arrêt horodaté après la fin du tour source ; un négatif
nécessite les deux tours suivants consécutifs et terminés. Les horizons
incomplets sont censurés ; les sources sans temps exploitable sont signalées.

Dans `data/processed/pit_risk_v2/` (22 variables contre 14 en `pit_risk_v1`),
aux 14 caractéristiques initiales s'ajoutent les variables causales issues de
`stints` (`feature_compound`, `feature_tyre_age_at_start`,
`feature_stint_tyre_age`, jointes uniquement sur `lap_start <= lap_number`, sans
`lap_end`) et de `intervals` (`feature_interval_ahead`, `feature_gap_to_leader`,
`feature_is_lapped`, `feature_interval_age_seconds`, `feature_interval_delta_1`,
jointes par *forward-fill* causal à `interval_us <= end_us`). Les identifiants de
pilote, l'année, la longueur finale de course, `lap_end` et les événements futurs
ne sont pas des caractéristiques. Il n'y a toujours pas de télémétrie
complète ni de température interne/usure physique des pneus, ni de table sourcée
de tours nominaux.

- **Entraînement :** 42 755 sources observables de 2023–2024.
- **Validation :** 25 264 sources de 2025 ; sélection par average precision
  (résumé de la courbe précision-rappel), puis seuil maximisant F1.
- **Évaluation :** 24 709 sources de 2026, avec 1 620 positifs (6,56 %).

Les baselines sont des fréquences ajustées uniquement sur les labels
observables de 2023–2024, pas des modèles entraînés avec les 22 variables :

- **Constante :** chaque source reçoit la prévalence positive globale du train.
- **Âge (`pit_hazard`) :** les sources sont groupées par tranches de trois tours
  depuis le dernier arrêt (`0–2`, `3–5`, etc.). Pour chaque tranche, le taux
  positif est lissé vers la prévalence globale :
  `(positifs + 20 × prévalence_train) / (effectif + 20)`. Les 20 équivalent à
  des observations a priori ; une tranche absente utilise la prévalence globale.
- **Circuit × âge :** même calcul par circuit et tranche, lissé vers la
  prévalence globale ; une combinaison absente retombe sur la baseline âge.

Pour les comparaisons binaires, les seuils sont ensuite choisis sur 2025 selon
la règle évaluée (F1 ou budget). Le Top-3 classe directement les scores et n'a
pas de seuil.

Huit configurations Logistic Regression, HGB et CatBoost sont comparées sur
`pit_risk_v2`. CatBoost (200 arbres, profondeur 5, taux 0,03 et régularisation
L2 5) est
sélectionné sur 2025 : average precision **0,1798** (contre `0,1632` en `v1` et
`0,0937` pour la baseline lissée). Le modèle reste entraîné sur 2023–2024 ; il
n'est pas réentraîné sur sa validation.

### Comparatif `pit_risk_v1` (14 var.) → `pit_risk_v2` (22 var.)

| Métrique — évaluation 2026 | `pit_risk_v1` (14 var.) | `pit_risk_v2` (22 var.) | Évolution |
|---|---:|---:|---|
| Average Precision globale ↑ | 0,163057 | **0,180059** | `+0,0170` (+10,4 %) |
| AP sur les 11 dernières courses ↑ | 0,1584 | **0,1890** | `+0,0306` (vs `0,1119` local) |
| Précision seuil F1 / Fausses alertes | 17,42 % / 2 684 | **18,50 % / 2 238** | `-446` fausses alertes |
| Objectif 30 % : Préc. / Arrêts détectés | 28,08 % / 75 (8,93 %) | **31,28 % / 121 (14,40 %)** | objectif tenu, +46 arrêts |
| Brier Platt 2026 ↓ | 0,058657 | **0,058232** | meilleur de `+0,00043` |
| Hit-Rate Top-3 causal ↑ | 62,98 % (+8,21 pts) | **66,37 % (+11,60 pts)** | `+3,39 pts`, 0 ex-æquo frontière |
| Budget dur ≤ 15/GP : Préc. / Arrêts | 9,39 % / 31 (3,69 %) | **15,55 % / 37 (4,40 %)** | épuisement précoce résolu |
| Budget moyen ≤ 15/GP (sans cap) | 14,48 % / 52 (6,19 %) | **13,92 % / 55 (6,55 %)** | toujours insuffisant en alerte |

L'apport des gommes et des écarts devant améliore nettement le classement
(Top-3, AP, objectif 30 %), mais ne lève pas le verrou des alertes sous budget :
la part irréductible d'imprévisible (neutralisations après `n`, stratégie écurie,
pas de simulation de sortie des stands) maintient les alertes automatiques sous
les 7 % de rappel par événement à budget réaliste.

### Résultats et apport des anciennes saisons (`pit_risk_v2`)

Sur toutes les courses 2026 :

| Prédicteur | Average precision ↑ | Brier ↓ | Précision des alertes | Rappel des sources positives |
|---|---:|---:|---:|---:|
| Probabilité constante | 0,0656 | 0,06127 | 6,56 % | 100 % |
| Fréquence lissée | 0,0967 | 0,06043 | 10,96 % | 30,25 % |
| CatBoost historique (`v2`) | **0,1801** | **0,05881** | **18,50 %** | **31,36 %** |

Chaque seuil est fixé sur 2025, pas sur 2026. Le seuil CatBoost est 0,1863 :
2 746 alertes, dont **2 238 fausses alertes**. Il détecte au moins une fois
295 des 840 arrêts distincts disposant d'un exemple positif observable,
soit 35,12 %. Les 867 enregistrements bruts d'arrêt 2026 ne disposent pas tous
d'une fenêtre source exploitable ; ce rappel ne concerne pas tous ces arrêts.
La baseline constante alerte partout à son seuil F1 et n'est pas un système
d'alerte utilisable.

Pour mesurer l'apport historique sur les mêmes onze dernières courses 2026,
un second CatBoost de même configuration apprend sur les huit premières
courses 2026 et règle son seuil sur les trois suivantes :

| Modèle — mêmes 12 475 sources | Average precision ↑ | Brier ↓ | Précision des alertes | Fausses alertes |
|---|---:|---:|---:|---:|
| Historique 2023–2024 (`v2`) | **0,1890** | **0,05916** | **18,34 %** | **1 202** |
| Début de 2026 uniquement (`v2`) | 0,1119 | 0,06820 | 12,05 % | 2 328 |

L'écart d'average precision est de **+0,0771** ; l'intervalle bootstrap 95 %,
avec 500 rééchantillonnages de courses et graine 42, est `[0,0416 ; 0,1070]`.
Cela soutient l'intérêt de l'historique **dans cette comparaison**, pas une
garantie de transfert aux prochaines saisons.

### Usage retenu : score de surveillance post-course

L'axe « risque d'arrêt » est désormais présenté comme un **classement des
voitures à surveiller**, pas une alerte automatique. Il peut intéresser un
analyste ou la surveillance d'adversaires ; il ne prédit pas une menace
d'undercut démontrée, faute d'écarts aux rivaux et de simulation de sortie des
stands. La cible reste un arrêt observé dans les deux prochains tours de
chaque pilote. Aucun changement d'horizon ni nouvel algorithme d'arbre.

#### Calibration Platt apprise sur 2025

Une régression logistique transforme le logit des probabilités du CatBoost
figé, avec `C=1`, graine 42 et écrêtage numérique à `[1e-6, 1−1e-6]`.
Elle apprend uniquement sur les 25 264 labels observables de 2025. Il n'y a
pas de choix Platt/isotonic selon les résultats 2026. Les scores de calibration
sur 2025 sont en échantillon et ne prouvent pas la généralisation.

| Score — 2026 observable | AP ↑ | Brier ↓ | Log-loss ↓ | ECE, 10 intervalles ↓ |
|---|---:|---:|---:|---:|
| CatBoost brut (`v2`) | 0,18006 | 0,058810 | 0,225726 | 0,013134 |
| CatBoost + Platt (`v2`) | 0,18006 | **0,058232** | **0,224740** | 0,010506 |
| Baseline âge d'arrêt | 0,09674 | 0,060426 | 0,235157 | **0,000476** |
| Baseline circuit × âge | 0,09340 | 0,061722 | 0,248605 | 0,020868 |

Le Brier calibré est meilleur que la baseline âge dans cet essai. Le gain
`Brier baseline − Brier Platt` vaut **0,002194**, intervalle bootstrap apparié 95 %
par course `[0,000407 ; 0,003676]` (500 tirages, graine 42 ; pente Platt `1,0127`,
ordonnée `-0,2357`). Le gain par rapport au score brut vaut `0,000577`, mais son
intervalle `[-0,000158 ; 0,001205]` contient zéro. L'ECE dépend de l'agrégation
en intervalles ; la baseline âge reste meilleure sur cette métrique. La
transformation conserve l'AP et ne répare pas la faible précision d'alerte.

#### Top-3 en replay causal en event time

Le checkpoint commun d'un tour est sa première fin de tour source valide
observée. Le classement prend la dernière source de chaque pilote **déjà
terminée**, âgée d'au plus 180 secondes. Il ne mélange pas toutes les fins de
tour futures des autres voitures. Les sources censurées restent candidates ;
un positif dont l'arrêt est déjà passé au checkpoint devient inconnu pour
cette évaluation et ne reçoit aucun crédit. Ces inconnus sont comptés.

| Classement — 2026 | Hit-Rate moyenné sur checkpoints avec positif observable | Arrêts détectés / 840 (replay illustratif) | Hits moyens / sélections |
|---|---:|---:|---:|
| CatBoost historique (`v2`) | **66,37 %** | **338 (40,24 %)** | **13,54 %** |
| Baseline âge | 54,77 % | 245 (29,17 %) | 10,79 % |
| Baseline circuit × âge | 47,36 % | 217 (25,83 %) | 9,21 % |

Le Hit-Rate et les hits par sélection sont **moyennés exactement** sur les
choix uniformes parmi les voitures ex-æquo à la frontière du Top-3, sans
simulation aléatoire. Les ex-æquo affectent 453/556 checkpoints positifs pour la
baseline âge, contre **0/556** pour CatBoost `v2`. Le replay illustratif garde
un ordre stable par numéro ; les identités sélectionnées et son rappel
événementiel ne sont pas moyennés.

Sur 1 331 checkpoints, **556** contiennent au moins un positif encore futur
et observable dans le pool ; le Hit-Rate est conditionné à ces 556 cas.
Il ne signifie pas « 66 % de tous les arrêts prédits » ni « 66 % de précision ».
Les pools voient 835 des 840 événements observables. Le modèle produit
96 sélections inconnues dans le replay illustratif. Le gain conditionnel
moyenné face à la baseline âge atteint **+11,60 points**, intervalle bootstrap
apparié par course `[6,06 ; 17,84]` points (contre `+8,21` en `v1`).
Un Top-3 est une liste affichée à chaque checkpoint, pas trois notifications.

#### Budget dur : le modèle reste loin d'une alarme utilisable

Le replay autorise **au plus 15 alertes par course et une par pilote/segment
d'arrêts déjà observés**. Ce segment est un proxy, pas un relais physique.
Les alertes sont prises dans l'ordre des timestamps disponibles ; pas de
sélection a posteriori des 15 meilleures probabilités de toute la course.
Le seuil maximise le rappel événementiel sur une grille de 31 quantiles
2025, puis reste fixe sur 2026. Une sélection censurée consomme son budget.

| Prédicteur — 2026 | Alertes | Fausses | Inconnues | Précision sur alertes observables | Arrêts détectés / 840 |
|---|---:|---:|---:|---:|---:|
| CatBoost (`v2`, seuil `0,252926`) | 238 | 201 | 0 | **15,55 %** | 37 (4,40 %) |
| Baseline âge (`0,134330`) | 326 | 274 | 13 | 12,46 % | 39 (4,64 %) |
| Baseline circuit × âge (`0,093126`) | 315 | 266 | 1 | 15,29 % | **48 (5,71 %)** |

Avec les gommes et les écarts, le seuil de budget dur sélectionné sur 2025
monte de `0,036608` à **0,252926** : à Melbourne, CatBoost `v2` n'épuise plus
ses 15 alertes aux tours 1–3 (`7` alertes sur les tours 10–33, 2 vraies), et à
Monaco il déclenche aux tours 22–33 (mais 0/15 observable). La précision sur
alertes observables grimpe de `9,39 %` à **`15,55 %`**, mais le rappel reste
à `37/840` (`4,40 %`), confirmant l'échec d'une alarme binaire sous budget.

#### Vérification bornée : seuil à budget moyen (≤ 15 alertes/course sur 2025)

En choisissant sur 2025 sans coupe-circuit le plus petit seuil donnant au plus
15 alertes dédupliquées par course en moyenne ($\le 360$ alertes sur 24 courses) :

- **Seuil sélectionné sur 2025 :** **0,195590** pour CatBoost `v2` brut
  (calibré Platt : `0,158726` ; 360 alertes exactes sur 2025, de 0 à 27 par
  course, 14/24 > 15, précision `15,77 %`, `56/800 = 7,00 %`) et **0,164466**
  pour la baseline `circuit × âge`. La baseline âge seule reste **infaisable**
  (min `534 / 24 = 22,25`/course).

| Politique à budget moyen — 2026 (`v2`) | Plafond inférence | Alertes (moy./course, min–max) | Inconnues | Précision observable | Arrêts détectés / 840 |
|---|---|---:|---:|---:|---:|
| CatBoost (`0,195590`) | Aucun | 395 (17,95 ; 1–25, 16/22 > 15) | 0 | 13,92 % | **55 (6,55 %)** |
| CatBoost (`0,195590`) | ≤ 15/course | 310 (14,09 ; 1–15, 0 course à 0) | 0 | **15,16 %** | 47 (5,60 %) |
| Baseline circuit × âge (`0,164466`) | Aucun | 269 (12,23 ; 0–44, 10 courses à 0) | 12 | 9,34 % | 24 (2,86 %) |
| Baseline circuit × âge (`0,164466`) | ≤ 15/course | 162 (7,36 ; 0–15, 10 courses à 0) | 4 | 12,66 % | 20 (2,38 %) |

Sans plafond, 16/22 courses 2026 dépassent 15 alertes, ~85 % des alertes sont
fausses et ~93 % des arrêts restent manqués. L'échec des alertes automatiques
sous contrainte de budget persiste donc en `pit_risk_v2`.

#### Régimes, abandons possibles et biais de circuit

| État reconnu à l'arrêt — seuil F1 (`v2`) | Événements | Détectés | Manqués |
|---|---:|---:|---:|
| Pas de neutralisation reconnue | 600 | 214 | 386 |
| SC/VSC apparue après la source | 178 | 66 | 112 |
| SC/VSC déjà connue à la source | 47 | 14 | 33 |
| Drapeau rouge | 15 | 1 | 14 |

Les 112 manqués avec SC/VSC nouvelle représentent **20,6 % des 545 manqués**.
Trois arrêts observables restent sans tour suivant enregistré. Sur les 11
courses tardives 2026, l'historique a vu **10/11 circuits** (sauf Madring) contre
**0/11** pour 2026 seul.

#### Livrables et suite crédible

Les sorties sont versionnées dans `models/pit_score/` (`pit_risk_v1` et
`pit_risk_v2` conservés côte à côte). L'ajout causal de `stints` et `intervals`
a validé le gain attendu en discrimination et Top-3 tout en montrant le plafond
physique du problème. Il manque toujours une table sourcée de tours nominaux,
une simulation d'undercut/trafic à la sortie des stands et la validation des
latences de publication OpenF1.

### Diagnostic du compromis précision / rappel (`pit_risk_v2`)

| Règle choisie sur 2025 | Seuil | Précision 2025 | Précision 2026 | Alertes 2026 | Fausses alertes 2026 | Arrêts détectés / 840 |
|---|---:|---:|---:|---:|---:|---:|
| F1 initial | 0,186317 | 20,95 % | 18,50 % | 2 746 | 2 238 | 295 (35,12 %) |
| Objectif 20 % | 0,178477 | 20,00 % | 17,99 % | 3 002 | 2 462 | 308 (36,67 %) |
| Objectif 30 % | 0,292763 | 30,03 % | **31,28 %** | 537 | 369 | **121 (14,40 %)** |
| Objectif 50 % | Aucun | Irréalisable ($\ge 100$, max 37,29 %) | Non évalué | — | — | — |

Au seuil F1 (`0,1863`), le diagnostic par contexte et par gomme montre :

- **Gommes (`compound_context`) :** `MEDIUM` **142/337 (42,14 %)**, `SOFT`
  **115/283 (40,64 %)**, contre **38/194 (19,59 %)** en `HARD` et **0/26** en
  `INTERMEDIATE`.
- **Rang et neutralisation :** premier arrêt **232/426 (54,46 %)** contre
  **63/414 (15,22 %)** aux arrêts suivants ; fenêtre non neutralisée
  **277/740 (37,43 %)** contre **18/100 (18,00 %)** sous neutralisation ;
  0/5 sous pluie.
- **Fausses alertes (`2 238`) :** Monaco (`292`, `7,01 %`), Baku (`245`,
  `13,43 %`) et Montréal (`192`, `11,52 %`) concentrent les erreurs ; côté
  timing, `n+3–n+4` (`411`, `18,36 %`) et `n+5` (`188`, `8,40 %`) totalisent
  **26,76 %**, `n+6+` **60,63 %** (`1 357`), aucun arrêt futur **10,81 %** (`242`)
  et même tour / précédent **1,79 %** (`40`).

**Décision :** confirmer l'usage en **score de surveillance / tri Top-3** et ne
pas déployer d'alerte binaire automatique.

### Limites générales

Le modèle classe mieux les situations à risque que les baselines dans cet
essai (`0,1801` d'average precision et `0,05881` de Brier brut contre `0,06043`
pour l'âge, ramené à `0,05823` après calibration Platt), mais sa précision
d'alerte reste faible. L'ECE uniforme de la fréquence lissée (`0,00048`)
demeure inférieur à celui de Platt (`0,01051`) : la probabilité brute ne doit pas
être interprétée sans prudence. Le seuil F1 n'est pas un compromis métier validé.
Un outil de stratégie opérationnel n'est donc pas démontré.

2026 avait déjà été explorée dans le projet ; les résultats restent
exploratoires. Les heures de publication OpenF1 et la complétude de l'endpoint
`pit` ne sont pas vérifiées indépendamment. Les états de course sont ceux
reconnus par les messages publics, pas une vérité terrain exhaustive.
Deux sources positives peuvent décrire le même arrêt ; les scores par source
et le rappel par événement sont donc rapportés séparément.

Les Parquet, scores par course, validation, probabilités, manifeste et pipeline
Python locale sont versionnés sous `models/pit_risk/`. Le pickle ne doit être
chargé que depuis une source fiable ; aucun déploiement live n'est
produit pour cette cible.
