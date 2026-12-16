# Notes orales — Soutenance PaceLab (15 minutes, 3 × 5 minutes)

Ce script est aligné slide par slide sur [la présentation](presentation.pdf)
(14 slides principales + 2 annexes pour les questions), centrée à 100 % sur
l'anticipation du risque d'arrêt aux stands en Formule 1 (2023–2026) sur le
jeu enrichi `pit_risk_v2` (`stints` + `intervals` causaux). Le débit visé est
d'environ **120 mots par minute**, soit **550 à 650 mots par intervenant**.

| Bloc | Rôle | Intervenant | Slides | Minutage | Cible mots |
|---|---|---|---:|---|---:|
| 1 | Data Engineer | Julian HOLIVE | 1–5 | 0:00–5:00 | ~600 |
| 2 | Data Analyst | Yanis MZYENE | 6–9 | 5:00–10:00 | ~600 |
| 3 | Data Scientist | Yacine Hamadouche | 10–14 | 10:00–15:00 | ~600 |

---

## Bloc 1 — Data Engineer (`0:00–5:00`)

**Intervenant :** Julian HOLIVE · **Slides 1 à 5**

### Slide 1 — Titre et organisation (`0:00–0:25`)

Bonjour à toutes et à tous. Nous vous présentons PaceLab, un projet
d'ingénierie, d'analyse et de modélisation dédié au risque d'arrêt aux stands en
Formule 1 sur les données publiques OpenF1. Notre présentation dure 15 minutes en
trois interventions de 5 minutes : je couvre d'abord le Data Engineering sur
l'architecture, la causalité et l'enrichissement `stints`/`intervals`, Yanis
poursuivra en Data Analytics sur les gommes, les écarts et les
erreurs, puis Yacine conclura en Data Science sur la comparaison `v1 -> v2`,
la calibration et les politiques de surveillance.

### Slide 2 — Question métier et architecture (`0:25–1:30`)

La question métier est ciblée : à la fin estimée d'un tour $n$, quelle
probabilité qu'un pilote s'arrête aux stands au tour $n+1$ ou $n+2$, en
n'utilisant que l'information disponible avant la fin de ce tour $n$ ? Pour y
répondre, notre chaîne repose sur une ingestion Python atomique depuis OpenF1,
un traitement temporel PySpark produisant les tables Parquet `pit_risk_v1` puis
`pit_risk_v2`, et les notebooks d'analyse et de modélisation.

Nous assumons clairement ce qui reste hors périmètre : nous ne prédisons pas le
vainqueur, nous ne recommandons pas un arrêt optimal, nous ne revendiquons ni
simulation complète d'undercut ni outil live validé, et aucune interface
Streamlit n'est présentée aujourd'hui.

### Slide 3 — Couverture et provenance (`1:30–2:35`)

Voici les volumes vérifiés. Le jeu multi-saisons couvre 86 courses principales
de 2023 à 2026 : 16 en 2023, 24 en 2024, 24 en 2025 et 22 en 2026. Six courses
du début 2023 sont exclues explicitement faute de labels `pit`, plus une course
annulée. Nous exploitons six endpoints : `laps`, `pit`, `weather`,
`race_control`, `stints` et `intervals`, avec une couverture complète 86 sur 86
et plus de 2 millions d'enregistrements d'intervalles, donnant 96 508 tours
sources et 92 728 labels observables.

Côté traçabilité, l'ingestion respecte un verrou de débit de 2,1 secondes entre
requêtes avec réessais bornés, enregistre l'URL, la date UTC et le SHA-256 de
chaque réponse, et refuse d'écraser l'existant.

### Slide 4 — Causalité en *event time* et censure (`2:35–3:50`)

Le cœur du travail d'ingénierie porte sur la causalité temporelle et la
censure. Pour un tour source $n$, le label vaut 1 si un arrêt horodaté après
sa fin survient en $n+1$ ou $n+2$, et 0 uniquement si les deux tours suivants
sont complets et sans arrêt ; sinon l'horizon est censuré, jamais forcé à zéro
(3 433 cas censurés et 347 sources invalides). Aucun filtre « tours propres »
n'est appliqué.

Sur l'enrichissement `pit_risk_v2`, nous appliquons la même discipline stricte :
pour `stints`, nous joignons uniquement sur `lap_start <= lap_number` sans
jamais lire `lap_end` ni inventer de gomme ; pour `intervals`, un
*forward-fill* struct en $O(N \log N)$ ne rattache que le dernier écart connu
à `interval_us <= end_us` (médiane 0,18 s avant la fin du tour) et remet à nul
l'écart numérique lors d'un passage à un tour de retard (`+N LAP`).

### Slide 5 — Contrôles PySpark et parseur `race_control` (`3:50–5:00`)

Sur le plan qualité, nous avons fiabilisé le parseur `race_control` suite à un
bug observé à Monaco : des notes `RED FLAG INFRINGEMENT` déclenchaient une
fausse interruption. Désormais, seul `RED FLAG - RACE SUSPENDED` et le format
historique `Flag/RED` ouvrent un drapeau rouge, et l'état reste manquant avant
le premier message horodaté.

Le pipeline `pit_risk_v2` est vérifié par 17 tests unitaires (y compris les
retries 429/404 et le parseur d'écarts `+N LAP`) et par des contrôles Spark
sur données synthétiques : les arrêts, la météo, `stints` et `intervals` futurs
ne changent pas les variables du tour source testé. La causalité est vérifiée
en temps événementiel, pas en temps de publication ; je passe la parole à Yanis
pour la partie Data Analyst.

---

## Bloc 2 — Data Analyst (`5:00–10:00`)

**Intervenant :** Yanis MZYENE · **Slides 6 à 9**

### Slide 6 — 22 signaux causaux, trafic en piste et 3 angles morts (`5:00–6:15`)

Merci. Dans `pit_risk_v1`, nous n'avions que 14 variables sans gommes ni écarts.
Avec `pit_risk_v2`, nous montons à 22 signaux causaux : en plus du rythme récent,
de l'âge depuis le dernier arrêt et de la météo, le modèle voit désormais la
gomme déclarée (à 99,99 % non nulle), l'âge causal du train de pneus, l'écart à
la voiture devant, l'écart au leader, le statut doublé et la variation d'écart
sur le tour précédent. Le graphique de gauche montre la distribution de cet
écart devant : la médiane est à 2,08 secondes, 25 % des tours se jouent sous
0,85 seconde en zone DRS, tandis qu'un pic reste à 15 secondes ou plus en air libre.

Malgré cet enrichissement, trois angles morts structurels subsistent : nous
n'avons ni la dégradation physique ou température interne du pneu, ni une table
de tours nominaux ou la simulation complète de sortie des stands d'un
*undercut*, ni les neutralisations futures.

### Slide 7 — Rareté de la cible (6,37 %) et profil par gomme (`6:15–7:25`)

Sur les 92 728 tours observables, seulement 6,37 % sont positifs (3 078 arrêts
distincts), avec 93,6 % de négatifs et aucun filtre rétrospectif « tours
propres » qui fausserait l'évaluation en course.

L'apport métier de `stints` saute aux yeux sur les courbes du notebook
(0 à 42 tours, tranches d'au moins 30 observations) : sur l'ensemble 2023–2026,
un relais en `HARD` ne s'arrête que sur 4,03 % des tours (pic à 9,1 % à
24 tours), contre 7,90 % en `MEDIUM` et 7,97 % en `SOFT`, qui dépassent déjà
10 % dès 12–15 tours et montent vers 23–29 %. Sous pluie, la prévalence atteint
10,3 % en `INTERMEDIATE` et 43,2 % en `WET`. Séparer les gommes redonne donc
une vraie lisibilité mécanique aux fenêtres d'arrêt.

### Slide 8 — Asymétrie des contextes, gommes et drapeaux (`7:25–8:40`)

Regardons les diagnostics sur les 840 arrêts observables de 2026 au seuil F1
(`0,1863`). Le modèle repère 54,5 % des premiers arrêts observés (232/426)
contre seulement 15,2 % des arrêts suivants (63/414). Par composé, la différence
est tout aussi nette : 42,1 % détectés sur `MEDIUM` et 40,6 % sur `SOFT`,
contre seulement 19,6 % sur `HARD` (38/194) et 0 sur 26 en intermédiaires.

Par régime au moment de l'arrêt : 600 tombent sans neutralisation reconnue,
178 sous voiture de sécurité apparue *après* le tour source (112 manqués), 47
sous SC déjà connue et 15 sous drapeau rouge. Une voiture de sécurité déclenchée
après le tour $n$ reste par définition hors de portée causale.

### Slide 9 — Circuits extrêmes et origine des 2 238 fausses alertes (`8:40–10:00`)

Sur le classement 2026 à gauche, la fréquence d'arrêt varie de plus de 2,5 fois
selon le tracé, de 10,8 % à Monaco jusqu'à environ 4,1 % à Shanghai. Sans
surprise, les erreurs restent concentrées sur des circuits pièges comme Monaco
(292 fausses alertes, précision 7,0 %), Baku (245, 13,4 %) et Montréal (192,
11,5 %).

À droite, au seuil F1, l'ajout de `stints` et `intervals` fait baisser les
fausses alertes de 2 684 à 2 238 (-446). Mais leur structure reste révélatrice :
26,8 % précèdent un arrêt à $n+3$–$n+5$, tandis que 60,6 % ont un arrêt beaucoup
plus tard (à $n+6$ et plus) et 10,8 % n'ont aucun arrêt futur. Même si
l'objectif 30 % de précision passe cette fois sur 2026 (31,28 % de précision,
121/840 arrêts contre 75 en `v1`), l'objectif 50 % reste infaisable dès 2025. Je
passe la parole à Yacine pour le bilan Data Science comparatif `v1 -> v2`.

---

## Bloc 3 — Data Scientist (`10:00–15:00`)

**Intervenant :** Yacine Hamadouche · **Slides 10 à 14**

### Slide 10 — Protocole multi-saisons et gain `v1 -> v2` (`10:00–11:00`)

Merci. Nous gardons le même protocole chronologique : apprentissage
sur 42 755 sources de 2023–2024, sélection et réglages sur 25 264 sources de
2025, puis évaluation exploratoire sur 24 709 sources de 2026 (qui avait déjà
été examinée en amont du projet).

Parmi huit configurations testées, CatBoost (profondeur 5, taux 0,03, L2 5) gagne
sur 2025 à 0,1798 d'average precision. Sur tout 2026, l'ajout des gommes et des
écarts fait monter l'average precision de **0,163** (`v1`, 14 variables) à
**0,180** (`v2`, 22 variables), contre 0,097 pour l'âge du relais et 0,066 pour
la constante.

### Slide 11 — Apport historique et biais de circuit (`11:00–12:00`)

Sur les mêmes 11 dernières courses de 2026 (12 475 sources), le modèle
historique 2023–2024 atteint **0,189** d'average precision en `v2`
(contre 0,158 en `v1`) et devance un CatBoost identique entraîné sur le début
de 2026 seul à **0,112** : soit **+0,077 d'écart**, avec un intervalle
bootstrap 95 % positif de 0,042 à 0,107, tout en réduisant les fausses alertes
de 2 328 à 1 202.

Mais notre prudence scientifique reste identique : l'historique avait déjà vu
10 de ces 11 circuits en 2023–2024 (seul Madring est neuf), contre 0 sur 11
pour le modèle 2026 seul. Le gain reflète à la fois le volume d'entraînement et
la mémorisation des tracés.

### Slide 12 — Calibration Platt et Top-3 causal (`12:00–13:05`)

Côté probabilités et classement, `v2` progresse sur les deux tableaux. La
calibration Platt apprise sur 2025 corrige la surconfiance brute et améliore
le Brier 2026 à **0,0582** (contre 0,0587 en `v1` et 0,0604 pour l'âge, gain
+0,0022 avec IC 95 % positif `[0,0004 ; 0,0037]`), même si l'ECE uniforme de
l'âge seul reste plus faible.

En classement Top-3 causal à chaque checkpoint commun ($\le 180$ s, ex-æquo
moyennés exactement, sans créditer un arrêt déjà passé), CatBoost `v2` atteint
**66,4 %** de Hit-Rate sur les 556 checkpoints positifs (avec 0 ex-æquo à la
frontière), contre **63,0 %** en `v1`, **54,8 %** pour l'âge du relais (**+11,6
points**, IC `[+6,1 ; +17,8]`) et 47,4 % pour `circuit × âge`. En replay
déterministe, il trouve 338/840 arrêts (40,2 %) avec 13,5 % de coups justes par
sélection.

### Slide 13 — Verdict sous budget réaliste : les alertes échouent encore (`13:05–14:10`)

Le point critique de notre étude est ici : même avec les gommes et les écarts
devant dans `v2`, transformer ce score en alarme automatique échoue dès qu'on
teste un budget de 15 alertes par Grand Prix.

Sous plafond strict de 15 alertes/GP (seuil 0,253), le modèle `v2` résout
l'épuisement absurde des tours 1 à 3 à Melbourne et monte en précision de
9,4 % à **15,5 %**, mais son rappel événementiel plafonne à **4,4 %** (37
arrêts sur 840). En budget moyen non plafonné (seuil 0,196 ; âge seul
infaisable dès 2025), il passe seulement à **6,5 %** (55/840, précision
13,9 %), avec 17,95 alertes par course et 16 courses sur 22 dépassant 15 alertes.
Le blocage est donc
structurel, pas seulement un manque de colonnes publiques.

### Slide 14 — Conclusion et suite crédible (`14:10–15:00`)

En conclusion, PaceLab prouve deux résultats majeurs sur 86 Grands Prix et
92 728 tours : d'un côté, un pipeline causal reproductible dont l'enrichissement
`stints` + `intervals` améliore réellement l'AP (`0,163 -> 0,180`), la
calibration et le Top-3 causal (`66,4 %`, +11,6 pts sur l'âge) ; de l'autre, la
démonstration chiffrée qu'une alarme binaire automatique à budget réaliste reste
non viable (`4,4 % à 6,5 %` de rappel) face aux stratégies privées d'écurie et
aux neutralisations imprévisibles.

Pour passer en condition réelle sur un muret, il faudrait encore une table
sourcée des distances nominales, une simulation des écarts à la sortie des
stands et la validation des latences temps réel d'OpenF1. Oui à un outil
d'aide au tri pour l'ingénieur ; non à une alerte automatique autonome. Merci
pour votre attention, nous sommes prêts pour vos questions.
