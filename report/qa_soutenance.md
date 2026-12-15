# Fiche Q&A — Soutenance PaceLab (`pit_risk_v2`)

Réponses courtes et factuelles aux questions probables du jury sur l'étude du
risque d'arrêt aux stands (2023–2026) enrichie avec `stints` et `intervals`
(`pit_risk_v2`). Chaque question indique le rôle qui répond en premier (`DE` Data
Engineer, `DA` Data Analyst, `DS` Data Scientist). Les annexes A et B des slides
servent d'appui visuel.

---

### 1. Qu'apporte concrètement l'ajout de `stints` et `intervals` entre `v1` et `v2` ? (`DS` / `DE`)

- Sur les mêmes **86 courses** et **92 728 observations**, passer de `pit_risk_v1`
  (14 variables) à `pit_risk_v2` (22 variables) améliore nettement le classement
  et la précision relative :
  - **AP 2026 :** `0,1631 -> 0,1801` (`+10,4 %`), et `0,1584 -> 0,1890` sur les
    11 dernières courses (`+0,0771` face au modèle 2026 seul).
  - **Top-3 causal :** `62,98 % -> 66,37 %` (**+11,60 pts** contre l'âge seul,
    avec **0 ex-æquo** à la frontière sur les 556 checkpoints positifs).
  - **Seuil F1 / Objectif 30 % :** les fausses alertes F1 chutent de `2 684` à
    **`2 238`** (`-446`), et l'objectif 30 % tient désormais sur 2026 (`31,28 %`
    de précision, `121/840` arrêts contre `75/840` en `v1`).
  - **Budget dur 15/GP :** précision `9,39 % -> 15,55 %` et fin de
    l'épuisement dès les tours 1–3 à Melbourne, mais rappel toujours bloqué à
    **`37/840 (4,40 %)`** (`55/840 = 6,55 %` en budget moyen non plafonné).
- Cela prouve que les gommes et les écarts devant aident le **tri**, mais ne
  lèvent pas le plafond d'une alarme binaire autonome.

### 2. Comment garantissez-vous qu'aucune fuite future ne vient de `stints` ou `intervals` ? (`DE`)

- **`stints` :** OpenF1 stocke `lap_start` et `lap_end` (borne de fin de
  relais connue seulement *après* l'arrêt). Notre code **exclut totalement
  `lap_end`** et joint uniquement sur `lap_start <= lap_number` pour calculer
  la gomme (`feature_compound`) et l'âge pneu causal (`feature_stint_tyre_age`).
- **`intervals` :** un *forward-fill* struct en $O(N \log N)$ garantit
  `interval_us <= end_us` (âge positif $\ge 0$ partout : min `0,0 s`, médiane
  `0,183 s`), et `parse_interval_value` sépare proprement les chaînes `+N LAP`
  (reset atomique à `None` + `feature_is_lapped = 1`).
- `check_pit_risk_features` vérifie sur données Spark synthétiques que modifier
  les arrêts futurs, la météo future, ajouter un relais à `lap_start > n` ou
  ajouter un intervalle à `interval_us > end_us` ne change strictement aucune
  colonne `feature_*`.

### 3. Pourquoi ne pas appliquer de filtre « tours propres » ici ? (`DA` / `DE`)

- Un filtre qui exclut les tours d'arrêt, de neutralisation ou les écarts
  anormaux sur le tour cible $n+1$ utilise une information future absente au
  moment de prédire à la fin du tour $n$.
- Pour anticiper un arrêt aux stands, ces situations perturbées font justement
  partie du problème. Nous conservons donc toutes les sources valides
  (`92 728` observables sur `96 508` sources), tout en censurant les horizons
  incomplets.

### 4. Quelle est la différence entre *event time* et temps de publication OpenF1 ? (`DE` / `DS`)

- L'*event time* est l'horodatage de l'événement dans la course (`end_us` d'un
  tour, `interval_us`, `target_pit_us`).
- Le temps de publication est l'instant réel où l'API OpenF1 diffuse la donnée
  en direct (`stints` n'a d'ailleurs pas de champ timestamp dans OpenF1).
- Comme ces latences live ne sont pas validées, PaceLab revendique une
  **surveillance post-course** en *event time*, pas un outil temps réel validé.

### 5. Pourquoi censurer les horizons incomplets au lieu de les mettre à 0 ? (`DE`)

- En fin de course ou avant un abandon, le pilote n'a pas deux tours suivants
  complets. Mettre `pit_within_2_laps = 0` fabriquerait de faux négatifs
  systématiques en fin de relais.
- Nous exigeons deux tours consécutifs et terminés sans arrêt pour étiqueter 0,
  et un arrêt horodaté après `end_us` à $n+1$ ou $n+2$ pour étiqueter 1 ; sinon
  l'horizon est censuré (`NaN`).
- **Important :** lors du replay causal (Top-3 et budgets), les sources
  censurées restent candidates et consomment du budget si sélectionnées
  (`unknown`, jamais fausses alertes).

### 6. Pourquoi 2026 n'est-il pas un vrai jeu de test indépendant ? (`DS`)

- La saison 2026 avait déjà été explorée en amont du projet, et la validation
  2025 a été réutilisée adaptativement (sélection parmi 8 configurations, Platt,
  seuils à précision cible et à budget).
- Nos résultats 2026 restent donc **exploratoires**, même si aucun paramètre du
  modèle ni aucun seuil n'a été ajusté sur 2026.
- Les intervalles bootstrap appariés par course (500 tirages, graine 42)
  mesurent la variabilité inter-courses sur cet échantillon ; ils ne
  transforment pas une saison déjà examinée en test indépendant vierge.

### 7. Que signifie exactement le Hit-Rate Top-3 de 66,37 % ? (`DS`)

- À chaque checkpoint commun (première fin de tour source valide), on classe
  les dernières sources déjà terminées des pilotes (âge $\le 180$ s) ; un arrêt
  déjà passé au checkpoint ne reçoit aucun crédit.
- **66,37 %** (contre `54,77 %` pour la baseline âge, **`+11,60 pts`** IC 95 %
  `[6,06 ; 17,84]`, et `62,98 %` en `v1`) est le **Hit-Rate conditionnel** sur
  les **556 checkpoints sur 1 331** contenant au moins un positif futur
  observable, en moyennant exactement les ex-æquo à la frontière (`453/556` pour
  l'âge, **`0/556`** pour CatBoost `v2`).
- Il ne signifie **ni** « 66 % de précision » (`13,54 %` de hits moyens par
  sélection), **ni** « 66 % de tous les arrêts détectés » (replay déterministe :
  `338/840 = 40,24 %` avec `96` inconnues).

### 8. La calibration Platt améliore-t-elle les décisions d'alerte ? (`DS`)

- Platt (apprise sur le logit 2025 seul, pente `1,0127`, ordonnée `-0,2357`)
  améliore le Brier 2026 à **`0,058232`** contre `0,060426` pour la baseline âge
  (gain `+0,002194`, IC 95 % `[0,000407 ; 0,003676]`) et le log-loss à `0,224740`.
- L'âge seul garde un meilleur ECE uniforme (`0,000476` vs `0,010506`), et le
  gain de Platt par rapport au score brut (`+0,000577`) inclut zéro en bootstrap
  (`[-0,000158 ; 0,001205]`).
- Surtout, une calibration monotone conserve strictement l'ordre des scores et
  ne répare pas la faible précision sous contrainte de budget.

### 9. Pourquoi les politiques d'alerte à budget (dur et moyen) échouent-elles encore en `v2` ? (`DA` / `DS`)

- **Budget dur (≤ 15/course) :** grâce à `stints` et `intervals`, le seuil
  choisi sur 2025 passe de `0,0366` (`v1`) à **`0,2529`** (`v2`) : Melbourne ne
  brûle plus ses alertes dès les tours 1–3 (`7` alertes tours 10–33, `2` justes)
  et la précision monte à `15,55 %`, mais le rappel reste à **`37/840 (4,40 %)`**.
- **Budget moyen (≤ 15/course sur 2025 sans plafond) :** le seuil `0,1956`
  (`0,1587` Platt) obtient **`55/840 (6,55 %)`** sans plafond (`17,95`/course,
  `16/22 > 15`, précision `13,92 %`) et **`47/840 (5,60 %)`** avec plafond
  15/course (précision `15,16 %`). Plus de 93 % des arrêts sont encore manqués.

### 10. L'apport des saisons 2023–2024 vient-il uniquement du volume de données ? (`DA` / `DS`)

- Non : sur les 11 dernières courses 2026 (`12 475` sources), le modèle
  historique `v2` bat le modèle entraîné sur le début de 2026 seul (AP `0,1890`
  contre `0,1119`, écart `+0,0771` `[0,0416 ; 0,1070]`).
- Cependant, l'historique avait déjà vu **10 des 11 circuits** (sauf Madring),
  contre **0 sur 11** pour le modèle local. L'écart confond donc volume,
  diversité et connaissance des tracés.

### 11. Quelles limites physiques restent malgré `stints` et `intervals` ? (`DA`)

- Pas de température interne ni d'usure physique mesurée du pneu
  (`track_temperature` est la température de piste) ; on observe uniquement le
  composé déclaré et son âge en tours.
- Pas de masse de carburant, pas de simulation complète de la fenêtre de sortie
  des stands (pour prouver un *undercut*), et absence de table sourcée des
  tours nominaux par Grand Prix.
- Neutralisations futures (178 SC/VSC apparues après le tour source en 2026)
  imprévisibles en causal au moment du tour $n$.

### 12. Pourquoi Spark et pourquoi pas de démo Streamlit aujourd'hui ? (`DE` / `DS`)

- **PySpark :** contrainte du projet de cours, utilisée pour valider schémas,
  horodatages et jointures temporelles (dont le forward-fill $O(N \log N)$ sur
  2,09 millions d'intervalles) sur 86 courses et produire `pit_risk_v2`.
- **Pas de démo UI aujourd'hui :** Streamlit est différé après la soutenance :
  on ne déploie pas une interface d'alerte automatique tant que la politique sous
  budget plafonne sous 7 % de rappel.
