# PaceLab — Risque d'arrêt aux stands en F1 (2023–2026)

Projet de cours en industrie : anticiper la probabilité d'un arrêt aux stands
dans les deux prochains tours à partir des données publiques OpenF1, sans
fuite d'information future et avec une évaluation honnête.

Ce document est la référence commune pour le projet et les futurs agents.
L'avancement vérifié est suivi dans la [feuille de route](ROADMAP.md).

## Contexte et objectif

- **Échéance annoncée : 16 décembre 2026.**
- Projet de groupe réparti entre Data Engineer, Data Analyst et
  Data Scientist.
- La séance 1 décrit la chaîne attendue : ingestion, préparation, analyse,
  modèle, restitution et soutenance.
- Spark est considéré comme une contrainte du projet.
- Priorité : un projet complet, fiable et explicable pour le cours, puis des
  extensions pertinentes pour un portfolio automobile ou motorsport.

Les supports de cours fournis se trouvent dans [`cours/`](cours/).

## Question traitée

Peut-on estimer la probabilité qu'un pilote s'arrête aux stands au tour `n+1` ou
`n+2` à partir des seules informations horodatées avant la fin estimée du tour
courant `n`, sur les saisons **2023–2026** ?

- Le modèle classe un événement **observé** dans OpenF1 ; il ne recommande pas
  un arrêt optimal et ne prédit pas une menace d'undercut démontrée (faute
  d'écarts aux rivaux et de simulation de sortie des stands).
- Le cas d'usage retenu est un **score de surveillance post-course / classement
  des voitures à risque** (Top-3 causal en *event time*), pas une politique
  d'alerte automatique.

## Données et périmètre

- **Source principale : [OpenF1](https://openf1.org/docs/)**, données
  historiques par session (`sessions`, `laps`, `pit`, `weather`,
  `race_control`, `stints`, `intervals`).
- **Couverture : 86 courses principales** (16 en 2023, 24 en 2024, 24 en 2025,
  22 en 2026), soit **96 508 tours sources** et **92 728 labels observables**,
  avec couverture complète `86/86` sur `stints` et `intervals` (`2 092 296`
  mesures d'intervalles). Six courses initiales de 2023 sont exclues
  explicitement faute de labels `pit` dans OpenF1, ainsi qu'une course
  annulée. L'[inventaire](docs/coverage.md) détaille la couverture par saison,
  les exclusions et les limites.
- **Censure et absence de filtre « tours propres » :** le jeu courant
  `data/processed/pit_risk_v2/` (`pit_risk_v1` étant conservé pour comparaison)
  conserve tous les tours valides (y compris arrêts et neutralisations). Un
  positif nécessite un arrêt horodaté après la fin estimée du tour source ; un
  négatif nécessite deux tours suivants consécutifs et terminés sans arrêt ; un
  horizon incomplet est **censuré** (`NaN`), jamais étiqueté négatif.

Les nouvelles variables de `pit_risk_v2` restent strictement causales (`lap_start
<= lap_number` sans jamais lire `lap_end` pour `stints`, forward-fill en
*event time* `interval_us <= end_us` pour `intervals`). Les données publiques ne
mesurent ni l'usure physique ni la température interne des pneus
(`track_temperature` est la température de piste), ni le carburant embarqué, ni
la latence de publication temps réel, et aucune gomme ou distance nominale n'est
inventée.

## Architecture et technologies retenues

```text
OpenF1 historique (2023–2026)
    → ingestion Python atomique avec verrou de débit et SHA-256
    → nettoyage, parseur race_control et jointures temporelles PySpark
    → jeu Parquet partitionné data/processed/pit_risk_v2/ (22 variables causales)
    → analyse descriptive (Data Analyst) et entraînement/évaluation (Data Scientist)
    → soutenance orale 15 minutes (3 × 5 min)
```

La logique Python et ses contrôles sont maintenus dans trois notebooks par rôle :

- [Data Engineer](notebooks/01_data_engineer.ipynb) : collecte OpenF1 (`laps`,
  `pit`, `weather`, `race_control`, `stints`, `intervals`), parseur
  `race_conditions` (avec correction de la fausse suspension Monaco sur
  `RED FLAG INFRINGEMENT` et normalisation historique `Flag/RED`), préparation
  PySpark de `pit_risk_v2`, 17 tests unitaires et contrôles causaux Spark.
- [Data Analyst](notebooks/02_data_analyst.ipynb) : couverture par saison,
  manquants, fréquence observée selon l'ancienneté proxy, les gommes (`SOFT`,
  `MEDIUM`, `HARD`), les circuits et les écarts devant, restitution en lecture
  seule des diagnostics d'erreurs et scores de surveillance.
- [Data Scientist](notebooks/03_data_scientist.ipynb) : comparaison sur 2025
  (8 configurations Logistic / HGB / CatBoost sur 22 variables) avec CatBoost
  figé sur 2023–2024, comparatif `pit_risk_v1 → pit_risk_v2`, diagnostic des
  seuils (incluant les gommes), calibration Platt sur 2025, replay Top-3 causal
  en *event time* et évaluation des budgets dur et moyen.

Le code, les docstrings, les commentaires et les messages sont en anglais ; la
documentation, les cellules Markdown et la soutenance sont en français. Les
données et modèles restent locaux et ignorés par Git. Une interface Streamlit est
envisagée uniquement après la soutenance.

## Installation et utilisation

Toutes les commandes suivantes se lancent depuis la racine du dépôt.

### 1. Environnement Python avec uv et Java 17

Installer [uv](https://docs.astral.sh/uv/getting-started/installation/) et un
JDK 17 (Python 3.11 est sélectionné via `.python-version`) :

```bash
uv sync --locked --inexact
export JAVA_HOME=/opt/homebrew/opt/openjdk@17
export PYSPARK_PYTHON="$PWD/.venv/bin/python"
```

L'ingestion utilise `fcntl` et n'est pas validée nativement sous Windows. Pour
ouvrir Jupyter Lab avec le noyau du projet :

```bash
uv run --locked python -m ipykernel install --sys-prefix --name pacelab --display-name "Python (PaceLab)"
uv run --locked jupyter lab
```

### 2. Reproduire les vérifications et l'évaluation

Dans [notebooks/01_data_engineer.ipynb](notebooks/01_data_engineer.ipynb),
`PACELAB_COLLECT_PIT_RISK=1` et `PACELAB_BUILD_PIT_RISK=1` sont désactivés par
défaut et refusent d'écraser les sorties existantes. Pour exécuter uniquement
les 17 tests unitaires et les contrôles causaux Spark sans écraser les données :

```bash
PACELAB_RUN_SELF_TESTS=1 PACELAB_RUN_PIT_TESTS=1 \
  uv run --locked jupyter nbconvert --execute --inplace --to notebook \
  notebooks/01_data_engineer.ipynb
```

Pour réexécuter l'évaluation complète du score de surveillance (calibration
Platt, Top-3 causal, budget dur et budget moyen) puis actualiser la restitution
Data Analyst :

```bash
PACELAB_ANALYSE_PIT_SCORE=1 uv run --locked jupyter nbconvert \
  --execute --inplace --to notebook --ExecutePreprocessor.timeout=1200 \
  notebooks/03_data_scientist.ipynb
PACELAB_ANALYSE_PIT_SCORE=1 uv run --locked jupyter nbconvert \
  --execute --inplace --to notebook notebooks/02_data_analyst.ipynb
```

Des drapeaux optionnels dans `03_data_scientist.ipynb` permettent aussi de
réentraîner le classifieur (`PACELAB_TRAIN_PIT_RISK=1`, sorties sous
`models/pit_risk/`) ou de rejouer le diagnostic de seuils
(`PACELAB_DIAGNOSE_PIT_RISK=1`, sorties sous `models/pit_alert_diagnostics/`).
Les modèles pickle exportés localement ne doivent être chargés que depuis une
source fiable.

## Synthèse des résultats vérifiés (`pit_risk_v2` et comparaison `v1 → v2`)

- **Protocole :** apprentissage sur **42 755 sources (2023–2024)**, sélection et
  calibration Platt sur **25 264 sources (2025)**, évaluation exploratoire sur
  **24 709 sources (2026)** dont **1 620 positives (6,56 %)** et **840 arrêts
  distincts observables** (sur 867 bruts). 2026 avait déjà été examinée dans
  le projet et ne constitue pas un test vierge indépendant.
- **Classement et apport `v1 → v2` (`stints` + `intervals`) :** sur tout 2026,
  l'ajout des gommes causales et des écarts porte l'average precision de
  CatBoost de **0,163057** (`v1`, 14 variables) à **0,180059** (`v2`, 22
  variables), contre **0,096739** pour la baseline âge lissée. Au seuil F1
  (`0,186317`), les fausses alertes tombent de **2 684 à 2 238** et la
  précision passe de **17,42 % à 18,50 %**. Sur les 11 dernières courses 2026
  (12 475 sources), le modèle historique passe de **0,1584 à 0,1890** contre
  **0,1119** pour un modèle entraîné sur le début de 2026 seul (+0,0771, IC 95 %
  `[0,0416 ; 0,1070]`), toujours avec un biais de circuit assumé (10/11
  circuits déjà vus contre 0/11).
- **Calibration Platt et Top-3 causal :** Platt apprise sur 2025 améliore le
  Brier 2026 à **0,058232** (`0,058657` en `v1`) contre **0,060426** pour la
  baseline âge (gain `+0,002194`, IC 95 % `[0,000407 ; 0,003676]`), mais l'ECE
  de la baseline âge (`0,000476`) reste meilleur (`0,010506` Platt). En Top-3
  causal (*event time*, sources $\le 180$ s, ex-æquo moyennés exactement),
  CatBoost `v2` progresse de **62,98 % à 66,37 %** de Hit-Rate sur les **556
  checkpoints** (sur 1 331) ayant un positif observable encore futur (0 ex-æquo
  frontière), contre **54,77 %** pour la baseline âge (**+11,60 pts**, IC 95 %
  `[6,06 ; 17,84]`) et **47,36 %** pour `circuit × âge` ; le rappel du replay
  déterministe vaut **338/840 (40,24 %)** avec 96 sélections inconnues.
- **Échec persistant des alertes automatiques :** l'enrichissement améliore
  l'objectif 30 % de précision (2026 passe de `28,08 % / 75 arrêts` à
  **`31,28 % / 121 arrêts`**, soit `14,40 %`), mais l'objectif 50 % reste
  irréalisable sur 2025 (max 37,29 % avec $\ge 100$ alertes). Sous budget dur de
  15 alertes/course (seuil `0,252926`), Melbourne n'épuise plus son budget dès
  les tours 1–3 (`7` alertes sur les tours 10–33) et la précision monte de
  `9,39 %` à **`15,55 %`**, mais le rappel reste à **`37/840 (4,40 %)`**. En
  budget moyen ($\le 15$/course sur 2025 sans plafond, seuil `0,195590` /
  `0,158726` Platt ; âge seul infaisable à min `22,25`/course), CatBoost `v2`
  obtient **`55/840 (6,55 %)`** sans plafond (`17,95` alertes/course, `16/22 >
  15`, précision `13,92 %`) et **`47/840 (5,60 %)`** avec plafond 15/course
  (précision `15,16 %`). Même avec les gommes et les écarts devant, aucune
  alerte automatique binaire exploitable n'est démontrée.

Voir [docs/model.md](docs/model.md) pour le détail complet des métriques et
diagnostics d'erreurs.

## Présentation (soutenance 15 minutes, 3 × 5 min)

La présentation de soutenance (14 slides principales + 2 annexes) est
disponible en [PDF](report/presentation.pdf) ; sa source Beamer est
[report/presentation.tex](report/presentation.tex). Les supports de préparation
orale sont les [notes orales chronométrées](report/notes_orales.md) et la
[fiche Q&A de soutenance](report/qa_soutenance.md). Pour compiler le PDF :

```bash
cd report
tectonic presentation.tex
```

Une version alternative plus accessible, centrée sur la démarche plutôt que sur
les métriques, est disponible en [PDF](report/presentation_demarche.pdf), avec
sa [source](report/presentation_demarche.tex) et ses
[notes orales](report/notes_demarche.md). Elle conserve les trois interventions
de cinq minutes ; la présentation détaillée reste disponible pour approfondir.
Pour la recompiler depuis `report/` : `tectonic presentation_demarche.tex`.

Le rapport scientifique bilingue est disponible en
[français (PDF)](report/rapport_fr.pdf) et en
[anglais (PDF)](report/report_en.pdf). Les sources LaTeX sont
[rapport_fr.tex](report/rapport_fr.tex) et
[report_en.tex](report/report_en.tex), avec une charte commune dans
[rapport_style.tex](report/rapport_style.tex), avec une mise en page
typographique monochrome et trois graphiques comparant l'average precision,
le hit-rate conditionnel Top-3 et les performances sous budget d'alertes.
Depuis le dossier `report/`, compiler les deux langues avec :

```bash
tectonic rapport_fr.tex
tectonic report_en.tex
```
