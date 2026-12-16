# Notes orales — PaceLab, version centrée sur la démarche

Support associé : [présentation « démarche »](presentation_demarche.pdf).
La [fiche Q&A](qa_soutenance.md) apporte les détails techniques ; ses
références aux annexes concernent la présentation détaillée d'origine.
La présentation prévoit **15 minutes**, réparties entre trois personnes.
Les durées sont des repères : une répétition chronométrée reste nécessaire.

| Intervention | Rôle | Slides | Temps visé |
|---|---|---:|---:|
| 1 | Data Engineer — Julian HOLIVE | 1 à 5 | 0:00–5:00 |
| 2 | Data Analyst — Yanis MZYENE | 6 à 9 | 5:00–10:00 |
| 3 | Data Scientist — Yacine Hamadouche | 10 à 14 | 10:00–15:00 |

---

## 1. Data Engineer — construire le jeu de données

### Slide 1 — Introduction (0:00–0:35)

Bonjour. PaceLab utilise les données publiques de Formule 1 pour étudier le
risque d'arrêt aux stands. Voici comment nous sommes passés des données
brutes à un modèle.

Nous avons réparti le travail en trois rôles : je vais présenter la collecte et
la préparation des données ; Yanis expliquera l'analyse ; Yacine
terminera par le modèle, son évaluation et les limites du projet.

### Slide 2 — Cadrage, architecture PySpark et choix de Parquet (0:35–1:30)

La question métier est précise : à la fin estimée `end_us` d'un tour $n$,
peut-on estimer la probabilité qu'un pilote s'arrête au tour $n+1$ ou $n+2$ ?
Notre table fixe un grain clair : une ligne correspond au triplet
`(session_key, driver_number, lap_number)`. La cible `pit_within_2_laps` vaut 1
si un arrêt horodaté après `end_us` survient en $n+1$ ou $n+2$, 0 uniquement si
les deux tours suivants sont complets sans arrêt, et reste `NaN` (censurée)
sinon — sans aucun filtre rétrospectif « tours propres ».

Côté architecture, la chaîne part des JSON bruts OpenF1 vers PySpark pour le
nettoyage et les jointures temporelles, puis écrit la table finale `pit_risk_v2`
(96 508 lignes, 35 colonnes) au format **Parquet** partitionné par `year` et
`session_key`. Nous avons retenu Parquet parce que c'est un format colonnaire
typé et compressé qui permet de relire rapidement les 22 variables utiles,
d'imposer un schéma strict et de garantir une écriture immuable
(`errorifexists`) accompagnée d'un fichier `_manifest.json`.

### Slide 3 — Ingestion OpenF1 : fiable, bornée et traçable (1:30–2:30)

Nous collectons le catalogue `sessions` (`Race`) puis six endpoints OpenF1 :
`laps`, `pit`, `weather`, `race_control`, `stints` et `intervals`, qui
représente à lui seul 2,09 millions de mesures. Pour respecter l'API, la
collecte Python utilise un verrou de fichier inter-processus `fcntl.flock` qui
espace chaque requête de 2,1 secondes, avec un backoff borné de 5, 10, 20 et
40 secondes sur les codes HTTP `429` et `5xx`.

Chaque réponse est écrite atomiquement via un fichier temporaire `.part` puis
`os.link` afin de ne jamais écraser l'existant, avec un fichier `.metadata.json`
conservant l'URL, la date UTC et le SHA-256 ; les `404` sont consignés dans
`unavailable.json`. Sur les saisons 2023 à 2026 (hors Sprint), nous validons
86 courses complètes à 86/86 sur `stints` et `intervals` : six courses du début
2023 sans données `pit` sont explicitement exclues plutôt que supposées sans
arrêt, ainsi que les courses annulées (`is_cancelled`) et la session `11731`.

### Slide 4 — Nettoyage et jointures temporelles PySpark (2:30–3:45)

PySpark nettoie et aligne chaque source en *event time* strict (`<= end_us`)
selon quatre règles :

1. **Temps et tours (`laps`, `pit`) :** les horodatages ISO sont convertis en
   microsecondes UTC (`end_us = start_us + round(lap_duration * 10^6)`), les
   doublons de clés sont rejetés et les tours à `lap_duration <= 0` sont marqués
   invalides (347 cas).
2. **Relais pneus (`stints`) :** `UNKNOWN` est normalisé à nul et tout âge
   négatif est rejeté ; la jointure prend uniquement `lap_start <= lap_number`,
   avec priorité au `stint_number` décroissant pour lever 31 ex-æquo sans jamais
   lire `lap_end`.
3. **Écarts en piste (`intervals`) :** `parse_interval_value` sépare les secondes
   des chaînes `+N LAP` (converties en `None` et `is_lapped = 1`), puis un
   *forward-fill* struct en $O(N \log N)$ sur `(event_us, stream_kind)` rattache
   le dernier écart connu à `interval_us <= end_us`.
4. **Drapeaux (`race_control`) :** un parseur unique `race_conditions` normalise
   l'ancien format `Flag/RED`, ignore les notes `RED FLAG INFRINGEMENT` (bug
   repéré à Monaco) et laisse l'état nul avant le premier message horodaté.

### Slide 5 — Les 22 features retenues, censure et contrôles (3:45–5:00)

Les 22 variables conservées pour le modèle se répartissent en quatre familles :
6 variables de **rythme et tour** (`lap_number`, `lap_duration`,
`is_pit_out_lap`, `feature_duration_delta_1/2`, `feature_elapsed_minutes`) pour
capter la dégradation ; 8 variables d'**historique, météo et drapeaux**
(`feature_laps_since_pit`, `observed_pit_count`, `circuit`, `rainfall`,
`track_temperature`, `weather_age_seconds`, `neutralized`, `yellow`) pour situer
la fenêtre d'arrêt ; 3 variables de **pneus** issues de `stints`
(`feature_compound`, `feature_tyre_age_at_start`, `feature_stint_tyre_age`) ; et
5 variables de **trafic** issues d'`intervals` (`feature_interval_ahead`,
`gap_to_leader`, `is_lapped`, `interval_delta_1`, `interval_age_seconds`, d'âge
médian 0,183 s).

Les 3 433 tours sans horizon complet sont censurés (`NaN`), jamais forcés à
zéro. L'ensemble est vérifié par 17 tests unitaires (`429`/`404`, `+N LAP`,
`race_control`) et des contrôles d'invariance future Spark sur données
synthétiques — en gardant à l'esprit que la causalité est validée en *event
time*, pas encore sur la latence réelle de publication en direct. Je passe la
parole à Yanis pour l'analyse descriptive.

---

## 2. Data Analyst — comprendre les données

### Slide 6 — Explorer avant de prédire (5:00–6:10)

Merci. Une fois la table construite, notre travail a consisté à comprendre ce
qu'elle contient avant de passer au modèle, comme l'illustrent ces deux vues
extraites de notre analyse.

À gauche, nous suivons la fréquence d'arrêt selon l'ancienneté du relais sur les
quatre saisons : le risque monte nettement entre 15 et 30 tours, puis devient
plus irrégulier sur les très longs relais où les observations sont moins
nombreuses. À droite, le classement par circuit en 2026 révèle plus de 2,5 fois
d'écart entre Monaco à 10,8 % et Shanghai autour de 4,1 % : le tracé change
profondément le rythme des arrêts.

Nous ne gardons pas uniquement les tours dits « propres ». Un tour sous voiture
de sécurité ou lié à un passage aux stands fait partie de la course et peut
contenir une situation pertinente pour notre question.

### Slide 7 — Un événement rare (6:10–7:25)

Une première observation structurelle est que l'événement recherché reste rare
et stable d'une saison à l'autre, comme le montre le graphique par année
(entre 5,9 % et 7,3 %, pour une moyenne de 6,37 % sur les tours observables).

Cela change la façon de juger un modèle. Imaginons une règle qui répond toujours
« pas d'arrêt ». Elle serait juste dans 93,6 % des cas simplement parce que la
plupart des tours ne précèdent pas un arrêt. Pourtant, elle ne repérerait aucun
arrêt et ne rendrait pas service pour trier les voitures à surveiller.

Nous avons donc besoin de mesures qui évaluent la capacité à classer les
situations à risque et à détecter des arrêts, pas seulement la proportion de
réponses correctes.

### Slide 8 — Les pneus et les écarts éclairent le contexte (7:25–8:40)

Nous avons ensuite croisé ces résultats avec les pneus et les écarts, illustrés
par ces deux graphiques du notebook.

À gauche, les courbes par gomme montrent que les pneus durs (4,0 % d'arrêts)
restent sous 10 % même en vieillissant, alors que les médiums (7,9 %) et les
tendres (8,0 %) dépassent 20 % sur les relais avancés. Cela justifiait d'ajouter
la gomme et l'âge du pneu à notre deuxième version du jeu.

À droite, la distribution de l'écart à la voiture devant montre que la moitié
des tours se jouent sous 2,1 secondes — en plein trafic ou zone DRS — tandis
que l'autre moitié se court en air plus libre. Ces écarts enrichissent le
contexte, sans suffire à simuler la sortie des stands.

Il faut rester prudent : nos comparaisons montrent des associations dans les
données observées. Elles ne prouvent pas qu'une gomme ou un écart, à eux seuls,
causent un arrêt ; la stratégie et les circonstances de course comptent aussi.

### Slide 9 — Transmettre au modèle (8:40–10:00)

À la fin de cette étape, nous transmettons au Data Scientist une cible rare
et stable autour de 6 %, des écarts nets entre circuits, et deux leviers de
contexte concrets : les gommes et le trafic devant.

Mais nous savons aussi ce qui reste invisible : les données publiques ne
donnent ni l'usure physique réelle des pneus ni les consignes internes des
équipes, et un incident ou une voiture de sécurité à venir reste imprévisible.

Ces angles morts nous aideront à interpréter les erreurs sans prétendre que le
modèle voit toute la stratégie d'une course. Yacine va maintenant expliquer
comment nous avons entraîné et comparé les modèles, puis ce que nous avons
retenu de leurs résultats.

---

## 3. Data Scientist — modéliser et évaluer

### Slide 10 — Apprendre à classer (10:00–11:00)

Merci. À partir du jeu préparé, notre objectif est de donner un score de risque
à chaque situation pour classer les pilotes à surveiller.

Nous avons comparé une régression logistique et des modèles basés sur des
arbres de décision, dont CatBoost. Pour savoir si leur complexité apporte
quelque chose, nous les avons aussi comparés à une règle simple : la fréquence
historique des arrêts selon le nombre de tours depuis le dernier arrêt.

Pour l'évaluer, nous rejouons la course et retenons à différents moments les
trois voitures aux scores les plus élevés, à partir de données déjà horodatées.
Ce classement rétrospectif n'est pas une recommandation de passage aux stands.

### Slide 11 — Séparer les périodes (11:00–12:05)

Pour éviter d'apprendre directement sur la période évaluée, nous avons séparé
les données par saison. Le modèle apprend d'abord sur 2023 et 2024. Nous
utilisons ensuite 2025 pour comparer les configurations, choisir le modèle
et régler ses seuils. Enfin, nous observons son comportement sur 2026, sans
réentraîner le classifieur historique sur cette année.

Cette séparation chronologique ressemble davantage à la situation réelle
qu'un mélange aléatoire de tous les tours : on apprend d'abord sur le passé,
puis on regarde une période ultérieure.

Il reste une limite : la saison 2026 avait déjà été examinée pendant le
projet. Elle ne constitue donc pas un test totalement indépendant et vierge.
Nous présentons les chiffres comme exploratoires, et non comme une garantie
pour les prochaines courses.

### Slide 12 — Comparer, puis enrichir (12:05–13:05)

Nous avons comparé huit variantes de ces modèles sur 2025. Pour choisir, nous
utilisons l'average precision : cette mesure récompense un modèle qui place les
situations réellement suivies d'un arrêt en haut du classement. Ce n'est pas
le pourcentage de bonnes réponses. Le modèle retenu est CatBoost, une méthode
qui combine des arbres de décision.

Le projet a aussi évolué en deux versions. La première utilisait notamment
l'historique des tours et des arrêts. Dans la seconde, nous avons ajouté les
données disponibles sur les pneus et sur les écarts.

Nous comparons les versions sur les mêmes données d'évaluation. Le modèle reste
entraîné sur 2023 et 2024 ; 2025 sert aux choix et aux réglages.

### Slide 13 — Ce que les essais nous apprennent (13:05–14:05)

Les essais donnent un résultat nuancé. Sur 2026, l'average precision de
CatBoost passe de 0,163 à 0,180 après l'ajout des pneus et des écarts, contre
0,097 pour la règle simple. C'est encourageant pour le classement, mais ces
valeurs ne représentent pas une proportion d'arrêts détectés.

Nous avons aussi testé une utilisation sous forme d'alertes. Le seuil est
choisi sur 2025, puis les alertes sont déclenchées chronologiquement, avec un
maximum de quinze par course et une seule alerte par pilote tant qu'aucun
nouvel arrêt n'a été observé. Dans cette expérience, la politique retenue ne
retrouve que 37 des 840 arrêts observables de 2026.

Notre politique testée ne suffit donc pas pour une alarme automatique fiable,
même si le classement s'améliore.

### Slide 14 — Conclusion (14:05–15:00)

Pour conclure, nous avons réalisé une chaîne complète : collecter des données
publiques, les préparer avec Spark, les explorer, construire un modèle et
évaluer son comportement ainsi que ses limites.

Le résultat actuel est un support d'analyse rétrospective, pas un outil
autonome de stratégie ni un service validé en direct. Pour aller plus loin,
il faudrait notamment évaluer le système sur des courses jamais examinées et
vérifier à quel moment OpenF1 publie réellement chaque information.

Ce projet nous a surtout montré qu'un modèle utile commence par une question
précise et par une attention aux données disponibles au bon moment. Merci de
votre attention, nous sommes prêts à répondre à vos questions.
