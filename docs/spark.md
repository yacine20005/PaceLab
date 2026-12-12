# Collecte et préparation PySpark

Le [notebook Data Engineer](../notebooks/01_data_engineer.ipynb) contient
l'ingestion OpenF1, la préparation des tours, la conversion de la télémétrie,
la construction des paires supervisées et des contrôles de non-régression.
Python 3.11, Java 17 et les dépendances du projet sont nécessaires ; le
[README](../README.md#installation-et-utilisation) indique comment démarrer.

## Utilisation

Exécuter les cellules dans l'ordre depuis la racine du projet ou le dossier
`notebooks/`. Le réseau et les écritures métier sont désactivés par défaut.
La cellule d'ingestion propose `RUN_DOWNLOAD` ; les cellules de préparation
proposent `RUN_PREPARE`, `RUN_TELEMETRY` et `RUN_BUILD`. Les activer seulement
après avoir choisi les sources et des chemins de sortie distincts. Par défaut,
les trois étapes utilisent `data/processed/`, comme les autres notebooks. Pour
une reconstruction isolée, changer `PIPELINE_OUTPUT`, puis adapter les chemins
des notebooks Data Analyst et Data Scientist. La
construction complète exige les 22 sessions de l'[inventaire](coverage.md),
leurs tours préparés, les JSON `race_control` et `pit`, et les fichiers
`car_data` par pilote.

Les réponses brutes sont stockées dans `data/raw/session_<session>/<endpoint>/`,
sous `driver_<pilote>.json` ou `all.json`. La collecte utilise un verrou pour
espacer les requêtes de 2,1 s. Une erreur HTTP, notamment 429, est signalée ;
le quota peut aussi être consommé par d'autres clients. Un fichier brut existant
n'est remplacé que si `force=True` est explicitement demandé. Les réponses
sont chargées en mémoire et peuvent être volumineuses. La date d'extraction
n'est pas encore systématiquement enregistrée.

Pour les tours, `laps` et `stints` sont obligatoires, `weather` facultatif.
Le mode de source `auto` refuse les sources ambiguës ; `all` sélectionne
explicitement `all.json`. Les identifiants invalides, doublons et relais
invalides ou chevauchants sont signalés. Un relais initial allant du tour 1 au
tour 0 n'est accepté comme vide que si un relais suivant commence au tour 1.
Les chemins d'entrée et de sortie ne doivent pas se chevaucher ; les sorties
existantes ne sont pas écrasées.

## Temporalité et télémétrie

La météo est le dernier relevé à ou avant la fin calculée du tour ; son
horodatage permet d'apprécier son ancienneté. Les dates invalides sont
signalées. La jointure des relais utilise leurs bornes historiques : les
heures de publication d'OpenF1 ne sont pas connues et la disponibilité en
direct des informations de gomme n'est pas établie.

Le Parquet `data/processed/car_data/` conserve les 17 163 046 relevés
horodatés collectés, partitionnés par session, avec tous les champs observés
de `car_data`. Le DRS est nul dans les fichiers disponibles. La conversion ne
filtre pas les valeurs ; la préparation des paires calcule ensuite des
agrégats sur le tour courant. Sa borne de fin est limitée au début du tour
suivant lorsque celui-ci est plus précoce, pour tenir compte des décalages
d'horodatage. Ces contrôles ne prouvent pas la qualité physique ou la
disponibilité immédiate des signaux.

Les paires supervisées sont sous `data/processed/supervised_in_race/`. Leurs
motifs d'exclusion sont rétrospectifs et peuvent dépendre du tour cible :
l'éligibilité ne doit pas être présentée comme une information connue au
moment de prédire. Voir [model.md](model.md).

## Vérification

Les contrôles intégrés sont activés en lançant le notebook avec
`PACELAB_RUN_SELF_TESTS=1`. Avec `PACELAB_RUN_REAL_CHECKS=1`, une comparaison
supplémentaire prépare les tours du pilote 1 à Suzuka dans un dossier isolé,
vérifie l'égalité des lignes avec le Parquet existant et le refus
d'écrasement, puis supprime ce dossier. Le README donne la commande complète.
Ces vérifications nécessitent les données locales ; aucun téléchargement ni
écrasement n'est effectué.

Après migration, **31 tests** passent et les 53 tours de cet échantillon sont
identiques à la sortie précédente. Les contrôles du modèle sont dans le
notebook Data Scientist. La reconstruction complète des 22 courses n'a pas
été refaite dans cette vérification ; les données et rapports restent locaux
et ignorés par Git.
