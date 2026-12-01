# Pitwall F1 2026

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

**Prédiction :** à la fin d'un tour, peut-on prédire le temps du prochain tour
en conditions normales à partir des informations alors disponibles ? L'ajout
de télémétrie passée améliore-t-il le résultat par rapport aux données par tour
seules ?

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
- Six courses 2026 non annulées ont été téléchargées pour les données par tour
  et de contexte. L'[inventaire](docs/coverage.md) décrit leur couverture et
  propose un découpage chronologique ; la télémétrie n'est disponible
  localement que pour un pilote à Suzuka.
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
    → baseline PySpark ML et évaluation chronologique
    → replay et scénarios dans Streamlit
```

Spark effectue la préparation et le premier modèle ; il n'est pas nécessaire
de déployer un cluster distribué pour une démonstration locale. L'entraînement
et les limites de l'évaluation sont décrits dans [docs/model.md](docs/model.md).

Le code est organisé en quatre scripts indépendants, chacun responsable d'une
étape : ingestion (`openf1_ingest.py`), préparation (`spark_prepare.py`),
jeu supervisé (`build_dataset.py`) et entraînement (`train_model.py`). Les
échanges entre étapes se font par fichiers bruts, Parquet et modèle enregistrés
localement ; les tests se trouvent dans `tests/`. Cette séparation suffit au
périmètre actuel, sans ajouter de package ou de couches intermédiaires.

Le code, les docstrings, les commentaires et les messages des scripts sont
en anglais ; la documentation et les fichiers Markdown restent en français.
Les noms de champs déjà produits par les rapports existants restent inchangés
pour préserver leur compatibilité.

### Première ingestion disponible

Le script `openf1_ingest.py` utilise la bibliothèque standard de Python pour
télécharger une réponse historique à la fois, sans traitement ni dépendances
externes. Sous macOS ou Linux :

```bash
python3 openf1_ingest.py --session 11253 --endpoint laps --driver 1
python3 openf1_ingest.py --session 11253 --endpoint stints --driver 1
python3 openf1_ingest.py --session 11253 --endpoint car_data --driver 1
python3 -m unittest discover -s tests -v
```

Le résultat est enregistré sous `data/raw/session_<session>/<endpoint>/`, dans
`driver_<pilote>.json` ou `all.json`. Le dossier brut est ignoré par Git.
Un fichier existant n'est pas écrasé sans `--force` ; cette option remplace
explicitement l'ancienne réponse. Le script espace ses propres requêtes, mais
les autres clients peuvent aussi utiliser le quota de l'API : une erreur HTTP,
notamment 429, est signalée et nécessite une nouvelle tentative manuelle.

Au 1er décembre 2026, un échantillon de Suzuka (session 11253, pilote 1) a
été téléchargé : 53 tours, 2 relais, 1 arrêt, 156 relevés météo pour la
session et 34 764 mesures de télémétrie. Depuis, les données par tour et de
contexte de six courses ont été collectées ; voir l'[inventaire et le protocole
proposé](docs/coverage.md). Cela ne démontre pas la couverture complète de la
saison. Le script ne collecte pas encore automatiquement la date d'extraction :
la traçabilité complète reste à mettre en place avant le jeu de données définitif.
Les réponses sont chargées en mémoire ; un téléchargement de télémétrie sur
une session entière peut être volumineux.

Les instructions et limites du premier pipeline figurent dans
[docs/spark.md](docs/spark.md).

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
- Comparer une référence simple fondée sur le dernier tour à un modèle PySpark
  utilisant les données par tour, puis à un modèle enrichi par la télémétrie
  seulement si les variables sont réellement disponibles au moment prévu.
  Un gradient boosting est un candidat, pas une garantie de gain.
- Évaluer les modèles sur les mêmes observations ; quantifier l'apport ou
  l'absence d'apport de la télémétrie.

## Évaluation et absence de fuite

- Séparer chronologiquement des **courses entières** : premières courses pour
  l'entraînement, suivantes pour les choix de modèle, dernières pour le test
  final. La répartition exacte dépendra de la disponibilité des données.
- Ne pas utiliser le test final pour choisir les paramètres ou les variables.
  Reporter notamment l'erreur absolue moyenne en secondes, globalement et par
  course, ainsi que les tailles d'échantillon et la comparaison aux références.
- Les circuits de test pourront être absents de l'entraînement : documenter ce
  cas et les limites de généralisation.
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
Ajouter ensuite la comparaison avec télémétrie et le simulateur dès que leur
qualité le permet.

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
