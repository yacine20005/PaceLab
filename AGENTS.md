# Instructions pour les agents

Lire [`README.md`](README.md) avant de travailler : il contient le cadrage, les
choix techniques, les contraintes et les limites du projet. Consulter et mettre
à jour [`ROADMAP.md`](ROADMAP.md) au fur et à mesure ; ne cocher que les tâches
dont le résultat a été vérifié.

Mettre ce document de référence à jour lorsque les décisions ou les résultats
du projet évoluent.

Écrire le code, ses commentaires, les docstrings et les messages des scripts
en anglais. Garder la documentation et les fichiers Markdown en français.
Chaque fonction doit avoir une docstring. Pour les fonctions du pipeline,
préciser les paramètres, le retour, les erreurs et les effets de bord lorsqu'ils
sont pertinents ; une description courte suffit pour un test simple. Conserver
les interfaces et formats de données existants sauf si un changement est
explicitement nécessaire et documenté.

La logique Python du projet et ses contrôles sont maintenus dans les trois
notebooks, sans fichiers source `.py`. Les données, rapports et modèles restent
séparés des notebooks.

PaceLab porte uniquement sur le risque d'arrêt dans les deux prochains tours :
ne pas appliquer de filtre rétrospectif « tours propres ». Un horizon incomplet est
censuré, pas étiqueté négatif. L'apprentissage historique utilise 2023–2024,
la sélection 2025 et l'évaluation exploratoire 2026 sur `data/processed/pit_risk_v2/`
(`pit_risk_v1` est conservé comme point de comparaison). Ne pas utiliser les bornes
finales des relais (`lap_end`) ni la distance finale de course comme caractéristiques.
Les caractéristiques issues de `stints` et `intervals` restent strictement causales en
*event time* (`lap_start <= lap_number` avec priorité `stint_number` décroissant en cas
d'ex-æquo sur `lap_start`, `interval_us <= end_us`) et sans invention de
gommes ou de distance nominale. Le score de surveillance garde le classifieur
historique figé ; Platt et les seuils à budget sont appris sur 2025 uniquement. Le Top-3
utilise des sources déjà terminées au checkpoint commun, jamais les fins futures des
autres voitures ; un arrêt déjà passé ne reçoit pas de crédit. Les sources censurées
restent candidates et consomment un budget si sélectionnées. Distinguer le
Hit-Rate conditionnel, la précision par sélection et le rappel événementiel.
Moyenner exactement les ex-æquo à la frontière Top-3 pour le Hit-Rate de
comparaison ; distinguer ce score du replay déterministe illustratif et de son
rappel par événement. Le plafond d'alertes s'applique chronologiquement avec
une alerte par pilote/segment d'arrêts connus, pas à 15 scores futurs triés.
Réutiliser le parseur Data Engineer pour les régimes à l'arrêt ; ces états
futurs restent des diagnostics, pas des caractéristiques. Ne pas revendiquer
un undercut ni une disponibilité live sans simulation complète des sorties des stands
et validation des heures de publication.
Streamlit est envisagé après le rendu.
