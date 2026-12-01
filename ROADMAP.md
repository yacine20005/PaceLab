# Feuille de route — Pitwall F1 2026

Suivi à maintenir au fil du projet. Les dates sont indicatives ; l'échéance
annoncée est le **16 décembre 2026**. Une case n'est cochée que lorsque le
résultat correspondant a été vérifié.

## 1. Cadrage et données

- [x] Définir les questions métier, la source OpenF1 et le périmètre 2026.
- [x] Identifier les trois rôles et les limites méthodologiques dans le
  [cadrage](README.md).
- [ ] Confirmer auprès de l'enseignant si Spark est obligatoire et vérifier
  les éventuels critères de notation et livrables.
- [ ] Vérifier la disponibilité et la qualité des données de plusieurs courses
  2026 pour tous les endpoints nécessaires, notamment la télémétrie ; documenter
  les manques. Un premier [inventaire de six courses](docs/coverage.md) est
  disponible.
- [x] Mettre en place et tester une première ingestion OpenF1 ciblée.
- [x] Télécharger un échantillon limité de Suzuka 2026 et vérifier les réponses
  principales ; les volumes et limites sont précisés dans le [README](README.md).
- [ ] Choisir et figer des courses entières d'entraînement, de validation et
  de test, dans l'ordre chronologique, après contrôle de disponibilité. Un
  premier découpage est proposé dans l'inventaire.
- [ ] Télécharger et conserver séparément les données brutes nécessaires ;
  documenter provenance, date et paramètres d'extraction.
- [ ] Vérifier les droits des supports de cours et conditions de réutilisation
  des données avant toute publication.

**Résultat attendu :** un jeu brut reproductible et des courses sélectionnées,
sans utiliser les courses de test pour choisir le modèle.

## 2. Data engineering et analyse

- [x] Préparer un environnement Java et PySpark compatibles et documenter
  l'installation locale.
- [x] Créer un premier pipeline PySpark qui valide les données brutes,
  signale des problèmes de qualité et produit des tours en Parquet.
- [x] Associer tours, relais et dernière météo connue à la fin du tour, en
  documentant les limites temporelles des données de relais.
- [ ] Ajouter le contexte des arrêts et événements de course, puis valider les
  conditions d'utilisation des données de relais en prédiction.
- [ ] Mesurer les données manquantes, les exclusions et leur impact.
- [ ] Analyser les rythmes par relais, gomme et circuit ; produire des
  visualisations interprétables sans conclure à une causalité non démontrée.

**Résultat attendu :** des tables préparées reproductibles et une première
analyse, avec contrôles vérifiés sur un échantillon de courses.

## 3. Modélisation et évaluation

- [x] Construire la cible « temps du prochain tour » et les variables connues
  à la fin du tour courant, sans fuite d'information future.
- [x] Définir les tours ordinaires retenus et quantifier les exclusions.
- [x] Établir une référence simple fondée sur le dernier temps au tour.
- [x] Entraîner et comparer une première baseline PySpark ML sur validation ;
  elle n'améliore pas la MAE de la référence. Voir [docs/model.md](docs/model.md).
- [ ] Tester sur les courses réservées : erreur absolue moyenne en secondes,
  détail par course, tailles d'échantillon et comparaison à la référence.
- [ ] Ajouter des résumés de télémétrie passée et comparer les modèles sur les
  mêmes observations si la couverture des données le permet.

**Résultat attendu :** un modèle évalué honnêtement, même si les résultats sont
moins bons que la référence ou que la télémétrie n'apporte rien.

## 4. Restitution et scénarios

- [ ] Créer une interface Streamlit rejouant une course historique tour par
  tour avec les seules informations disponibles à chaque instant.
- [ ] Afficher rythme, prédiction et conditions, avec les limites applicables.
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
