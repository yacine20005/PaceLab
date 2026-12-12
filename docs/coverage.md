# Couverture des données OpenF1 — saison 2026

Inventaire initial des courses 2026, établi le **1er décembre 2026** (extraction
entre 2026-11-30T23:29Z et 23:31Z UTC). Ce document recense la disponibilité et
les manques. Il ne contient ni analyse ni choix de modèle.

## Sources et méthode

- Calendrier : <https://api.openf1.org/v1/sessions?year=2026&session_type=Race>
  (31 sessions Race/Sprint) et <https://api.openf1.org/v1/meetings?year=2026>
  (27 meetings), récupérés le 1er décembre 2026 à 00:29 (UTC+1). Réponses
  brutes sous `data/raw/_discovery/`.
- Données par session : requête de l'outil d'ingestion initial vers
  `https://api.openf1.org/v1/<e>?session_key=<clé>`, sans filtre pilote
  ni `limit` (ce paramètre provoque une erreur 404). Endpoints : `sessions`,
  `drivers`, `laps`, `stints`, `weather`, `pit`, `race_control`. La télémétrie
  (`car_data`) n'a pas été téléchargée lors de cet inventaire initial.
- Débit : une requête au plus toutes les 2,1 s (≤ 29/min), via le verrou de
  l'outil d'ingestion initial ; les deux requêtes de calendrier ont aussi utilisé ce verrou.
  Au total : 2 requêtes de calendrier et 40 requêtes de session, exécutées
  séquentiellement au premier plan.
- `--force` n'a pas été utilisé ; les fichiers existants de Suzuka (`drivers`
  et `weather`, téléchargés le 1er décembre 2026 vers 00:26–00:27) ont été
  conservés. Journal : `data/raw/_discovery/ingest_log.txt`.
- Résultat : 40/40 réponses HTTP 200, **aucune réponse vide**, aucune erreur
  ni 429.

## Calendrier : exclusions

- **Annulés** (`is_cancelled = true`) : Grand Prix de Bahreïn (meeting 1282,
  session 11261) et d'Arabie saoudite (meeting 1283, session 11269).
- **Futur à la date d'extraction** : Abu Dhabi (session 11436, 6 décembre 2026).
- **Incohérence** : le meeting 1308 s'appelle « Bahrain Grand Prix », mais sa
  session 11731 (4 octobre 2026) est située à Kuala Lumpur. Il est exclu de la
  sélection tant que ce n'est pas vérifié.
- **Trop récent** : Qatar (session 11428, 29 novembre 2026). Il n'est pas retenu
  pour l'instant, car ses données ne sont peut-être pas stabilisées.
- Les sessions Sprint ne sont pas retenues ; seules les courses principales le sont.

Pour chaque course retenue, l'enregistrement `sessions` téléchargé confirme
`is_cancelled = false` et une `date_end` antérieure à la date d'extraction.

## Inventaire des courses téléchargées

| Course (session) | Date | Pilotes | Tours (max) | Tours/pilote min–max | Relais | Météo | Arrêts | Race control |
|---|---|---|---|---|---|---|---|---|
| Melbourne (11234) | 2026-03-08 | 22 | 1 008 (58) | 1–58 | 53 | 148 | 26 | 169 |
| Suzuka (11253) | 2026-03-29 | 22 | 1 108 (53) | 21–53 | 51 | 156 | 29 | 49 |
| Silverstone (11326) | 2026-07-05 | 22 | 1 114 (52) | 37–52 | 73 | 156 | 51 | 250 |
| Monza (11361) | 2026-09-06 | 22 | 1 055 (53) | 2–53 | 52 | 176 | 30 | 158 |
| Interlagos (11412) | 2026-11-08 | 22 | 1 437 (71) | 1–71 | 80 | 160 | 58 | 212 |
| Las Vegas (11420) | 2026-11-22 | 22 | 989 (50) | 1–50 | 45 | 148 | 23 | 110 |

Volumes : environ 0,5 à 0,7 Mo par fichier `laps` et moins de 70 Ko pour les
autres endpoints. Les échantillons existants de Suzuka pour le pilote 1
(`laps`, `stints`, `pit`, `car_data`) restent dans des fichiers `driver_1.json`
séparés.

## Manques et particularités observés

| Session | `lap_duration` nul | `date_start` nul | Secteur(s) nul(s) | Tours `is_pit_out_lap` | Autres |
|---|---|---|---|---|---|
| 11234 | 5 | 2 | 11 | 32 | Pilote 81 sans relais (1 seul tour) |
| 11253 | 2 | 0 | 8 | 29 | — |
| 11326 | 3 | 0 | 4 | 51 | — |
| 11361 | 3 | 0 | 52 | 30 | — |
| 11412 | 2 | 0 | 4 | 58 | Gommes : INTERMEDIATE (42 relais) et SOFT (38) uniquement |
| 11420 | 5 | 1 | 6 | 23 | Gommes : MEDIUM et SOFT uniquement |

- Pour les six courses : aucun doublon (pilote, tour), aucune gomme nulle ou
  `UNKNOWN`, aucun `tyre_age_at_start` ou `lap_end` nul, et aucun `pit_duration`
  nul.
- La météo est échantillonnée environ toutes les minutes (écart maximal de
  60,2 s) et ne contient aucun champ nul. Les relevés commencent environ une
  heure avant le départ et s'arrêtent avant la `date_end` théorique.
- Les nombres de tours minimaux faibles (1–2) correspondent à des pilotes ayant
  peu de tours enregistrés. Leur cause (abandon ou autre) n'a pas été vérifiée.
- Le champ `pit` contient `lane_duration`, `stop_duration` et `pit_duration`.
- La catégorie `SafetyCar` est absente de `race_control` à Interlagos. Ce n'est
  qu'un constat, sans interprétation.
- Lors de cet inventaire initial, la télémétrie n'était disponible localement
  que pour Suzuka, pilote 1.

## Extension à 22 courses

Les sessions principales retenues sont :

`11234, 11245, 11253, 11280, 11291, 11299, 11307, 11315, 11326, 11334,
11342, 11353, 11361, 11369, 11377, 11388, 11396, 11404, 11412, 11420,
11428, 11436`.

Le protocole actuel entraîne des modèles séparés au sein de chaque course et
évalue leur fin chronologiquement ; il est détaillé dans [model.md](model.md).

Le 12 décembre, les sept endpoints du premier inventaire ont été récupérés
pour les 16 courses supplémentaires sans écraser les fichiers existants. Pour
les 22 courses, leurs réponses sont non vides et portent la bonne clé de
session ; chaque course possède une sortie Parquet préparée. Les sessions sont
chronologiques et non annulées. Cela ne garantit pas l'absence de données
manquantes ou d'erreurs à l'intérieur des réponses.

La préparation a rencontré quatre relais initiaux allant du tour 1 au tour 0 :
un au Canada et trois à Monaco. Ils ont été comptés comme vides après
vérification qu'un second relais commençait au tour 1 ; voir
[spark.md](spark.md). La session 11731 reste exclue en raison de
l'incohérence de son meeting ; Bahreïn et l'Arabie saoudite sont annulés. Les
sprints ne sont pas inclus.

La collecte `car_data` pilote par pilote des 22 courses a été complétée le
12 décembre 2026. Les 484 fichiers pilote-course sont non vides et contiennent
les identifiants attendus. Sur les 25 665 tours avec date de début et durée
positive, chacun dispose d'au moins une mesure de vitesse strictement positive
pendant son intervalle. Ce contrôle minimal ne garantit pas une télémétrie
complète, régulière ou fiable sur tout le tour. Les fichiers contiennent aussi
des mesures hors course ; la qualité des valeurs reste à étudier avant leur
utilisation dans le modèle.

Le 12 décembre, l'outil initial de préparation a converti ces fichiers en
`data/processed/car_data/`, un Parquet partitionné par session contenant les
**17 163 046 relevés** des 484 fichiers. Il conserve tous les champs `car_data`
observés : horodatage, clés de session, pilote et meeting, frein, vitesse,
rapport, régime, accélérateur et DRS. La date est typée en timestamp ; les
fichiers JSON bruts restent inchangés. Dans ce Parquet, le champ DRS est nul
pour les 17 163 046 relevés. Les autres canaux cités n'ont aucune valeur nulle
dans ce contrôle ; cela ne signifie pas que chaque valeur est physiquement
valide.

## Réserves

- Le tableau détaillé initial porte sur six courses ; les contrôles d'ensemble
  réalisés ensuite sur 22 courses ne garantissent pas la qualité de chaque
  mesure. OpenF1 peut corriger ses données ultérieurement.
- Les performances sont mesurées uniquement en fin de course et sur les tours
  retenus par des filtres rétrospectifs ; elles ne décrivent pas toutes les
  situations de course.
