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

### Slide 10 — Modèles comparés et protocole chronologique (10:00–11:00)

- Enchaîner depuis Yanis : transformer les 22 signaux causaux de `pit_risk_v2` en un score de risque.
- Expliquer le découpage chronologique strict sans mélange aléatoire : entraîner sur le passé, choisir/régler sur l'année suivante, évaluer après sans réentraîner.
  *(Repères : train 2023–2024 = 42 755 obs. ; validation/seuils 2025 = 25 264 obs. ; évaluation 2026 = 24 709 obs., 840 arrêts observables)*
- Présenter les modèles comparés et la métrique de sélection : *Average Precision* plutôt que l'accuracy à cause de la rareté.
  *(8 configs testées sur 2025 : LogReg, HistGradientBoosting, CatBoost vs baseline âge du relais ; cible positive = 6,37 %)*
- Rappeler la limite méthodologique : 2026 avait déjà été regardée dans le projet $\rightarrow$ résultats exploratoires, pas un test vierge.

### Slide 11 — Apport mesuré des pneus et écarts `v1 -> v2` (11:00–12:00)

- Annoncer le modèle retenu sur 2025 : CatBoost.
  *(CatBoost : 200 arbres, profondeur 5, learning rate 0,03, L2 = 5)*
- Comparer `v1` (14 variables) et `v2` (22 variables : ajout `stints` + `intervals`) à protocole strictement identique.
  *(AP 2026 : 0,163 → 0,180 soit +10,4 % relatifs, vs 0,097 âge seul et 0,066 constante)*
- Montrer l'effet concret sur les fausses alertes au seuil F1 réglé sur 2025.
  *(Seuil F1 = 0,1863 ; fausses alertes : 2 684 → 2 238, soit -446 ; précision 17,4 % → 18,5 %)*

### Slide 12 — Un score utile pour trier la grille : Top-3 causal (12:00–13:05)

- Recadrer le cas d'usage : non pas décider d'un arrêt, mais trier à chaque tour les 3 voitures les plus à risque (replay en *event time* sur les tours déjà terminés).
- Donner le résultat Top-3 face aux baselines et l'apport `v1 -> v2`.
  *(Hit-Rate sur 556 checkpoints avec positif futur : 66,4 % en v2 vs 63,0 % en v1, 54,8 % âge seul et 47,4 % âge × circuit ; 0 ex-æquo frontière pour CatBoost vs 453 pour l'âge)*
- Souligner l'écart et la couverture en replay déterministe.
  *(Gain : +11,6 pts vs âge, IC 95 % [+6,1 ; +17,8] ; 338 / 840 arrêts = 40,2 % vus dans le Top-3)*
- Mentionner brièvement la calibration Platt apprise sur 2025 : léger réalignement des probabilités sans changer l'ordre du tri.
  *(Brier 2026 : 0,0582 Platt vs 0,0604 âge, gain bootstrap +0,0022)*

### Slide 13 — L'alerte automatique sous budget échoue (13:05–14:05)

- Poser le contraste : bon pour trier, mais insuffisant en alarme binaire autonome dès qu'on impose un budget réaliste (max 15 alertes/course, 1 par pilote/segment).
- Lire la chute du rappel entre le seuil F1 libre et les deux règles sous budget.
  *(Seuil F1 libre : 35,1 % rappel = 295/840 mais 2 238 fausses alertes ; budget moyen ≤ 15/GP sans cap : 6,5 % = 55/840 et 16/22 GP > 15 ; plafond strict 15/GP seuil 0,253 : 4,4 % = 37/840, précision 15,6 %)*
- Préciser que l'objectif 50 % de précision est irréalisable dès 2025, et conclure sur le plafond structurel.
  *(Max précision 2025 avec ≥ 100 alertes = 37,3 % ; manque consignes d'équipe et SC/VSC futures → 93 % à 96 % d'arrêts manqués sous budget)*

### Slide 14 — Bilan et perspectives (14:05–15:00)

- Résumer les 3 acquis prouvés (pipeline causal PySpark, gain réel au tri `v1 -> v2`, lucidité sur l'échec des alertes).
  *(86 GP, 92 728 obs., AP 0,180, Top-3 66,4 %, alertes sous budget 4,4 %–6,5 %)*
- Lister les 3 prérequis avant tout usage sur le muret ou en direct.
  *(Courses inédites pour test vierge ; table de tours nominaux + simulation trafic sortie des stands / undercut ; validation latences OpenF1)*
- Conclure sur la phrase verdict et ouvrir les questions.

### Si le jury demande (anti-sèche)

- **Optimisation d'hyperparamètres (`RandomizedSearchCV` ?) :** Non — pas de k-fold aléatoire qui mélangerait passé et futur. Grille manuelle volontairement bornée de **8 configs** (`LogReg` C=0,1/1,0 ; `HGB` leaves=7/15 ; `CatBoost` depth=3/5 × lr=0,03/0,08, 200 arbres, L2=5) sur split chronologique strict.
- **Platt & score de Brier (à quoi ça sert / pourquoi le graphique sautait ?) :**
  - *Brier* = erreur quadratique moyenne entre proba prédite et réalité $0/1$ (plus bas = mieux).
  - *Platt* = régression logistique 1D apprise sur 2025 pour caler les probas sans changer l'ordre du Top-3.
  - *Effet réel :* 99 % des tours sont entre `0` et `0,3` (au-dessus de `0,5`, seulement 3 tours sur 24 709) ; gain modeste face au brut (`0,0588 → 0,0582`, IC 95 % inclut 0), mais bat significativement l'âge seul (`0,0604`, gain `+0,0022`).
- **Biais de circuit sur la fin 2026 :** Sur les 11 derniers GP (`12 475` obs.), le modèle historique 2023–2024 obtient `0,189` AP vs `0,112` pour un modèle début-2026 seul — mais il a déjà vu **10/11 circuits** (seul Madring est neuf) contre **0/11** pour le modèle local.
- **Ce que `v2` corrige quand même sous budget dur :** À Melbourne, `v1` épuisait ses 15 alertes dès les tours 1–3 ; `v2` déclenche 7 alertes pertinentes sur les tours 10–33 (`15,6 %` précision vs `9,4 %` en `v1`).
