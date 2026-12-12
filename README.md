# PaceLab — Pitwall F1 2026

Projet de cours en industrie : prédire le rythme en Formule 1 et explorer des
stratégies d'arrêt à partir de données publiques.

Ce document est la référence commune pour le projet et les futurs agents. Il
décrit le cadrage décidé ; l'avancement est suivi dans la
[feuille de route](ROADMAP.md).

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

## Questions à traiter

**Prédiction :** après avoir observé environ 80 % d'un Grand Prix, peut-on
prédire les temps des tours suivants en conditions normales à partir des
informations alors disponibles ? L'ajout de télémétrie passée améliore-t-il le
résultat par rapport aux données par tour seules ?

**Stratégie :** sous des hypothèses explicites, quel écart de temps estime-t-on
entre un arrêt maintenant et un arrêt quelques tours plus tard ? Les deux
scénarios comprennent un arrêt et sont comparés sur un même horizon.

Le résultat stratégique est une simulation contrefactuelle : on ne peut pas
observer simultanément les deux futurs pour la même voiture. Ne pas présenter
une simulation comme une preuve du meilleur choix réel.

## Données et périmètre

- **Source principale : [OpenF1](https://openf1.org/docs/)**, données
  historiques des courses 2026. L'API fournit du JSON ou du CSV.
- Les données historiques sont annoncées gratuites pour l'utilisation
  personnelle, avec limites de requêtes ; l'accès au direct nécessite
  actuellement un abonnement. Vérifier les conditions avant toute diffusion.
- Endpoints envisagés : `sessions`, `drivers`, `laps`, `stints`, `car_data`,
  `weather`, `race_control` et `pit`. Ajouter d'autres données seulement si
  elles répondent à un besoin identifié.
- Les données par tour et de contexte de 22 courses principales de 2026 ont
  été collectées et préparées ; la télémétrie brute a aussi été collectée
  pilote par pilote. L'[inventaire](docs/coverage.md) décrit leur couverture,
  leurs limites et le découpage chronologique.
- **FastF1** est une solution de repli si OpenF1 ne couvre pas suffisamment le
  besoin. Ne pas supposer que leurs données constituent deux sources
  indépendantes.
- Une comparaison historique 2023–2025 est facultative. Les changements
  réglementaires, de voitures, de groupes propulseurs et de pneus en 2026
  interdisent de supposer qu'un modèle antérieur reste valide sans test.

Les données publiques choisies ne mesurent pas directement l'usure ou la
température des pneus. La température de piste ne doit pas être présentée comme
une température de pneu. Les catégories « soft », « medium » et « hard » sont
relatives aux gommes sélectionnées pour un Grand Prix. Le canal `brake`
d'OpenF1 indique si le frein est actionné, pas sa pression.

## Architecture et technologies retenues

```text
OpenF1 historique
    → ingestion Python et données brutes locales
    → nettoyage, jointures et agrégations PySpark
    → données préparées Parquet
    → analyse et visualisations
    → notebooks d'analyse et comparaison chronologique des modèles
    → replay de bureau Rune et scénarios envisagés
```

Spark effectue la préparation et le premier modèle ; il n'est pas nécessaire
de déployer un cluster distribué pour une démonstration locale. L'entraînement
et les limites de l'évaluation sont décrits dans [docs/model.md](docs/model.md).
Une expérience distincte compare le modèle intra-course à des modèles entraînés
sur d'autres courses, sans présenter les courses déjà examinées comme un test
indépendant.

L'ingestion, la préparation, les contrôles et la modélisation sont organisés
en trois notebooks. Les données et modèles restent locaux. Rune lit
actuellement les tours bruts OpenF1, indépendamment de Spark ; l'intégration
des prédictions et du modèle dans l'interface reste à faire.

Le code, les docstrings, les commentaires et les messages des programmes sont
en anglais ; la documentation et les fichiers Markdown restent en français.
Les noms de champs déjà produits par les rapports existants restent inchangés
pour préserver leur compatibilité.

### Trois notebooks par rôle

- [Data Engineer](notebooks/01_data_engineer.ipynb) : couverture, doublons,
  valeurs manquantes, exclusions et télémétrie préparée avec Spark.
- [Data Analyst](notebooks/02_data_analyst.ipynb) : couverture et exclusions,
  puis exploration du rythme et des gommes sur les courses disponibles.
- [Data Scientist](notebooks/03_data_scientist.ipynb) : comparaison de modèles,
  sélection chronologique, optimisation et test d'un candidat par course.

Le notebook Data Engineer contient l'ingestion et le pipeline Spark ; les deux
autres exploitent les données préparées. Leurs cellules Markdown sont en
français ; le code reste en anglais.

## Installation et utilisation

Toutes les commandes suivantes sont à lancer depuis la racine du dépôt. Le
projet comporte deux parties indépendantes : les notebooks pour les données
et l'application Rust pour le replay.

### 1. Environnement Python avec uv

Installer [uv](https://docs.astral.sh/uv/getting-started/installation/) et un
JDK 17. Le projet utilise Python 3.11 : uv le sélectionne via
`.python-version` et peut le télécharger s'il est absent. Installer les
dépendances verrouillées :

```bash
uv sync --locked --inexact
```

Cette commande crée ou met à jour `.venv/` sans supprimer les éventuels paquets
supplémentaires. Il n'est pas nécessaire d'activer l'environnement : `uv run`
utilise celui du projet. `pyproject.toml` déclare les dépendances, `uv.lock`
verrouille leurs versions, et `requirements.txt` est un export pour les
utilisateurs de pip. Après une modification des dépendances avec `uv add` ou
`uv remove`, régénérer ce dernier :

```bash
uv export --locked --format requirements-txt --no-hashes --no-emit-project -o requirements.txt
```

Pour Spark, `JAVA_HOME` doit pointer vers le JDK 17 et les workers doivent
utiliser le Python de `.venv`. Sur ce Mac :

```bash
export JAVA_HOME=/opt/homebrew/opt/openjdk@17
export PYSPARK_PYTHON="$PWD/.venv/bin/python"
```

Sur une autre machine macOS ou Linux, adapter `JAVA_HOME` au JDK installé.
L'ingestion utilise actuellement `fcntl` et ne fonctionne pas nativement sous
Windows ; le pipeline Windows et WSL ne sont pas encore validés.

### Ouvrir les notebooks

Après l'installation et la configuration de Java ci-dessus, depuis la racine :

```bash
uv run --locked python -m ipykernel install --sys-prefix --name pacelab --display-name "Python (PaceLab)"
uv run --locked jupyter lab
```

Ouvrir les trois carnets dans `notebooks/` et sélectionner le noyau
**Python (PaceLab)**. Dans VS Code, on peut aussi sélectionner le Python de
`.venv`. Lancer les cellules dans l'ordre. Les données ne sont pas distribuées
avec le dépôt : le premier carnet explique comment les collecter et préparer.

Le notebook Data Scientist crée à chaque exécution un nouveau dossier
`models/notebook_benchmark/<horodatage-id>/`, avec les prédictions de test
(`predictions.v1.parquet`), les cibles réservées à l'évaluation dans un
fichier séparé, un modèle ONNX par course évaluable et un manifeste versionné.
Il ne remplace pas les anciens résultats. Ces prédictions sont filtrées
rétrospectivement : ce n'est pas encore un flux utilisable tel quel en direct.
Il utilise les Parquet supervisés et les fichiers bruts `pit/all.json` de
chaque course pour tester l'historique des arrêts observés.

Pour l'expérience multi-courses, activer `RUN_CAUSAL_BUILD` dans le notebook
Data Engineer afin de créer `data/processed/supervised_causal_v4/`, puis
exécuter le notebook Data Scientist. Cette étape refuse de remplacer un jeu
existant. Les résultats d'évaluation sont distincts des prédictions de replay ;
ils ne produisent pas encore de modèle global ONNX.

Les dépendances des notebooks sont dans le groupe `dev`, inclus par défaut
par `uv sync`. PyArrow est borné sous 20 pour rester compatible avec NumPy 1.x.

### 2. Préparer et vérifier les données

Dans le notebook Data Engineer, le téléchargement et les écritures sont
**désactivés par défaut**. Pour construire les données, configurer et activer
explicitement les cellules d'ingestion et de préparation : les fonctions
refusent d'écraser les sorties existantes, sauf si l'écrasement d'un JSON brut
est explicitement demandé. Les 22 courses nécessitent les JSON et Parquet
indiqués dans [docs/spark.md](docs/spark.md).

Le carnet comporte 31 tests de non-régression et une comparaison réelle avec
les 53 tours du pilote 1 à Suzuka. Depuis la racine, après configuration de
Java et du noyau :

```bash
PACELAB_RUN_SELF_TESTS=1 PACELAB_RUN_REAL_CHECKS=1 PACELAB_RUN_CAUSAL_TESTS=1 \
  uv run --locked jupyter nbconvert --execute --to notebook \
  notebooks/01_data_engineer.ipynb --stdout > /dev/null
```

Le second contrôle nécessite les fichiers bruts et préparés de Suzuka ; les
tests créent puis suppriment uniquement des répertoires temporaires isolés.
Le contrôle causal utilise des tours et événements synthétiques. Le carnet
Data Scientist contient aussi des contrôles de découpage et d'export ONNX.
Voir [docs/model.md](docs/model.md) pour les résultats.

### 3. Lancer l'interface Rune

Rune utilise Rust et Cargo, pas uv. Sur ce Mac, l'installation Rust locale au
projet permet de lancer directement :

```bash
CARGO_HOME="$PWD/.local/cargo" RUSTUP_HOME="$PWD/.local/rustup" \
  CARGO_TARGET_DIR="$PWD/.local/pacelab-target" \
  .local/cargo/bin/cargo run --locked --manifest-path desktop/Cargo.toml
```

Sur un autre ordinateur, installer Rust et Cargo 1.99.1 et utiliser les
commandes de la section « Premier replay de bureau » ci-dessous. Le fichier
de tours doit également être présent localement : les données sont ignorées
par Git. Le replay n'utilise pas encore le modèle entraîné.

### Premier replay de bureau

L'interface expérimentale [Rune](https://github.com/anomalyco/rune), écrite en
Rust, affiche un pilote et une course historiques tour par tour. Elle présente
le dernier chrono, les trois tours précédents disponibles et une référence
« prochain tour = dernier tour ». Elle ne charge pas encore le modèle PySpark,
la météo ou des scénarios de stratégie. Elle ne filtre pas les arrêts ni les
neutralisations : la référence peut donc être très mauvaise dans ces cas.
Elle n'affiche pas les tours futurs ; une valeur manquante reste indisponible.

Rune est en préversion. Sa révision et ses correctifs Cargo sont épinglés dans
[`desktop/Cargo.toml`](desktop/Cargo.toml) ; le fichier `Cargo.lock` verrouille
les dépendances. L'objectif est de prendre en charge macOS, Windows et Linux,
mais seule la compilation macOS et un rendu sans fenêtre ont été vérifiés à ce
stade. Aucun installeur ni exécutable pour les autres systèmes n'est fourni.

Pour compiler, installer Rust et Cargo 1.99.1, puis lancer depuis la racine du
projet :

```bash
cargo run --locked --manifest-path desktop/Cargo.toml
cargo test --locked --manifest-path desktop/Cargo.toml
```

Le replay lit par défaut `data/raw/session_11253/laps/driver_1.json`.
Ce fichier est ignoré par Git : il doit avoir été téléchargé depuis le
notebook Data Engineer, ou être remplacé par un fichier OpenF1 local. Pour
choisir un autre fichier et pilote sous macOS ou Linux :

```bash
PACELAB_LAPS=data/raw/session_11253/laps/all.json PACELAB_DRIVER=1 \
  cargo run --locked --manifest-path desktop/Cargo.toml
```

Sous PowerShell, définir `$env:PACELAB_LAPS` et `$env:PACELAB_DRIVER`, puis
exécuter la même commande `cargo run`. En cas de fichier absent, invalide ou
sans tours pour le pilote, l'application affiche l'erreur. Sous Linux, Rune
demande notamment les bibliothèques d'exécution `libxkbcommon` et
`libwayland-client` ; consulter ses instructions pour la distribution utilisée.

Sur cette machine uniquement, Rust a été installé sans modifier le système dans
`.local/` ; pour utiliser cette installation depuis la racine du projet :

```bash
export CARGO_HOME="$PWD/.local/cargo" RUSTUP_HOME="$PWD/.local/rustup"
export PATH="$CARGO_HOME/bin:$PATH"
```

### Data Engineer

- Conserver les données brutes séparément des données préparées ; documenter
  les sessions téléchargées et les éventuels manques.
- Contrôler les schémas, doublons, valeurs manquantes et horodatages ; rendre
  les erreurs visibles.
- Utiliser PySpark pour joindre les données par session, pilote et temps,
  agréger les mesures de télémétrie par tour et écrire le résultat en Parquet.
- Documenter les exclusions et leur impact sur le nombre de tours utilisables.

### Data Analyst

- Explorer l'évolution du rythme pendant les relais, selon les gommes, pilotes,
  circuits, événements et conditions disponibles.
- Présenter les distributions, la qualité des données et les limites des
  comparaisons.
- Distinguer association et causalité : carburant, trafic, pilote et conditions
  influencent aussi le temps au tour.

### Data Scientist

- Cible initiale : temps du prochain tour, conditionné à la poursuite de la
  course dans des conditions normales. Les tours d'arrêt et événements
  exceptionnels sont hors du premier périmètre.
- Variables candidates disponibles au moment de la prédiction : temps récents,
  numéro du tour, âge et catégorie de gomme, dernière météo connue et résumés
  de télémétrie passée. Leur disponibilité et leur pertinence sont à vérifier.
- Comparer les modèles à une référence simple fondée sur le dernier tour.
  Comparer dix familles sur la validation chronologique de Suzuka, puis
  sélectionner les variables et hyperparamètres d'un CatBoost exportable
  en ONNX avant de le réentraîner par course. Les canaux de télémétrie passés
  sont comparés, mais leur disponibilité effective reste à vérifier.
- Tester les deux temps précédents, l'identité du pilote et le nombre de tours
  depuis le dernier arrêt horodaté observé. Ce dernier indicateur n'est pas une
  mesure de l'âge ou de l'usure des pneus.
- Comparer les baselines de lissage et les modèles sur plusieurs courses et
  fenêtres, avec filtres source/cible séparés et incertitude par course. Les
  écarts de passage à la ligne ne sont pas une mesure fiable du trafic réel.
- Évaluer les modèles sur les mêmes observations ; quantifier l'apport ou
  l'absence d'apport de la télémétrie.

## Évaluation et absence de fuite

- Pour chaque Grand Prix, entraîner séparément jusqu'à une coupure commune aux
  pilotes, située vers 80 % du nombre de tours observé, puis évaluer sur la fin.
  Les cibles d'entraînement doivent être terminées avant la coupure ; les tours
  en cours à ce moment sont exclus de l'entraînement.
- Reporter la MAE et la RMSE, globalement et par course, les tailles
  d'échantillon et les courses sans données suffisantes. Ces résultats
  conditionnels ne mesurent pas la performance en début de course.
- Ne pas choisir des variables ou paramètres sur la même fin de course puis
  présenter son score comme une évaluation indépendante de ce choix.
- Toute variable de prédiction doit être connue au plus tard à la fin du tour
  courant. Ne pas utiliser les temps ou la télémétrie futurs, la fin réelle d'un
  relais, une météo future ou des informations rétrospectives comme entrées.
- Filtrer rétrospectivement les tours exceptionnels pour l'évaluation ne donne
  qu'un score **conditionnel** sur les tours retenus, pas une performance sur
  toutes les situations de course. Ne pas utiliser ce filtre comme si l'avenir
  était connu dans le replay.
- Aucun gain, seuil de performance ou probabilité calibrée n'est garanti avant
  mesure.

## Replay et simulation

- Rejouer une course historique **tour par tour**, sans faire croire à un
  accès en direct. Présenter l'état disponible, le rythme et la prédiction.
- Comparer « arrêt maintenant » et « arrêt plus tard », sur le même horizon,
  avec un arrêt dans chaque scénario. Afficher les hypothèses, notamment sur
  les gommes, leur état, les conditions et le passage aux stands.
- Le modèle du prochain tour et la simulation sont distincts : pour un futur
  hypothétique, la télémétrie future réelle n'existe pas. Utiliser des profils
  historiques lorsque les données sont suffisantes ou des hypothèses
  réglables ; signaler clairement les cas insuffisamment étayés.
- La perte aux stands n'est pas seulement le temps d'immobilisation : comparer
  avec le temps de piste normal et éviter les doubles comptes.
- Ne pas afficher un pourcentage de réussite d'undercut ou une recommandation
  garantie sans méthode de validation et de calibration appropriée. Le trafic
  et les choix des autres pilotes ne sont pas automatiquement connus.

## Priorités et exclusions

**Socle pour le rendu :** ingestion et préparation Spark, analyse de relais,
prédiction comparée à une référence, évaluation honnête et restitution.
Ajouter le simulateur dès que sa qualité le permet.

Le projet ne vise pas la prédiction du vainqueur, un service temps réel
opérationnel, ni un volet cybersécurité. Kafka, Redis, Monte-Carlo, capteurs
virtuels et recommandations d'undercut probabilistes ne sont pas requis.
Ne pas ajouter une technologie uniquement pour impressionner.

Ne pas interpréter automatiquement une baisse de vitesse en virage comme de
l'usure ou de la glisse, ni appliquer une correction carburant générique comme
une mesure physique. Les paramètres et les causes ne sont pas directement
observables dans les données retenues.

## Étapes envisagées

1. vérifier la couverture 2026 et mettre en place
   l'ingestion.
2. préparer les données avec Spark et analyser les relais.
3. entraîner et évaluer les références et modèles.
4. construire le replay et les scénarios.
5. documenter résultats et limites, préparer les slides
   et répéter la présentation.

Réduire les extensions avant de compromettre le socle. Consulter
la [feuille de route](ROADMAP.md) pour l'avancement vérifié.
