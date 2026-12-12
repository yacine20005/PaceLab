# Préparation locale PySpark

Ce premier pipeline traite les JSON déjà téléchargés : **laps** et **stints**
sont obligatoires, **weather** est facultatif. Il produit une ligne par tour
en Parquet, sans télémétrie, cible, modèle ni nettoyage des courses. Les tours
aux stands et autres événements ne sont ni détectés ni exclus. Les nombres
rapportés ne certifient donc pas que les tours sont ordinaires ou utilisables
pour l'évaluation.

## Installation locale

Python 3.11 et Java 17 sont nécessaires. Aucun installateur système n'est
requis : réutiliser un JDK 17 existant, ou décompresser un JDK compatible avec
la machine sous `.local/` et pointer `JAVA_HOME` sur son répertoire racine.

Le script et les tests placent les fichiers temporaires Spark et Java sous
`.local/`. `.venv/`, `.local/`, `data/raw/` et `data/processed/` doivent rester
ignorés par Git. Aucune commande ne télécharge de données OpenF1.
Le [README](../README.md#installation-et-utilisation) explique l'installation
avec uv, la configuration de Java et les commandes de démarrage. NumPy est
inclus dans les dépendances car PySpark ML l'utilise pour le modèle décrit dans
[model.md](model.md).

## Exécution

```bash
uv run --locked python spark_prepare.py --session 11253 --driver 1 --source all \
  --output data/processed/session_11253/driver_1_source_all
# ou, pour tous les pilotes d'une session disposant de fichiers all.json :
uv run --locked python spark_prepare.py --session 11253 --source all \
  --output data/processed/session_11253/all_source_all
```

Pour chaque endpoint, le script lit **un seul fichier** dans
`data/raw/session_<session>/<endpoint>/`. Pour un pilote, il accepte
`driver_<pilote>.json` ou `all.json` filtré. Par défaut (`--source auto`), si les
deux coexistent, il s'arrête au lieu de les cumuler. Sans `--driver`, ce mode
exige `all.json` et aucun fichier `driver_*.json` au même endpoint.
Avec `--source all`, seuls les fichiers `all.json` sont lus, même si des fichiers
par pilote coexistent ; `--driver` filtre ensuite leurs lignes. Aucun repli sur
un fichier pilote n'est fait si `all.json` manque. La météo est toujours `all.json`.
Des fichiers individuels d'autres pilotes ne sont pas cumulés. Les sources
effectivement choisies sont affichées.

Les commandes ci-dessus sélectionnent ainsi les fichiers `all.json` de Suzuka
déjà présents sans modifier les bruts ni créer de liens intermédiaires.

La sortie par défaut est `data/processed/session_<session>/driver_<pilote>/`
ou `.../all/`. `--output` permet d'en choisir une autre. Le script refuse une
sortie existante ou qui chevauche le répertoire brut ; il ne remplace jamais
un résultat. Pour relancer, choisir un nouveau chemin ou supprimer
explicitement l'ancienne sortie après vérification. Un échec pendant l'écriture
peut laisser un répertoire partiel à retirer manuellement.
Les erreurs attendues de validation (`ValueError`) et d'accès aux fichiers
(`OSError`) affichent `Error: ...` avec un code de sortie 1. Les autres erreurs,
notamment celles de programmation ou du moteur Spark, remontent avec leur trace
pour ne pas masquer leur diagnostic.

## Contrôles et temporalité

- Les identifiants de session, pilote et tour sont obligatoires et positifs ;
  une session incohérente, un pilote incohérent dans un fichier individuel,
  une clé de tour dupliquée, un relais invalide/dupliqué/chevauchant, ou une
  date météo dupliquée fait échouer le traitement. Les fichiers JSON doivent
  être des listes d'objets. Les relais vides sont acceptés mais signalés via
  le nombre de tours sans relais ; aucun tour sélectionné est une erreur.
- Un relais initial `stint_number=1`, de `lap_start=1` à `lap_end=0`, est
  reconnu comme vide uniquement si le deuxième relais du même pilote commence
  au tour 1 avec une fin valide. Il ne couvre alors aucun tour et est compté
  dans `empty_initial_stints`. Sans ce successeur, le traitement échoue.
- Une durée absente, invalide ou non positive devient nulle. Une date sans
  fuseau explicite ou invalide devient nulle. L'instant d'observation est le
  début du tour plus sa durée, en UTC ; sans l'un des deux aucune météo n'est
  attribuée. Les dates météo invalides sont comptées puis écartées.
- La météo retenue est la dernière mesure de la session **à ou avant** cet
  instant, sans limite d'ancienneté. `weather_time` permet d'évaluer sa
  fraîcheur. Une mesure future n'est jamais utilisée. Les champs météo
  manquants restent nuls ; la température de piste n'est pas celle des pneus.
- La jointure relais utilise rétrospectivement ses bornes inclusives pour
  identifier le relais, mais ni `lap_end` ni `lap_start` ne sont exportés.
  `tyre_age_at_lap_start` vaut l'âge déclaré au début du relais plus le nombre
  de tours écoulés depuis ce début, ou null si l'âge manque. Les sources
  OpenF1 ne fournissent pas ici l'heure de publication de ces informations :
  leur disponibilité effective en direct reste à vérifier avant modélisation
  ou replay. Les trous entre relais restent sans correspondance ; la présence
  ou l'absence de cette correspondance dépend donc des bornes rétrospectives et
  ne doit pas être utilisée comme variable prédictive sans vérification.
- Les nombres de tours sans durée, date, instant, relais, gomme, âge, météo,
  indicateur de sortie des stands et chaque champ météo sont affichés, ainsi
  que le nombre de dates météo invalides. Ces compteurs ne distinguent pas
  toujours une valeur invalide d'une valeur absente. Les doublons sont refusés,
  pas dédupliqués silencieusement. Aucun tour n'est exclu pour événement.

## Vérification

```bash
mkdir -p .local/spark-tmp
TMPDIR="$PWD/.local/spark-tmp" uv run --locked python -m unittest discover -s tests -v
```

Vérifié localement avec Python 3.11, PySpark 3.5.7 et JDK 17 : 19 tests
réussis. Sur les fichiers `all.json` déjà présents de Suzuka, sélection du
pilote 1 avec `--source all` : 53 tours écrits, aucun sans
durée, date, relais ou météo, aucune date météo invalide. Ce résultat limité
ne prouve ni la qualité complète ni la couverture des courses ; les bruts
restent nécessaires pour la traçabilité.
La commande tous pilotes ci-dessus a également réussi : 1 108 tours conservés,
dont 2 sans durée, instant d'observation, relais ni météo attribuée.

Le 1er décembre 2026, le pipeline a également traité les cinq autres courses
de l'inventaire, tous pilotes, avec `--source all` :

| Session | Tours | Sans durée | Sans relais | Sans météo |
|---|---:|---:|---:|---:|
| Melbourne 11234 | 1 008 | 5 | 4 | 5 |
| Silverstone 11326 | 1 114 | 3 | 3 | 3 |
| Monza 11361 | 1 055 | 3 | 3 | 3 |
| Interlagos 11412 | 1 437 | 2 | 1 | 2 |
| Las Vegas 11420 | 989 | 5 | 2 | 5 |

Ces comptages décrivent les sorties brutes préparées, pas des tours considérés
valides pour l'entraînement. Les données préparées sont locales et ignorées
par Git ; aucun nettoyage des arrêts ou événements n'a encore été réalisé.
