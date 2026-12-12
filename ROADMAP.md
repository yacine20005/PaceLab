# Feuille de route — Pitwall F1 2026

Suivi à maintenir au fil du projet. Les dates sont indicatives ; l'échéance
annoncée est le **16 décembre 2026**. Une case n'est cochée que lorsque le
résultat correspondant a été vérifié.

## 1. Cadrage et données

- [x] Définir les questions métier, la source OpenF1 et le périmètre 2026.
- [x] Identifier les trois rôles et les limites méthodologiques dans le
  [cadrage](README.md).
- [ ] Vérifier la disponibilité et la qualité des données de plusieurs courses
  2026 pour tous les endpoints nécessaires, notamment la télémétrie ; documenter
  les manques. L'[inventaire](docs/coverage.md) couvre 22 courses ; la
  télémétrie brute a fait l'objet de contrôles minimaux, mais sa qualité détaillée
  reste à étudier.
- [x] Mettre en place et tester une première ingestion OpenF1 ciblée.
- [x] Télécharger un échantillon limité de Suzuka 2026 et vérifier les réponses
  principales ; les volumes et limites sont précisés dans le [README](README.md).
- [x] Sélectionner les 22 courses préparées et définir une coupure
  chronologique à l'intérieur de chaque course.
- [ ] Télécharger et conserver séparément les données brutes nécessaires ;
  documenter provenance, date et paramètres d'extraction.

**Résultat attendu :** un jeu brut reproductible et des courses sélectionnées.

## 2. Data engineering et analyse

- [x] Préparer un environnement Java et PySpark compatibles et documenter
  l'installation locale.
- [x] Créer un premier pipeline PySpark qui valide les données brutes,
  signale des problèmes de qualité et produit des tours en Parquet.
- [x] Associer tours, relais et dernière météo connue à la fin du tour, en
  documentant les limites temporelles des données de relais.
- [ ] Ajouter le contexte des arrêts et événements de course, puis valider les
  conditions d'utilisation des données de relais en prédiction.
- [x] Mesurer les données manquantes et les exclusions et explorer leur impact
  dans le [notebook Data Analyst](notebooks/02_data_analyst.ipynb).
- [x] Explorer les rythmes selon les relais, gommes et circuits avec des
  visualisations descriptives, sans conclure à une causalité.
- [x] Créer et exécuter des notebooks Data Engineer et Data Analyst, centrés
  sur la qualité des données et une première analyse descriptive de Suzuka.

**Résultat attendu :** des tables préparées reproductibles et une première
analyse, avec contrôles vérifiés sur un échantillon de courses.

## 3. Modélisation et évaluation

- [x] Construire la cible « temps du prochain tour » et les variables connues
  à la fin du tour courant, sans fuite d'information future.
- [x] Définir les tours ordinaires retenus et quantifier les exclusions.
- [x] Établir une référence simple fondée sur le dernier temps au tour.
- [x] Entraîner et évaluer des modèles séparés pour chaque course, après une
  coupure temporelle commune aux pilotes. Voir [docs/model.md](docs/model.md).
- [x] Conserver la télémétrie horodatée en Parquet, agréger les canaux par tour
  terminé et comparer les modèles avec/sans télémétrie sur les mêmes observations.
  Le premier GBT reste moins bon que la référence globale.
- [x] Comparer dix candidats sur la validation de Suzuka et réentraîner le
  candidat retenu pour chaque course évaluable. Les résultats exploratoires
  sont décrits dans [docs/model.md](docs/model.md).
- [x] Examiner les exclusions de la fin de course non évaluable de Monaco.
- [x] Comparer des groupes de variables et une recherche bornée
  d'hyperparamètres par validation temporelle sur Suzuka.
- [x] Tester les tours récents, l'identité du pilote et un indicateur d'arrêts
  observés, avec contrôles temporels et comparaison aux références sur les
  mêmes observations. L'indicateur ne mesure pas l'âge réel des pneus.
- [x] Comparer persistance, médiane, EWMA et Huber, puis des modèles par course
  et globaux sur plusieurs fenêtres. Documenter les scores conditionnels, les
  filtres source/cible et les intervalles bootstrap par course.
- [x] Construire les variables causales expérimentales dans Spark et vérifier
  l'absence de fuite synthétique ; le passage à la ligne n'est pas un écart de
  trafic validé et les heures de publication restent inconnues.
- [ ] Réserver de nouvelles données jamais examinées pour une évaluation
  indépendante : les fins de course actuelles ont déjà été consultées.
- [x] Exporter les prédictions historiques et un modèle ONNX par course ;
  comparer les inférences ONNX à Python et vérifier un essai Rust sur macOS.

**Résultat attendu :** un modèle évalué honnêtement, même si les résultats sont
moins bons que la référence ou que la télémétrie n'apporte rien.

## 4. Restitution et scénarios

- [ ] Construire une interface de bureau Rune rejouant une course historique
  tour par tour. Un premier replay des tours bruts et de la référence
  « dernier tour » est compilé et testé sur macOS ; le fonctionnement en fenêtre
  et sur Windows/Linux reste à vérifier.
- [ ] Intégrer les données préparées et les prédictions du pipeline ; afficher
  rythme, conditions et limites sans utiliser d'informations futures.
- [ ] Préparer une distribution reproductible pour le groupe, ainsi qu'une
  solution de repli si Rune pose problème avant le rendu.
- [ ] Si les données le permettent, comparer arrêt immédiat et arrêt différé
  sur le même horizon ; afficher hypothèses et incertitudes sans faire passer
  le résultat pour un fait observé.

**Résultat attendu :** une démonstration reproductible ; si le simulateur
n'est pas suffisamment étayé, expliquer ses limites plutôt que le présenter
comme fiable.

## 5. Livraison

- [ ] Vérifier les commandes de reproduction sur un environnement propre.
- [ ] Documenter les sources, résultats, biais, limites et choix techniques.
- [ ] Préparer les slides et répartir le récit entre les trois rôles.
- [ ] Répéter la soutenance et conserver une solution de repli pour la démo.

**Priorité :** livrer le pipeline, l'analyse, le modèle et une restitution
compréhensible avant les extensions. La comparaison 2023–2025 est facultative.
