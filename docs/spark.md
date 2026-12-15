# Collecte et préparation PySpark (`pit_risk_v2`)

Le [notebook Data Engineer](../notebooks/01_data_engineer.ipynb) regroupe
l'ingestion OpenF1 (`laps`, `pit`, `weather`, `race_control`, `stints`,
`intervals`), l'analyse des messages `race_control`, la construction PySpark du
jeu `data/processed/pit_risk_v2/` (`pit_risk_v1/` étant conservé intact) et les
contrôles unitaires et causaux. Python 3.11, Java 17 et les dépendances
verrouillées par `uv` sont nécessaires ; voir le
[README](../README.md#installation-et-utilisation).

## Utilisation et garde-fous

Exécuter les cellules dans l'ordre depuis la racine du projet ou `notebooks/`.
Les écritures réseau et disque métier sont **désactivées par défaut** :

  `PACELAB_COLLECT_PIT_RISK=1` collecte uniquement les fichiers manquants de
  2023–2026 sous `data/raw/session_<session>/<endpoint>/all.json` avec
  métadonnées UTC/SHA-256 et retries bornés sur HTTP `429`/`5xx` et erreurs
  réseau transitoires (`ingest_with_retry`). La collecte respecte un verrou de
  débit de 2,1 s entre requêtes et refuse d'écraser un fichier existant sans
  `force=True`. Les réponses HTTP 404 (`No results found.`) sur `pit`, `stints`
  ou `intervals` sont consignées dans `<endpoint>/unavailable.json` (seule
  l'absence de `pit` exclut la course) ; les autres erreurs HTTP ou réseau sont
  remontées.
- `PACELAB_BUILD_PIT_RISK=1` valide les schémas, horodatages et clés, construit
  `data/processed/pit_risk_v2/` en Parquet partitionné par `year` et
  `session_key` (35 colonnes), puis écrit `_SUCCESS` et `_manifest.json`. La
  fonction refuse d'écraser un dossier existant ou d'écrire dans `data/raw/`.

## Construction causale et censure

À la différence d'une étude de rythme sur « tours propres », `pit_risk_features`
conserve tous les tours complets, y compris les tours d'entrée/sortie des stands
et les neutralisations :

- **Source valide :** `end_us = start_us + round(lap_duration * 1_000_000)` est
  non nul et `lap_duration > 0`.
- **Label `pit_within_2_laps` :** vaut `1` si un arrêt du pilote horodaté
  strictement après `end_us` est enregistré au tour `n+1` ou `n+2` ; vaut `0`
  uniquement si deux tours suivants consécutifs et terminés (`n+1` et `n+2`,
  avec fins strictement croissantes) sont observés sans arrêt. Sinon, l'horizon
  est marqué **censuré** (`NaN`, `label_status = 'censored'`).
- **Caractéristiques en *event time* :** numéro et durée du tour courant,
  `is_pit_out_lap`, deux écarts historiques de durée (`T[n] - T[n-1]` et
  `T[n] - T[n-2]` uniquement si les tours précédents sont consécutifs et
  antérieurs), nombre d'arrêts déjà observés (`pit_us <= end_us` et
  `pit_lap <= lap_number`), tours depuis le dernier arrêt connu, minutes écoulées
  depuis le départ, dernière météo connue à ou avant `end_us`, circuit et
  drapeaux reconnus actifs à `end_us`.
- **Relais (`stints`) en causal :** jointure sur `(session_key, driver_number)`
  avec `s.lap_start <= l.lap_number` uniquement (interdiction absolue de lire
  `lap_end`), en conservant le relais le plus récent (`lap_start` décroissant,
  `stint_number` décroissant — évitant d'écraser 31 départs par un relais initial
  non couru) : `feature_compound` (`UNKNOWN` normalisé à nul),
  `feature_tyre_age_at_start` et `feature_stint_tyre_age`. La session Spark est
  liée à `127.0.0.1` via `make_spark()` pour la compatibilité macOS.
- **Écarts (`intervals`) en $O(N \log N)$ :** `parse_interval_value` sépare les
  écarts numériques des chaînes `+N LAP(S)` (converties en `(None, True)`), puis
  un *forward-fill* atomique de structure par `(session_key, driver_number)`
  ordonné par `(event_us, stream_kind)` (`intervals` à `stream_kind = 0`, tours
  valides à `stream_kind = 1`) rattache uniquement l'enregistrement le plus
  récent à `interval_us <= end_us` : `feature_interval_ahead`,
  `feature_gap_to_leader`, `feature_is_lapped`, `feature_interval_age_seconds`
  et `feature_interval_delta_1` (variation au tour précédent valide).
- **Direction de course :** le parseur partagé `race_conditions` et son
  adaptateur `pit_flag_intervals` normalisent les événements historiques
  `Flag/RED` en `red_flag`, reconnaissent `RED FLAG - RACE SUSPENDED` et
  `SafetyCar`/`yellow`, et ignorent les notes administratives telles que
  `RED FLAG INFRINGEMENT` (bug identifié à Monaco). Avant le premier message
  horodaté d'une course (`control_first_us`), les indicateurs de drapeau
  restent manquants (`None`) plutôt qu'initialisés à zéro par défaut.

## Vérification

Depuis la racine du dépôt, après configuration de `JAVA_HOME` et
`PYSPARK_PYTHON` :

```bash
PACELAB_RUN_SELF_TESTS=1 PACELAB_RUN_PIT_TESTS=1 \
  uv run --locked jupyter nbconvert --execute --inplace --to notebook \
  notebooks/01_data_engineer.ipynb
```

- `PACELAB_RUN_SELF_TESTS=1` exécute les 17 tests unitaires (`IngestionTests`,
  `SaveTests`, `RateLimitTests`, `RaceControlTests` — incluant les retries 429,
  la gestion des 404 sur `stints`/`intervals`, `parse_interval_value` et la
  non-réouverture d'un drapeau rouge sur une note d'infraction).
- `PACELAB_RUN_PIT_TESTS=1` exécute `check_pit_risk_features(spark)` sur des
  données synthétiques (positifs à `n+1`/`n+2`, négatifs complets, censure,
  sources invalides, doublons rejetés, causalité `stints`/`intervals`, reset
  atomique sur `+1 LAP` et invariance des caractéristiques aux événements futurs).
