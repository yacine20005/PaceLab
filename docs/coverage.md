# Couverture des données OpenF1 — saison 2026

Inventaire initial des courses 2026, établi le **1er décembre 2026** (extraction
entre 2026-11-30T23:29Z et 23:31Z UTC). Ce document recense la disponibilité et
les manques. Il ne contient ni analyse ni choix de modèle.

## Sources et méthode

- Calendrier : <https://api.openf1.org/v1/sessions?year=2026&session_type=Race>
  (31 sessions Race/Sprint) et <https://api.openf1.org/v1/meetings?year=2026>
  (27 meetings), récupérés le 1er décembre 2026 à 00:29 (UTC+1). Réponses
  brutes sous `data/raw/_discovery/`.
- Données par session : `python3 openf1_ingest.py --session <clé> --endpoint <e>`,
  soit `https://api.openf1.org/v1/<e>?session_key=<clé>`, sans filtre pilote
  ni `limit` (ce paramètre provoque une erreur 404). Endpoints : `sessions`,
  `drivers`, `laps`, `stints`, `weather`, `pit`, `race_control`. La télémétrie
  (`car_data`) n'a pas été téléchargée lors de cet inventaire initial.
- Débit : une requête au plus toutes les 2,1 s (≤ 29/min), via le verrou de
  `openf1_ingest.py` ; les deux requêtes de calendrier ont aussi utilisé ce verrou.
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

## Split initial à six courses

Elle a été arrêtée **avant** tout examen des performances, à partir de la
disponibilité et de l'ordre chronologique :

| Ensemble | Courses | Sessions |
|---|---|---|
| Entraînement | Melbourne, Suzuka, Silverstone | 11234, 11253, 11326 |
| Validation (choix du modèle) | Monza | 11361 |
| Test (évaluation finale, fin de saison) | Interlagos, Las Vegas | 11412, 11420 |

Les courses ne sont jamais coupées entre deux ensembles. Le test ne doit servir
qu'à l'évaluation finale, pas à choisir les variables ou les paramètres.
Si la quantité d'entraînement est insuffisante, ajouter d'autres courses
disponibles et antérieures à Monza (par exemple Miami 11280, Barcelone 11307,
Spielberg 11315 ou Spa 11334), sans modifier le test.

## Extension décidée le 12 décembre 2026

Avant toute évaluation sur le test, le protocole est étendu aux courses
principales terminées dont l'identité est connue :

| Ensemble | Sessions |
|---|---|
| Entraînement | 11234, 11245, 11253, 11280, 11291, 11299, 11307, 11315, 11326, 11334, 11342, 11353 |
| Validation | 11361 |
| Test final | 11369, 11377, 11388, 11396, 11404, 11412, 11420, 11428, 11436 |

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
sprints ne sont pas inclus. Les anciens résultats de validation portent sur le
split initial et ne décrivent pas un modèle entraîné sur cet ensemble étendu.

La collecte `car_data` pilote par pilote des 22 courses a été complétée le
12 décembre 2026. Les 484 fichiers pilote-course sont non vides et contiennent
les identifiants attendus. Sur les 25 665 tours avec date de début et durée
positive, chacun dispose d'au moins une mesure de vitesse strictement positive
pendant son intervalle. Ce contrôle minimal ne garantit pas une télémétrie
complète, régulière ou fiable sur tout le tour. Les fichiers contiennent aussi
des mesures hors course ; la qualité des valeurs reste à étudier avant leur
utilisation dans le modèle.

## Réserves

- **Généralisation à des circuits non vus** : chaque circuit n'apparaît qu'une
  fois. Les circuits de validation et de test sont absents de l'entraînement :
  l'erreur mesurée combine donc l'effet de circuits potentiellement inconnus et
  celui de la période de la saison.
- Une seule course de validation donne une estimation fragile ; deux courses de
  test restent un petit échantillon.
- Les gommes utilisées à Interlagos (intermédiaires) et à Las Vegas (sans HARD)
  diffèrent de celles des courses d'entraînement. Cet écart est un constat de
  couverture et ne justifie pas de changer le test après coup.
- Cette couverture ne porte que sur six courses ; les autres courses 2026 n'ont
  pas été contrôlées. OpenF1 peut corriger ses données ultérieurement : la date
  d'extraction fait référence.
