# Couverture des données OpenF1 — saisons 2023–2026

Inventaire des données collectées pour l'étude du risque d'arrêt dans les deux
prochains tours (`data/processed/pit_risk_v2/`, avec conservation de
`data/processed/pit_risk_v1/` pour comparaison), couvrant les saisons 2023 à
2026.

## Sources, endpoints et exclusions

- **Source principale : [OpenF1](https://openf1.org/docs/)** (données
  historiques par session).
- **Endpoints exploités :** `sessions`, `laps`, `pit`, `weather`,
  `race_control`, `stints` et `intervals`. Les sessions Sprint ne sont pas
  incluses. Sur les 86 courses retenues, `stints` et `intervals` couvrent
  **86 / 86 courses** (0 indisponible), avec `2 092 296` enregistrements
  `intervals` bruts et `31` départs de relais partageant un même
  `(session_key, driver_number, lap_start)` (gérés par priorité déterministe
  sur `stint_number`).
- **Catalogue 2023–2025 :** récupéré via
  `https://api.openf1.org/v1/sessions?year=<année>&session_name=Race`. Une
  course annulée en 2023 (`is_cancelled = true`) est écartée. Pour six courses
  initiales de 2023, l'endpoint `pit` renvoie « No results found. » : elles sont
  explicitement exclues (`excluded_missing_pit_labels`) plutôt que traitées
  comme des courses sans arrêt.
- **Catalogue 2026 :** les **22 courses principales** retenues sont les sessions
  `11234, 11245, 11253, 11280, 11291, 11299, 11307, 11315, 11326, 11334, 11342,
  11353, 11361, 11369, 11377, 11388, 11396, 11404, 11412, 11420, 11428, 11436`.
  Bahreïn et l'Arabie saoudite (`is_cancelled = true`) ainsi que la session
  incohérente `11731` restent exclus.
- **Provenance :** chaque nouvelle réponse JSON conserve l'URL, la date
  d'extraction UTC et un SHA-256 dans un fichier `.metadata.json` voisin. Les
  fichiers 2026 existants sont réutilisés sans inventer leur date d'extraction.
  Le manifeste `data/processed/pit_risk_v2/_manifest.json` référence les hashes
  de ses sources (6 endpoints par course).

## Volume et complétude dans `pit_risk_v2`

| Saison | Courses | Sources totales | Sources observables | Sources censurées / invalides | Positives (`y=1`) | Prévalence observable | Arrêts distincts observables |
|---|---:|---:|---:|---:|---:|---:|---:|
| 2023 | 16 | 17 852 | 17 141 | 711 | 1 248 | 7,28 % | 653 |
| 2024 | 24 | 26 629 | 25 614 | 1 015 | 1 534 | 5,99 % | 785 |
| 2025 | 24 | 26 265 | 25 264 | 1 001 | 1 501 | 5,94 % | 800 |
| 2026 | 22 | 25 762 | 24 709 | 1 053 | 1 620 | 6,56 % | 840 |
| **Total** | **86** | **96 508** | **92 728** | **3 780** | **5 903** | **6,37 %** | **3 078** |

En 2026, OpenF1 enregistre **867 arrêts bruts** (`pit`), dont **840**
disposent d'au moins une source positive observable : 22 n'ont aucun tour source
$n-1$ ou $n-2$, et 5 ne sont pas horodatés après la fin estimée d'une source
valide de cette fenêtre.

### Complétude des caractéristiques `stints` et `intervals` (96 508 sources)

- **`feature_compound` :** `96 502 / 96 508` (`99,99 %`), dont `HARD` (`41 673`),
  `MEDIUM` (`35 062`), `SOFT` (`15 401`), `INTERMEDIATE` (`4 328`), `WET` (`38`)
  et `6` manquants (`UNKNOWN` normalisés à nul). Sur les `92 728` sources
  observables, la prévalence brute passe de `4,03 %` en `HARD` à `7,90 %` en
  `MEDIUM`, `7,97 %` en `SOFT`, `10,30 %` en `INTERMEDIATE` et `43,24 %` en
  `WET`.
- **`feature_stint_tyre_age` et `feature_tyre_age_at_start` :** `96 507 / 96 508`
  (`100,00 %`), calculés strictement depuis `lap_start <= lap_number` (sans
  jamais lire `lap_end`).
- **`feature_interval_ahead` :** `94 481 / 96 508` (`97,90 %`), médiane
  observable `2,077 s` (Q1 `0,852 s`, Q3 `5,085 s`).
- **`feature_gap_to_leader` :** `84 292 / 96 508` (`87,34 %`, nul lorsqu'un
  pilote est à `+N LAP` du leader).
- **`feature_is_lapped` et `feature_interval_age_seconds` :** `96 161 / 96 508`
  (`99,64 %`, âge positif $\ge 0$ partout : min `0,0 s`, médiane `0,183 s`,
  90e centile `0,290 s`).
- **`feature_interval_delta_1` :** `91 383 / 96 508` (`94,69 %`).

## Manques et limites observés

- **Table de tours nominaux absente :** aucune table sourcée du nombre de tours
  nominaux prévus par Grand Prix n'est présente ; aucune distance nominale
  n'est inventée.
- **Variables physiques et simulation rivaux absentes :** OpenF1 ne mesure ni
  l'usure physique ni la température interne des pneus (`track_temperature` est
  la température de piste), ni le carburant embarqué ; `intervals` donne
  l'écart devant et au leader à la fin du tour `n`, mais pas une simulation
  complète d'*undercut* ni le trafic à la sortie des stands.
- **Complétude et latence :** `stints` ne dispose pas d'horodatage de
  publication dans OpenF1 (`lap_end` reste exclu), et les heures de publication
  réelles des endpoints ne sont pas vérifiées indépendamment ; la causalité est
  évaluée en *event time*.
- **Arrêts sans tour suivant :** trois arrêts observables 2026 n'ont aucun
  départ de tour enregistré après leur horodatage ; cela ne suffit pas à
  confirmer un abandon (DNF).
