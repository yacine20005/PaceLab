# Première baseline de prédiction

`train_model.py` entraîne un `GBTRegressor` avec PySpark ML sur les tours
éligibles. Il lit exclusivement les partitions `train` et `validation` du jeu
supervisé ; la partition `test` n'est pas chargée. Les entrées sont les
variables `feature_*` connues à la fin du tour : numéro du tour, dernier temps
au tour et météo connue jusque-là. Les valeurs météo manquantes sont imputées
par leur médiane calculée sur l'entraînement.

Le modèle prédit la différence entre le prochain temps au tour et le dernier
temps au tour, puis ajoute cette différence au dernier temps. La référence
prévoit simplement que le prochain tour aura le même temps que le dernier.
Cette baseline reste volontairement simple et ne prétend pas simuler un arrêt
aux stands.

## Reproduction

Le modèle et ses métriques sont enregistrés sous `models/`, ignoré par Git.
Les chemins peuvent être changés avec `--dataset`, `--model-output` et
`--metrics-output`. Les sorties existantes ne sont pas écrasées.

## Résultat de validation — 1er décembre 2026

Le découpage est chronologique et porte sur des courses entières : 2 403
exemples éligibles de Melbourne, Suzuka et Silverstone pour l'entraînement ;
847 exemples de Monza pour la validation. Le test final (Interlagos et Las
Vegas) n'a pas été consulté.

| Prédicteur | MAE (s) | RMSE (s) |
|---|---:|---:|
| Dernier tour | **0,486** | 0,957 |
| GBT sur l'écart de temps | 0,517 | **0,892** |

Le GBT réduit la RMSE, mais ne bat pas la référence sur la MAE, métrique
principale retenue. La référence du dernier tour reste donc le choix courant ;
le modèle complexe ne doit pas être présenté comme une amélioration démontrée.
Un premier essai prédisant directement le temps du prochain tour a obtenu une
MAE de 4,888 s sur cette validation et n'a pas été retenu.

La validation représente un seul circuit absent des données d'entraînement.
Les 847 tours ne constituent pas 847 validations indépendantes de la
généralisation à de nouveaux circuits. Les résultats sont conditionnels aux
filtres d'éligibilité décrits dans `build_dataset.py` ; les courses test restent
réservées pour une évaluation finale après gel des choix méthodologiques.

Le rapport JSON complet, avec métriques par course et paramètres, est généré
localement par le script et n'est pas versionné avec les données ou modèles.
