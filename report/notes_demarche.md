# Notes orales — PaceLab, version centrée sur la démarche

Support associé : [présentation « démarche »](presentation_demarche.pdf).
La [fiche Q&A](qa_soutenance.md) apporte les détails techniques ; ses
références aux annexes concernent la présentation détaillée d'origine.
La présentation prévoit **15 minutes**, réparties entre trois personnes.
Les durées sont des repères : une répétition chronométrée reste nécessaire.
Les noms des deux collègues seront ajoutés ultérieurement.

| Intervention | Rôle | Slides | Temps visé |
|---|---|---:|---:|
| 1 | Data Engineer — collègue 1 | 1 à 5 | 0:00–5:00 |
| 2 | Data Analyst — collègue 2 | 6 à 9 | 5:00–10:00 |
| 3 | Data Scientist — Yacine Hamadouche | 10 à 14 | 10:00–15:00 |

---

## 1. Data Engineer — construire le jeu de données

### Slide 1 — Introduction (0:00–0:35)

Bonjour. PaceLab utilise les données publiques de Formule 1 pour étudier le
risque d'arrêt aux stands. Voici comment nous sommes passés des données
brutes à un modèle.

Nous avons réparti le travail en trois rôles : je vais présenter la collecte et
la préparation des données ; mon collègue expliquera l'analyse ; Yacine
terminera par le modèle, son évaluation et les limites du projet.

### Slide 2 — Notre point de départ (0:35–1:25)

La question que nous nous sommes posée est simple : à la fin d'un tour, peut-on
estimer si un pilote va s'arrêter dans les deux tours suivants ?

Nous cherchons à repérer les situations qui précèdent un arrêt observé, pas à
recommander à une écurie quand s'arrêter. Pour cela, nous devons réunir,
préparer et analyser les données avant de construire le modèle.

### Slide 3 — Rassembler les données (1:25–2:25)

Notre source est OpenF1, une API publique qui fournit plusieurs catégories de
données de course. Nous avons collecté les tours et les arrêts, mais aussi la
météo, les messages de direction de course, les relais de pneus et les écarts
entre voitures.

Nous avons retenu 86 Grands Prix entre 2023 et 2026. Six courses du début 2023
sont exclues faute de données d'arrêt, plutôt que considérées sans arrêt. Les
courses annulées et les sessions incohérentes sont également écartées.

La collecte Python enregistre les réponses JSON et espace les requêtes de
2,1 secondes. Elle prévoit des réessais bornés en cas d'erreur temporaire.
Pour les nouvelles réponses, elle conserve aussi l'adresse, la date de collecte
et une empreinte permettant de vérifier le contenu.

### Slide 4 — Transformer les données (2:25–3:35)

Les différentes sources ne sont pas directement prêtes pour le modèle.
Certaines sont organisées par tour, d'autres par événement ou par mesure
horodatée. Nous les avons donc nettoyées et rapprochées avec PySpark, qui fait
partie des technologies attendues dans le projet.

Le résultat est une table où chaque ligne correspond à un pilote à un tour.
Les jointures rapprochent les sources par course, pilote et temps : nous
rassemblons par exemple la durée du tour, la gomme et son âge, l'écart devant,
la météo et les drapeaux reconnus.

Nous ajoutons ensuite la réponse à apprendre. Elle vaut « oui » si un arrêt est
observé après la fin du tour source et dans les deux tours suivants. Elle vaut
« non » si ces deux tours ont bien été terminés sans arrêt. Nous conservons
aussi les tours liés aux stands ou aux neutralisations : ils font partie des
situations que nous souhaitons étudier. La table finale est stockée en format
Parquet : elle contient 22 variables de contexte et 92 728 tours dont la
réponse est observable.

### Slide 5 — Éviter les informations futures (3:35–5:00)

Le principal piège serait de donner au modèle une information qu'il ne
pourrait pas connaître au moment où il fait sa prédiction. Par exemple, la fin
d'un relais de pneus n'est connue qu'après coup : nous ne l'utilisons donc pas
comme variable. Pour les écarts et la météo, nous retenons les mesures dont
l'horodatage ne dépasse pas la fin estimée du tour.

Autre cas important : si un des deux tours suivants manque ou n'est pas
terminé, et qu'aucun arrêt n'a été constaté, nous ne pouvons pas répondre
« non ». Nous marquons cette situation comme inconnue.

Nous avons écrit 17 tests unitaires et des contrôles Spark sur des exemples
synthétiques, notamment pour vérifier que certains événements futurs ne
changent pas les variables du tour étudié. Cela vérifie l'ordre des événements,
mais pas le délai réel de publication par OpenF1. Je passe maintenant la parole
au Data Analyst, qui va expliquer ce que nous avons appris en explorant ce jeu.

---

## 2. Data Analyst — comprendre les données

### Slide 6 — Explorer avant de prédire (5:00–6:10)

Merci. Une fois la table construite, notre travail a consisté à comprendre ce
qu'elle contient avant de passer au modèle.

Nous avons d'abord vérifié la couverture : le nombre de courses et de tours
par saison, les données manquantes et la part de situations dont la réponse
est observable. Cela permet de savoir sur quoi portent réellement les
résultats et d'éviter de traiter les absences comme des observations.

Nous avons ensuite regardé la fréquence des arrêts dans différents contextes :
selon la gomme, l'âge des pneus, les circuits et les conditions de course.
Cette étape sert à repérer des tendances, mais aussi à identifier les
différences entre courses que le modèle devra gérer.

Nous ne gardons pas uniquement les tours dits « propres ». Un tour sous voiture
de sécurité ou lié à un passage aux stands fait partie de la course et peut
contenir une situation pertinente pour notre question.

### Slide 7 — Un événement rare (6:10–7:25)

Une première observation est que l'événement recherché reste rare. Sur les
tours pour lesquels la réponse est observable, environ 6,37 % sont suivis
d'un arrêt dans les deux tours.

Cela change la façon de juger un modèle. Imaginons une règle qui répond toujours
« pas d'arrêt ». Elle serait souvent correcte simplement parce que la plupart
des tours ne précèdent pas un arrêt. Pourtant, elle ne repérerait aucun arrêt
et ne rendrait pas service à quelqu'un qui cherche des voitures à surveiller.

Nous avons donc besoin de mesures qui évaluent la capacité à classer les
situations à risque et à détecter des arrêts, pas seulement la proportion de
réponses correctes. Et comme plusieurs tours peuvent précéder le même arrêt,
nous distinguons les résultats par tour et les arrêts distincts retrouvés.

### Slide 8 — Les pneus donnent du contexte (7:25–8:40)

Nous nous sommes ensuite intéressés aux pneus. Les données publiques indiquent
la gomme et l'âge initial du train. Nous en déduisons son âge en tours au fil
du relais, puis comparons la fréquence observée des arrêts.

À titre d'exemple, sur les tours observables, 4,03 % des tours en pneus durs
précèdent un arrêt dans les deux tours, contre 7,90 % en médiums. Les profils
diffèrent entre composés et varient aussi avec l'âge du pneu. Cela rendait
pertinent l'ajout de la gomme et de l'âge du pneu à
notre deuxième version du jeu, en complément des informations déjà présentes.

Nous avons aussi examiné les écarts aux autres voitures. Ils donnent un contexte
supplémentaire, mais ils ne suffisent pas à simuler la position d'une voiture
après sa sortie des stands.

Il faut rester prudent : nos comparaisons montrent des associations dans les
données observées. Elles ne prouvent pas que la gomme, à elle seule, cause
un arrêt ; la stratégie et les circonstances de course comptent aussi.

### Slide 9 — Transmettre au modèle (8:40–10:00)

À la fin de cette étape, nous transmettons au Data Scientist un jeu documenté,
des variables décrivant le contexte et une meilleure compréhension de la
cible. Nous savons notamment que les arrêts sont rares et que les pneus et
les écarts apportent des informations intéressantes.

Mais nous savons aussi ce qui manque. Les données publiques ne donnent pas
l'usure physique réelle des pneus ni les consignes internes des équipes.
Un accident ou une voiture de sécurité qui apparaîtra plus tard ne peut pas
non plus être connu à l'avance.

Ces limites nous aideront à interpréter les erreurs sans prétendre que le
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
