# Feuille de route — PaceLab (Risque d'arrêt F1 2023–2026)

Suivi maintenu au fil du projet. Échéance annoncée : **16 décembre 2026**. Une
case n'est cochée que lorsque le résultat correspondant a été vérifié.

## 1. Cadrage et données (2023–2026)

- [x] Définir la question métier (« arrêt observé dans les deux prochains
  tours »), la source OpenF1 et le rôle des trois profils dans [README.md](README.md).
- [x] Mettre en place l'ingestion atomique OpenF1 avec verrou de débit et
  métadonnées UTC/SHA-256 dans [01_data_engineer.ipynb](notebooks/01_data_engineer.ipynb).
- [x] Collecter les endpoints `laps`, `pit`, `weather`, `race_control`, `stints`
  et `intervals` sur 86 courses principales 2023–2026 (couverture 86/86 sur les
  six endpoints) et exclure explicitement 6 courses initiales 2023 sans labels
  `pit` + 1 course annulée ([docs/coverage.md](docs/coverage.md)).
- [x] Documenter les limites persistantes des données publiques (absence d'usure
  physique/température interne de pneu, absence d'horodatage de publication pour
  `stints`, absence de simulation complète d'undercut/distance nominale et de
  latence live vérifiée).

## 2. Data engineering PySpark et analyse descriptive

- [x] Préparer un environnement Python 3.11, Java 17 et PySpark 3.5.7
  reproductible avec `uv`.
- [x] Construire avec PySpark `data/processed/pit_risk_v2/` (96 508 sources,
  92 728 labels observables, 22 variables causales avec gomme/âge pneu sans
  `lap_end` et forward-fill `intervals` en *event time*) sans filtre
  rétrospectif « tours propres », en conservant `pit_risk_v1/` pour
  comparaison.
- [x] Fiabiliser le parseur `race_conditions` (distinction
  `RED FLAG - RACE SUSPENDED` / `Flag/RED` vs notes `RED FLAG INFRINGEMENT` à
  Monaco) et valider 17 tests unitaires + contrôles causaux Spark (incluant
  `parse_interval_value`, `stints` et `intervals`).
- [x] Réconcilier les 867 arrêts bruts 2026 avec les 840 événements
  observables et documenter les 3 arrêts sans tour suivant (sans les déclarer
  DNF confirmés).
- [x] Explorer couverture, censure, prévalence par saison/circuit/gomme
  (`SOFT`/`MEDIUM`/`HARD`) et distribution de `feature_interval_ahead` dans
  [02_data_analyst.ipynb](notebooks/02_data_analyst.ipynb), sans confondre
  association et causalité.

## 3. Modélisation, calibration et politiques de surveillance

- [x] Entraîner sur 2023–2024, sélectionner sur 2025 parmi 8 configurations
  Logistic/HGB/CatBoost et évaluer sur 2026 dans
  [03_data_scientist.ipynb](notebooks/03_data_scientist.ipynb).
- [x] Mesurer l'apport de l'historique sur les 11 dernières courses 2026
  (AP 0,1584 vs 0,1099) et documenter le biais de circuit (10/11 circuits vus
  contre 0/11).
- [x] Diagnostiquer les seuils sur 2025 (F1, 20 %, 30 %, 50 % irréalisable),
  les régimes à l'arrêt et le timing des fausses alertes (24,70 % à $n+3$–$n+5$,
  106/500 manqués avec SC/VSC nouvelle).
- [x] Recadrer en score de surveillance post-course : calibration Platt sur
  2025 (Brier 0,058657 vs 0,060426) et Top-3 causal en *event time* avec
  ex-æquo exactement moyennés (62,98 % vs 54,77 % ; replay 354/840 = 42,14 %).
- [x] Évaluer le budget dur (15/course, coupe-circuit actif dès 2025 → 31/840
  contre 48/840, épuisement tours 1–3/6–8 à Melbourne/Monaco) et vérifier
  l'objectif alternatif à budget moyen ($\le 15$/course sur 2025, seuil
  0,218920 → 52/840 sans plafond, 46/840 avec plafond ; baseline âge
  infaisable à 22,25/course).
- [x] Enrichir avec `stints` et `intervals` causaux (`pit_risk_v2`, 22
  variables) et mesurer le comparatif `v1 → v2` dans
  [03_data_scientist.ipynb](notebooks/03_data_scientist.ipynb) : AP 2026
  `0,1631 → 0,1801`, Brier Platt `0,058657 → 0,058232`, Top-3 causal
  `62,98 % → 66,37 %` (+11,60 pts sur l'âge), budget dur `31 → 37/840` (`4,40 %`,
  précision `9,39 % → 15,55 %`), budget moyen `52 → 55/840` (`6,55 %` sans
  plafond) — en confirmant que l'alerte binaire à budget reste non viable.
- [ ] Ajouter une table sourcée de tours nominaux pour tester la progression
  normalisée et la baseline complète `circuit × gomme × âge` (en complétant
  d'éventuelles simulations d'undercut).
- [ ] Valider les heures de publication OpenF1 et réserver des courses inédites
  pour une évaluation indépendante vierge.

## 4. Restitution et livraison

- [ ] Après le rendu, évaluer puis construire une interface Streamlit si les
  extensions ci-dessus apportent une valeur démontrée.
- [x] Nettoyer les dépendances inutilisées (`uv lock --check`), les fichiers morts et
  vérifier les commandes de reproduction de bout en bout.
- [x] Créer et compiler la présentation Beamer 100 % centrée sur le risque
  d'arrêt en 3 interventions de 5 minutes (14 slides + 2 annexes), avec
  [notes orales chronométrées](report/notes_orales.md) et
  [fiche Q&A](report/qa_soutenance.md).
- [x] Rédiger et compiler le rapport scientifique bilingue en LaTeX
  ([français](report/rapport_fr.tex), [anglais](report/report_en.tex)) et
  vérifier les deux PDF correspondants.
- [x] Vérifier les chiffres et les formulations de la soutenance, distinguer
  censure et sources invalides, préciser les limites des contrôles causaux et
  du budget moyen 2025, puis recompiler et contrôler les trois PDF.
- [x] Préparer une [version centrée sur la démarche](report/presentation_demarche.pdf)
  et ses [notes orales](report/notes_demarche.md), en conservant la version
  détaillée ; enrichir d'exemples techniques, compiler et contrôler les 14 slides
  ainsi que les chiffres ajoutés. Clarifier la censure et le replay d'alertes,
  illustrer les profils de pneus et le découpage chronologique, puis préciser la
  comparaison des versions, simplifier les explications après relecture et
  expliquer oralement ce qu'est Parquet et pourquoi il a été choisi, puis
  préciser les données et le lissage utilisés pour ajuster les baselines et
  structurer les notes du Data Scientist selon le déroulement des slides.
- [ ] Répéter la soutenance à trois voix avec chronomètre (noms complétés :
  Julian HOLIVE, Yanis MZYENE et Yacine Hamadouche).
