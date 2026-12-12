# Prédiction en cours de Grand Prix

L'objectif est de prédire le prochain temps au tour **après avoir observé le
début de la même course**, en conditions ordinaires. Chaque Grand Prix possède
ses propres modèles ; aucune autre course ne sert à leur entraînement. Ce
protocole ne mesure pas la qualité des prédictions en début de course.
Une expérience distincte compare ensuite cette approche à des modèles globaux
entraînés sur d'autres courses ; elle ne remplace pas encore les exports ONNX.

## Découpage temporel

Pour chaque session, le protocole calcule 80 % du nombre maximal de tours
observé, arrondi à l'entier inférieur. La coupure commune à tous les pilotes est
le premier instant de fin de ce tour. Les exemples d'entraînement doivent avoir
un tour source et un tour cible terminés au plus tard à la coupure. Les exemples
d'évaluation doivent avoir un tour source terminé à partir de cette coupure.
Les exemples à cheval sur la coupure ne servent pas à l'entraînement.

Le nombre maximal de tours est ici connu rétrospectivement : cette coupure est
un protocole d'évaluation historique, pas encore une règle opérationnelle pour
une course dont la distance pourrait changer. Elle ne produit pas exactement
80 % des exemples éligibles : les pilotes n'ont pas tous le même nombre de
tours et les filtres enlèvent des observations.

Les mêmes tours éligibles servent à comparer trois prédicteurs :

- **Dernier tour** : le prochain temps est égal au dernier temps observé.
- **GBT tours et météo** : numéro et temps du tour, et dernière météo connue.
- **GBT avec télémétrie** : mêmes variables et résumés du tour courant.

Chaque GBT prédit l'écart de temps par rapport au dernier tour ; les valeurs
manquantes sont imputées par la médiane des données d'entraînement de la course.
Les paramètres sont identiques pour les deux GBT : profondeur 3, 40 itérations,
pas 0,05 et graine 42.

La télémétrie comprend vitesse moyenne et maximale, régime moyen, accélérateur
moyen, part de relevés avec accélérateur à au moins 95 %, part de freinage et
rapport moyen. Les valeurs d'accélérateur et de frein hors `[0, 100]`, ainsi que
les zéros de vitesse, régime et rapport, ne participent pas aux statistiques
correspondantes. Elles restent dans le Parquet détaillé. Le DRS, nul dans les
relevés disponibles, n'est pas utilisé comme variable.

## Premier essai GBT — 12 décembre 2026

Sur **21 courses évaluables**, soit **3 637 exemples** de fin de course :

| Prédicteur | MAE (s) | RMSE (s) |
|---|---:|---:|
| Dernier tour | **0,572** | **1,096** |
| GBT tours et météo | 0,650 | 1,356 |
| GBT avec télémétrie | 0,610 | 1,170 |

Ce sont des métriques globales pondérées par le nombre d'exemples, et non une
moyenne simple des scores par course. Les rapports locaux indiquent aussi les
résultats, la coupure et les effectifs par Grand Prix.

Monaco (session 11299) ne possède aucun exemple **éligible** après la coupure
avec les filtres actuels : aucun score ni modèle n'est produit pour cette
course. Parmi les 275 paires dont le tour source se termine à partir de la coupure,
les motifs comprennent notamment les neutralisations, drapeaux rouges,
écarts de temps importants et passages aux stands ; ils peuvent se chevaucher.
Cela ne signifie pas qu'aucune donnée brute de fin de course n'existe.

Sur ce premier essai, la télémétrie améliore le GBT par rapport au GBT sans
télémétrie, mais aucun des deux ne bat globalement la référence du dernier tour.
Le protocole a été décidé après examen d'autres résultats : ces scores ne
constituent pas un test indépendant pour de futurs choix de variables ou de
paramètres.

## Benchmark de dix modèles — 12 décembre 2026

Lors de cet essai, le [notebook Data Scientist](../notebooks/03_data_scientist.ipynb)
comparait dix familles sur **Suzuka**, tous pilotes confondus : Ridge, Elastic Net, Huber,
KNN, SVR, arbre de décision, Random Forest, Extra Trees, Histogram Gradient
Boosting et CatBoost. Il n'inclut pas de modèle de fondation tabulaire. Chaque
modèle prédit l'écart de temps par rapport au dernier tour avec les mêmes
variables, dont les agrégats de télémétrie. Imputation et standardisation
sont apprises uniquement sur la période d'entraînement.

Le début de Suzuka, jusqu'à la coupure commune du tour 31 (60 %), fournit
**444 paires** d'entraînement. Les cibles des **201 paires** de validation
doivent être terminées avant la coupure du tour 42 (80 %). La MAE choisit le
meilleur des dix, sans examiner la fin de course pour ce choix :

| Validation Suzuka | MAE (s) |
|---|---:|
| Référence dernier tour | **0,249** |
| CatBoost — premier des dix | 0,278 |
| Histogram Gradient Boosting | 0,421 |
| SVR | 0,460 |
| Extra Trees | 0,466 |
| Huber | 0,529 |
| Arbre de décision | 0,533 |
| KNN | 0,570 |
| Random Forest | 0,646 |
| Elastic Net | 0,779 |
| Ridge | 0,806 |

La référence reste donc meilleure que les dix candidats sur cette validation.
L'essai a néanmoins sélectionné le meilleur **modèle** demandé, CatBoost,
puis l'a réentraîné indépendamment sur les données antérieures à la coupure
80 % de chaque course. Il ne transfère pas les données d'une course à l'autre.
Sur les mêmes exemples de fin de course :

| Test | Exemples | CatBoost MAE / RMSE (s) | Référence MAE / RMSE (s) |
|---|---:|---:|---:|
| Suzuka | 209 | 0,495 / 1,068 | 0,513 / 1,161 |
| Global, 21 courses | 3 637 | **0,550 / 1,052** | 0,572 / 1,096 |

Monaco reste non évaluable avec les filtres actuels. Ces résultats sont
exploratoires : les fins de course et leurs résultats de référence/GBT ont déjà
été consultés lors d'essais précédents, avant la décision de comparer ces
candidats. CatBoost obtient une MAE inférieure à la référence sur 19 des
21 courses évaluables ; cela ne garantit pas qu'il sera meilleur à l'avenir.
Les hyperparamètres ne sont pas optimisés et aucune
estimation d'incertitude n'a été calculée. Les modèles et leur rapport sont
enregistrés localement sous `models/notebook_benchmark/`, sans écraser les
résultats précédents.

## Recherche chronologique et export ONNX

Le notebook compare désormais les dix modèles sur trois fenêtres successives
de Suzuka : 35–50 %, 50–65 % et 65–80 % de la course, avec un entraînement
croissant et une coupure commune aux pilotes. Les cibles d'entraînement et
de validation doivent être terminées avant leur coupure respective. Toutes
les comparaisons utilisent les mêmes exemples ; les médianes et la
standardisation sont apprises sur chaque entraînement.

Dans cet essai précédent, une recherche bornée comparait 25 variantes CatBoost : trois groupes de
variables, huit combinaisons de profondeur, taux et régularisation, ainsi
que l'ancien modèle à 15 variables. CatBoost est choisi a priori pour son
export ONNX : les neuf autres familles restent comparées, mais ne sont pas
optimisées ni sélectionnées pour l'export. Le meilleur candidat de validation
utilise le numéro de tour et le dernier temps, sans météo ni télémétrie.

| Validation Suzuka — 283 exemples | MAE |
|---|---:|
| CatBoost sélectionné | **0,334 s** |
| Référence dernier tour | 0,339 s |
| Ancien CatBoost avec télémétrie | 0,375 s |

Après réentraînement séparé pour chaque course :

| Test | Exemples | CatBoost MAE / RMSE | Référence MAE / RMSE |
|---|---:|---:|---:|
| Suzuka | 209 | 0,502 / 1,139 s | 0,513 / 1,161 s |
| Global, 21 courses | 3 637 | 0,571 / 1,090 s | 0,572 / 1,096 s |

Le gain global est très faible ; le nouveau modèle bat la référence sur
15 courses sur 21, et fait moins bien globalement que l'ancien CatBoost dans
l'essai ci-dessus. Ce score de test n'a pas servi à choisir la configuration.
Toutes ces fins de course ayant déjà été examinées, il ne s'agit pas d'une
évaluation indépendante vierge. Aucune incertitude ni garantie de gain futur
n'est établie.

Chaque exécution crée un dossier local sous `models/notebook_benchmark/` :

- `predictions.v1.parquet` contient les identifiants, temps source estimé,
  prédiction et référence pour les seuls exemples de test éligibles.
- `evaluation.v1.parquet` contient séparément les temps observés futurs.
- `session_<clé>.onnx` est le modèle de la course : le graphe effectue
  imputation, standardisation, prédiction du delta et addition du dernier tour.
- `manifest.v1.json` décrit les entrées, sorties, coupures et métriques.

Les modèles ONNX de cet essai ont été comparés aux calculs Python sur les exemples de test
et des valeurs manquantes : erreur maximale inférieure à 0,000005 s. Un
chargement et deux inférences ont aussi été vérifiés avec ONNX Runtime depuis
Rust sur macOS ARM64 ; le front Rune et les autres plateformes ne sont pas
encore intégrés ni validés.

## Historique récent, pilotes et arrêts

L'expérience suivante conserve les trois fenêtres de validation de Suzuka
et l'entraînement séparé par course. Elle compare 65 configurations CatBoost :
les trois groupes historiques, cinq groupes combinant les nouvelles variables
et huit jeux d'hyperparamètres, ainsi que l'ancien CatBoost. La configuration
est choisie uniquement sur la MAE de validation, puis comparée sur les mêmes
observations de test à la référence et à deux configurations historiques.
Multiplier les essais sur Suzuka augmente le risque de surajustement à cette
validation ; toutes les fins de course ont également déjà été examinées.

Les variables calculées avant tout filtrage d'éligibilité sont :

- les écarts `T[n-1] - T[n]` et `T[n-2] - T[n]`, où `n` est le tour source,
  pour le même pilote, uniquement si les numéros de tour sont consécutifs et
  leurs fins sont chronologiquement ordonnées ; une valeur indisponible reste
  manquante ;
- les 100 indicateurs binaires `feature_driver_0` à `feature_driver_99` :
  un seul vaut 1 pour le numéro du pilote, sans supposer un ordre entre eux ;
- les tours écoulés depuis le dernier arrêt de ce pilote dont l'horodatage est
  au plus tard la fin du tour source et dont le numéro de tour a été atteint,
  ainsi qu'un indicateur précisant si un arrêt a été observé. Sans arrêt
  observé, le compteur vaut le numéro du tour source moins un. Si la fin du
  tour est manquante, les deux variables sont manquantes.

Ce compteur **n'est pas l'âge réel ni l'usure des pneus** : un arrêt peut ne
pas changer les pneus, un changement peut survenir sans arrêt et le train peut
être déjà utilisé. L'heure de publication des événements d'arrêt n'est pas
connue ; l'horodatage de l'événement seul ne prouve pas sa disponibilité
effective en direct. Les valeurs manquantes sont imputées sur les seules
données d'entraînement de chaque fenêtre ou course.

Le manifeste énumère les variables effectivement retenues dans l'ordre d'entrée
ONNX et documente les définitions ci-dessus pour une future intégration Rust.
Le fichier `evaluation.v1.parquet` contient les prédictions des deux modèles
historiques en plus des cibles ; il est réservé à l'évaluation, pas au replay.
Le front ne calcule pas encore ces variables et ne charge pas ces modèles.

### Résultats exploratoires

Sur les **283 exemples de validation** de Suzuka, les meilleures MAE par groupe
sont de 0,3159 s pour l'historique récent seul, 0,3196 s avec l'identité du
pilote, 0,3224 s avec les arrêts, et 0,3215 s avec pilote et arrêts. Le
meilleur groupe historique sans ces variables atteint 0,3338 s et la référence
dernier tour 0,3394 s. Ces comparaisons portent sur une seule course et
n'établissent pas que les variables de pilote ou d'arrêt sont inutiles ailleurs.

La validation sélectionne un CatBoost utilisant le numéro du tour, le dernier
temps et les deux écarts de temps précédents : 200 arbres, profondeur 3, taux
0,03 et régularisation L2 10. Les identifiants de pilote, les arrêts, la météo
et la télémétrie ne sont pas retenus par ce candidat.

| Test — 21 courses, 3 637 exemples | MAE | RMSE |
|---|---:|---:|
| CatBoost avec historique récent | **0,5246 s** | **1,0353 s** |
| Référence dernier tour | 0,5716 s | 1,0959 s |
| Sélection précédente, deux variables | 0,5705 s | 1,0904 s |
| Ancien CatBoost avec télémétrie | 0,5497 s | 1,0511 s |

La MAE globale est inférieure de 0,0470 s, soit environ 8,2 %, à celle de la
référence. Le nouveau modèle obtient une meilleure MAE sur 20 des 21 courses
évaluables ; à São Paulo, sa MAE est de 1,3680 s contre 1,1144 s pour la
référence. Monaco reste non évaluable avec les filtres actuels.

Les 21 modèles ONNX ont été comparés à Python sur tous les exemples de test
et des entrées avec valeurs manquantes : écart maximal inférieur à 0,000004 s.
La sélection précédente a aussi été reproduite exactement sur les 3 637 mêmes
exemples. Aucun de ces résultats ne constitue une évaluation indépendante :
une nouvelle course jamais examinée reste nécessaire pour estimer le gain futur.
Les résultats de cet essai sont conservés localement dans
`models/notebook_benchmark/20261212T155239Z-6cdd7f6c/`.

## Expérience multi-courses

Le notebook Data Engineer construit séparément `supervised_causal_v4` avec
PySpark à partir de tous les tours préparés, y compris les derniers tours
sans cible suivante. Les variables comprennent les écarts de temps récents,
les tours depuis le dernier arrêt observé, l'écart au meilleur tour utilisable
depuis cet arrêt, la médiane des variations de rythme des autres pilotes sur
les deux dernières minutes et des différences de télémétrie entre deux tours.
L'historique des temps exclut les tours d'entrée/sortie connus et ceux
recouvrant une neutralisation ou un drapeau rouge ; il est réinitialisé après
un arrêt observé.
Ces règles n'identifient pas tous les changements de pneus ou les incidents.

L'écart depuis le dernier passage **d'un autre pilote sur la ligne au même
numéro de tour** est uniquement un proxy de passage. Il ne prouve ni la
présence ni l'identité de la voiture immédiatement devant : dépassements,
arrêts et retardataires ne sont pas reconstruits. Les groupes correspondant
au seuil de 1,5 s ne doivent pas être appelés « trafic » et « air libre ».

La nouvelle expérience fixe quatre groupes de variables et les paramètres
CatBoost avant comparaison ; elle ne lance pas une nouvelle grille
d'hyperparamètres. Elle utilise les fenêtres 40–60 % et 60–80 % de onze
courses de développement pour choisir le groupe, puis évalue les onze autres.
Les onze dernières avaient déjà été examinées : cette séparation n'en fait
pas un jeu de test indépendant. Les coupures calculées à partir de la distance
observée demeurent rétrospectives.

Les quatre références sont la persistance, la médiane des trois derniers tours
utilisables, une EWMA des quatre derniers et une régression Huber sur les
variations récentes. La médiane revient à la persistance si trois tours
utilisables ne sont pas disponibles ; l'EWMA utilise les tours disponibles.
Le modèle par course et les modèles globaux utilisent le même groupe de
variables et les mêmes tours d'évaluation. Un modèle global est figé après
les onze courses de développement ; le modèle global chronologique est
entraîné sur toutes les courses terminées avant la course évaluée. La comparaison
leave-one-race-out exclut la course évaluée, mais utilise aussi des courses
ultérieures : elle est exploratoire et ne représente pas un déploiement.

Le filtre à la fin du tour source est séparé du filtrage de la cible. Pour
scorer, il faut toutefois que la cible et son horodatage soient observables.
Trois populations sont comparées : toutes les cibles observables, celles hors
arrêt et drapeau rouge sur la cible, et les tours propres historiques. Les
scores sur tours propres ne décrivent pas la performance sur tous les tours.

Le rapport sauvegarde MAE, RMSE, P90 et P95, ainsi que des comparaisons par
course, un bootstrap apparié de 5 000 tirages de courses pour la MAE et les
gains, et un test de Wilcoxon. Ces calculs restent exploratoires : faible nombre de courses,
sélections antérieures et comparaisons multiples limitent leur interprétation.
Une autocorrélation négative des différences, même observée, ne prouve pas à
elle seule un mécanisme de retour à la moyenne : les différences successives
partagent le même temps au tour. Les corrélations partielles télémétriques
contrôlent linéairement le temps courant et ne prouvent pas non plus une cause.

Les données publiques ne donnent pas l'heure de publication effective des
mesures ; même les variables calculées à partir des horodatages passés ne sont
donc pas validées pour un usage en direct. Les modèles de cette expérience ne
sont pas encore exportés en ONNX ni intégrés au front.

### Résultats exploratoires de la phase 1

Sur les 3 440 tours propres de validation des onze courses de développement,
le groupe des huit variables relatives obtient une MAE de 0,4851 s ; le groupe
local sans passages, peloton ni télémétrie atteint 0,4865 s. L'écart entre les
deux meilleurs groupes est inférieur à 1 ms : il ne démontre pas à lui seul un
apport robuste de chacune de ces variables.

Sur les onze courses d'évaluation, les mêmes observations servent à tous les
modèles :

| Population | Exemples | Persistance MAE | CatBoost par course MAE | CatBoost global figé MAE |
|---|---:|---:|---:|---:|
| Tours propres | 3 559 | 0,4628 s | 0,4363 s | **0,4167 s** |
| Cibles hors arrêt et drapeau rouge | 3 687 | 0,6022 s | 0,5776 s | **0,5568 s** |
| Toutes les cibles observables | 3 947 | **1,3117 s** | 1,3226 s | 1,3308 s |

Sur les tours propres, la médiane trois tours atteint 0,4538 s, l'EWMA
0,5842 s et Huber local 0,5038 s. Le gain de la médiane sur la persistance est
de 0,0091 s, avec un intervalle bootstrap 95 % de **−0,0066 à +0,0246 s** :
cet essai n'établit pas un gain stable. Le CatBoost global chronologique
atteint 0,4155 s, le LORO exploratoire 0,4163 s.

Sur les tours propres, le gain moyen pondéré du CatBoost global figé sur la
persistance est de 0,0462 s ; son intervalle bootstrap 95 % est de 0,0334 à
0,0590 s. Par rapport au CatBoost par course, le gain est de 0,0196 s,
intervalle 0,0056 à 0,0329 s ; le Wilcoxon apparié donne `p = 0,067` sur
11 courses. Ces résultats ne sont pas un test indépendant et ne justifient
pas de remplacer automatiquement le modèle exporté.

Sur les tours propres avant 80 % des onze courses de développement, la
corrélation entre variations successives va de −0,322 à +0,099, avec six
valeurs négatives : cela ne confirme pas à lui seul l'hypothèse avancée sur le
retour à la moyenne. Les résultats détaillés par groupe, course, quantile et
variable télémétrique sont conservés dans
`models/causal_experiment/20261212T161654Z-b734c248/`.

## Limites et reproduction

L'éligibilité exclut rétrospectivement certains arrêts et événements de course,
y compris sur le tour cible : les scores sont donc conditionnels aux tours
retenus. Cette sélection ne doit pas être présentée comme une information
connue à l'avance par un replay. L'heure de publication réelle des données
OpenF1 et la latence de calcul ne sont pas validées. Les bornes de tour sont
calculées à partir des horodatages et durées disponibles, susceptibles de
présenter des décalages.

Le Parquet détaillé de télémétrie sert à explorer les signaux et à recalculer
d'autres résumés sans retéléchargement. Les modèles et rapports restent locaux,
ignorés par Git. Pour reproduire la préparation et la modélisation, exécuter
les notebooks Data Engineer puis Data Scientist comme indiqué dans le
[README](../README.md#ouvrir-les-notebooks). Les nouvelles sorties ont des
chemins distincts et ne remplacent pas les résultats existants.
