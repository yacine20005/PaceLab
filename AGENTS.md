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
séparés des notebooks ; Rune reste une application Rust indépendante.
