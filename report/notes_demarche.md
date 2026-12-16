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

Notre question : à la fin estimée d'un tour, peut-on estimer le risque d'arrêt
dans les deux tours suivants ? Si l'horizon manque, la réponse reste inconnue,
jamais négative.

Les données brutes passent par PySpark, qui nettoie et joint les sources. Le
résultat est une table de 96 508 lignes et 35 colonnes, stockée en Parquet.
Parquet est un format de stockage de tableaux, comme CSV, mais pensé pour
l'analyse : il range les données par colonne, garde leurs types et les
compresse. Nous l'avons choisi car Spark peut lire seulement les colonnes
utiles ; le partitionnement par année et course facilite aussi les lectures
ciblées. Notre pipeline vérifie le schéma et empêche d'écraser les résultats.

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

**Fil conducteur :** apprendre sur le passé → comparer à des règles simples →
enrichir les données → tester le classement → vérifier les limites des alertes
→ conclure.

### Slide 10 — Modèles comparés et protocole chronologique (10:00–11:00)

**Repère :** frise chronologique → modèles → règle simple → critère de choix.

- **Transition :** merci Yanis. Mon rôle : construire un score du risque
  d'arrêt dans les deux prochains tours.
- **Frise :** entraînement sur 2023–2024 ; choix du modèle et réglage des seuils
  sur 2025 ; évaluation sur 2026 sans réentraîner. Comme 2026 avait déjà été
  examinée, cette évaluation reste exploratoire.
- **Comparaison :** plusieurs modèles, dont CatBoost, face à une règle simple :
  fréquence historique d'arrêt selon les tours depuis le dernier arrêt,
  regroupés par tranches de trois.
- **Choix :** l'average precision récompense un classement qui place les
  situations suivies d'un arrêt en haut de liste. CatBoost est retenu sur 2025.
  Voyons l'effet de l'ajout de données.

### Slide 11 — Apport mesuré des pneus et écarts `v1 -> v2` (11:00–12:00)

**Repère :** deux versions → barres à gauche → fausses alertes à droite.

- **Deux versions :** 14 variables au départ, puis 22 avec notamment les pneus
  et les écarts. Comparaison sur les mêmes situations de 2026.
- **À gauche :** l'average precision passe de **0,163 à 0,180**, contre
  **0,097** pour la règle simple. Le classement s'améliore dans cet essai ;
  ces chiffres ne sont pas des pourcentages d'arrêts détectés.
- **À droite :** avec un seuil choisi sur 2025, les fausses alertes passent de
  **2 684 à 2 238**. Elles restent nombreuses : le score serait-il plus utile
  pour trier les voitures que pour déclencher une alerte ?

### Slide 12 — Un score utile pour trier la grille : Top-3 causal (12:00–13:05)

**Repère :** principe du Top-3 → lecture du graphique → calibration.

- **Principe :** rejouer les courses après coup et, à différents moments,
  retenir les trois voitures aux scores les plus élevés, avec uniquement des
  tours déjà terminés à cet instant.
- **Résultat :** lorsqu'au moins une candidate a un arrêt futur observable,
  le Top-3 de CatBoost en contient au moins une dans **66,4 %** des cas, contre
  **54,8 %** pour la règle simple. Les ex-æquo à la frontière sont moyennés.
  Ce n'est pas le pourcentage de tous les arrêts retrouvés.
- **Calibration :** Platt ajuste les probabilités sur 2025 sans modifier leur
  ordre. Reste à voir si l'on peut en faire des alertes.

### Slide 13 — L'alerte automatique sous budget échoue (13:05–14:05)

**Repère :** sans budget → budget moyen → plafond strict → verdict.

- **Sans budget :** le seuil choisi sur 2025 retrouve **295 arrêts sur 840**
  en 2026, mais produit **2 238 fausses alertes**.
- **Budget moyen :** seuil réglé sur 2025 pour 15 alertes par course en moyenne ;
  **55 arrêts retrouvés** en 2026. Sans plafond strict, **16 courses sur 22**
  dépassent 15 alertes.
- **Plafond strict :** maximum 15 alertes par course, chronologiquement, et une
  seule par pilote tant qu'aucun nouvel arrêt n'a été observé : **37 arrêts
  retrouvés sur 840**.
- **Verdict :** cette politique ne suffit pas pour une alarme automatique
  fiable, même si le score aide à classer.

### Slide 14 — Bilan et perspectives (14:05–15:00)

**Repère :** ce qu'on a construit → ce qu'on a appris → ce qu'il reste à faire.

- **Bilan :** pipeline respectant l'ordre des événements, analyse des données,
  puis comparaison de modèles. Les pneus et les écarts améliorent le tri,
  mais les alertes restent trop peu fiables.
- **Suite :** tester sur des courses inédites, vérifier les heures de
  publication et compléter les informations pour simuler une sortie des
  stands. Ce n'est ni un outil validé en direct ni une preuve d'undercut.
- **Conclusion :** PaceLab est une première étude pour prioriser les voitures
  à surveiller, pas un système qui décide quand s'arrêter. Merci pour votre
  attention.

### Si le jury demande (anti-sèche)

- **Concrètement, comment les baselines sont-elles ajustées ?**
  - *Constante :* même probabilité partout, égale à la proportion d'arrêts observés dans les labels d'entraînement 2023–2024.
  - *Âge (`pit_hazard`) :* regrouper les exemples par tranches `0–2`, `3–5`, etc. de tours depuis le dernier arrêt. Pour chaque tranche, calculer la proportion de labels positifs, puis la lisser vers la proportion globale d'entraînement : `(positifs de la tranche + 20 × proportion globale) / (nombre d'exemples + 20)`. Les 20 représentent un a priori équivalent à 20 exemples ; si une tranche manque, utiliser la proportion globale.
  - *Circuit × âge :* même calcul par couple circuit/tranche ; si ce couple n'existe pas dans l'entraînement, revenir à la baseline âge.
  - Les taux sont appris sur 2023–2024, jamais sur 2026. Les seuils binaires sont choisis sur 2025 selon la mesure visée ; le Top-3 trie les scores sans seuil.
- **Optimisation d'hyperparamètres (`RandomizedSearchCV` ?) :** Non — pas de k-fold aléatoire qui mélangerait passé et futur. Grille manuelle volontairement bornée de **8 configs** (`LogReg` C=0,1/1,0 ; `HGB` leaves=7/15 ; `CatBoost` depth=3/5 × lr=0,03/0,08, 200 arbres, L2=5) sur split chronologique strict.
- **Platt & score de Brier (à quoi ça sert / pourquoi le graphique sautait ?) :**
  - *Brier* = erreur quadratique moyenne entre proba prédite et réalité $0/1$ (plus bas = mieux).
  - *Platt* = régression logistique 1D apprise sur 2025 pour caler les probas sans changer l'ordre du Top-3.
  - *Effet réel :* 99 % des tours sont entre `0` et `0,3` (au-dessus de `0,5`, seulement 3 tours sur 24 709) ; gain modeste face au brut (`0,0588 → 0,0582`, IC 95 % inclut 0), mais bat significativement l'âge seul (`0,0604`, gain `+0,0022`).
- **Biais de circuit sur la fin 2026 :** Sur les 11 derniers GP (`12 475` obs.), le modèle historique 2023–2024 obtient `0,189` AP vs `0,112` pour un modèle début-2026 seul — mais il a déjà vu **10/11 circuits** (seul Madring est neuf) contre **0/11** pour le modèle local.
- **Ce que `v2` corrige quand même sous budget dur :** À Melbourne, `v1` épuisait ses 15 alertes dès les tours 1–3 ; `v2` déclenche 7 alertes pertinentes sur les tours 10–33 (`15,6 %` précision vs `9,4 %` en `v1`).
