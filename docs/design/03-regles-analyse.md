# Phase A · 03 · Les règles d'analyse des jobs Talend

L'onglet **Analyse** de la fiche job applique ces règles au code des jobs (`.item`, contextes, métadonnées) et aux informations de TMC ou TAC.

**Principes :**
- Analyse statique : rien n'est exécuté. Ce n'est pas du monitoring.
- Chaque règle a un **code**, une **catégorie**, une **gravité** par défaut, une **détection** (comment l'outil la repère dans le XML) et une **correction** proposée.
- Les règles sont **paramétrables par client** : activer ou désactiver une règle, changer sa gravité, ajuster les seuils et les conventions de nommage.
- **La note du job** se calcule à partir de 100, moins 8 par erreur, 4 par alerte et 1 par info. A : 90 et plus, B : 75 à 89, C : 60 à 74, D : 40 à 59, E : moins de 40. Le projet a aussi sa note moyenne.
- **Plafond de sécurité (05/12/2026, Mehdi)** : une erreur de sécurité (S01, mot de passe enregistré dans le job) plafonne la note du job à D (59), quel que soit le reste ; l'onglet Analyse le dit.
- **Note d'une catégorie** (30/11/2026) : pour un job, son défaut le plus grave (A aucun, B infos, C au moins une alerte, D une erreur, E plusieurs erreurs) ; pour le projet, la part des jobs avec au moins une alerte ou une erreur dans la catégorie (A < 5 %, B < 15 %, C < 30 %, D < 50 %, E au-delà). Le barème sur 100, appliqué à une seule catégorie, ne descendait presque jamais sous A.
- **Chaque règle de performance explique son impact** (« Pourquoi c'est lent ») en une phrase compréhensible par un non-développeur.
- **Un constat = une règle sur un job** (avec la liste des composants concernés), pas une pénalité par composant : dix composants désactivés comptent une fois (précisé le 30/11/2026).
- **Mise en œuvre (30/11/2026)** : `collecteurs/regles_job.py` (règles lues dans le `.item`) et `jobs/analyse.py` (D01, R08). Règles construites : R01, R03, R04, R05, R06, R08, R09, P01, P03, P04, P05, P06, B01, B02, B03, B04, B06, B08, S01, S02, S03, D01 ; R10 et B09 (02/12/2026, `jobs/analyse.py`, d'après le déroulé du job) ; R11 (04/12/2026, `jobs/analyse.py`, d'après la version qui tourne) ; R12, R13, R14, R15, B10 (05/12/2026, `collecteurs/regles_job.py`, `constats_tmap`, d'après le mapping des tMap, et des tXMLMap depuis le 05/12/2026) ; B05 (05/12/2026, `constats_java_duplique`, calculée à la fin de la collecte car elle compare les jobs entre eux) ; R02 et D02 (05/12/2026, `appliquer`) ; P02 et D03 (05/12/2026, `jobs/analyse.py`, `constats_base`, avec l'export de la base) ; B07 (05/12/2026, `constats_convention` à la collecte si le client déclare ses conventions, sinon `convention_deduite` en remarque générale). ; R07 (05/12/2026, `limites_en_dur`) ; R16 et R17 (06/12/2026, `constats_reprise`, d'après les tables écrites et les connexions). Toutes les règles du tableau des jobs sont construites.

## Fiabilité

| Code | Règle | Gravité | Détection | Correction |
|---|---|---|---|---|
| R01 | Conversion de date sans gestion d'erreur | Erreur | `TalendDate.parseDate…` sans `isDate` dans un tJavaRow ou un tJavaFlex ; ou, dans une expression de tMap ou de tXMLMap (colonne de sortie ou variable), sur une colonne du flux, sans aucun test (ni `isDate`, ni null ou vide) et sans sortie ErrorReject (« Die on error » décoché). Un seul constat par job, Java et mappings réunis. Une date lue dans un contexte n'est pas signalée. Pas encore : tFilterRow, format incohérent avec la valeur | Tester le format, envoyer les lignes invalides vers un rejet |
| R02 | Lignes en erreur ignorées sans trace | Alerte | Composant qui sait rejeter (lecture de fichier, extraction de champs JSON ou XML, requête ou SCD en base, contrôle de schéma, conversion) avec « Arrêter en cas d'erreur » décoché et sans lien REJECT ; ou sortie de rejet d'un tMap ou tXMLMap (`reject`, `rejectInnerJoin`) reliée à rien. Les sorties base restent R04 | Relier le rejet à une table ou un fichier d'erreurs, ou arrêter en cas d'erreur |
| R03 | Composants désactivés | Alerte | `ACTIVATE=false` | Supprimer, ou documenter pourquoi ils sont gardés |
| R04 | Erreur base ignorée | Alerte | tDBOutput avec `DIE_ON_ERROR=false` et sans rejet | Activer l'arrêt sur erreur ou gérer le rejet |
| R05 | Pas de gestion d'erreur au niveau du job | Info | Aucun tLogCatcher, tDie, tWarn ni lien OnSubjobError / OnComponentError, ni joblet de gestion d'erreur (joblet du dépôt qui contient un tLogCatcher actif) | Ajouter un sous-job de gestion d'erreur |
| R06 | Sous-job appelé sans arrêt sur erreur | Alerte | tRunJob avec `DIE_ON_CHILD_ERROR=false` | Activer l'option, ou tester le code retour |
| R07 | Nombre de lignes lues limité en dur | Alerte | Lecture limitée à un nombre fixe de lignes : « Limite » d'une lecture de fichier, `TOP n`, `ROWNUM <= n`, `FETCH FIRST n` ou `LIMIT n` dans la requête d'une lecture de base (hors commentaires SQL), tSampleRow aux bornes en dur, tAggregateSortedRow à `ROW_COUNT` fixe. Une limite à 1 ligne n'est pas signalée (lecture d'une valeur, voulue) ; une limite en variable de contexte non plus | Retirer la limite ou la mettre en contexte |
| R08 | Version déployée différente de Git | Alerte | Version de l'artefact (TMC/TAC) différente de celle du `.properties` sur la branche de PROD. Mise en œuvre : job modifié dans la branche de PROD depuis le commit publié, ou absent de cette branche. Depuis le 04/12/2026 (ce qui tourne fait foi), la fiche décrit la version publiée et le constat liste les écarts utiles avec la branche de référence | Publier la bonne version ou documenter l'écart |
| R09 | Exception avalée dans le Java | Alerte | `catch (…) {}` vide dans un tJava, tJavaRow ou tJavaFlex (ajoutée le 30/11/2026) | Journaliser l'erreur ou la relancer |
| R10 | Même table touchée par deux branches parallèles | Alerte | Déroulé du job : deux branches d'un même tParallelize, l'une écrit une table que l'autre lit ou écrit (ajoutée le 02/12/2026) | Mettre les étapes en séquence, ou vérifier qu'elles ne touchent pas les mêmes lignes |
| R11 | Plusieurs versions du job tournent | Alerte | Plusieurs artefacts du job, dans l'environnement de référence, publiés depuis des commits différents (ajoutée le 04/12/2026) | Publier la même version partout, ou documenter l'écart |
| R12 | Colonne non nulle alimentée par une jointure externe | Alerte | Mapping du tMap : colonne de sortie déclarée non nulle, dont l'expression lit un lookup en jointure externe (left) sans tester null (ajoutée le 05/12/2026) | Valeur par défaut si null, jointure interne avec rejet, ou colonne nullable |
| R13 | Variable de tMap qui modifie un contexte | Alerte | Mapping du tMap : variable contenant une affectation `context.X = …` (pas `==`) (ajoutée le 05/12/2026) | Calculer la valeur une fois avant le flux (tJava, tSetGlobalVar) |
| R14 | Conversion de nombre sans protection | Alerte | Mapping du tMap : `Integer.parseInt`, `Double.parseDouble`, `new BigDecimal(…)`… sur une colonne de flux, sans test de null, de vide ou de format (ajoutée le 05/12/2026) | Tester la valeur, envoyer les lignes invalides vers un rejet |
| R15 | Même colonne pour deux clés d'une jointure | Alerte | Mapping du tMap : dans un même lookup, deux clés différentes reçoivent la même colonne (copier-coller oublié). Une première version (noms de clés différents) a été écartée : 74 jobs signalés sur le client réel, presque tous à tort ; celle-ci n'en signale qu'un, le vrai défaut (ajoutée le 05/12/2026) | Vérifier chaque clé du lookup |
| R16 | Job non relançable | Alerte | Une sortie insère dans une table (`DATA_ACTION` INSERT) que le job ne vide pas (option « Action sur la table », TRUNCATE ou DELETE dans une requête) et dont il ne remplace pas les lignes (UPDATE, MERGE, insérer ou mettre à jour). Relancé après un échec, il crée des doublons. Exclues : tables dont le nom évoque un journal, un rejet, une archive ou un historique (`MOTIFS_JOURNAL`), alimentées par un lien de rejet ou un catcher. Réserve dans le détail si le job appelle une procédure stockée. VGRF : 61 jobs sur 364 hors copies, dont 12 avec procédure (ajoutée le 06/12/2026) | Vider le périmètre avant d'insérer, ou insérer ou mettre à jour sur une clé |
| R17 | Écriture non transactionnelle | Alerte si le job est aussi non relançable (R16), info sinon | Au moins deux sorties base actives qui ne partagent pas une même connexion sans auto-commit : sortie avec sa propre connexion, connexion en auto-commit ou plusieurs connexions. Un échec au milieu laisse une partie des tables écrite. Une seule sortie qui valide toutes les N lignes n'est pas signalée (cas courant, voulu pour les gros volumes). Tables de journal, de rejet et alimentées par un catcher exclues. VGRF : 58 jobs sur 364 hors copies, 18 en alerte (ajoutée le 06/12/2026) | Une connexion partagée sans auto-commit, tDBCommit à la fin, tDBRollback sur erreur |

## Performance

| Code | Règle | Gravité | Détection | Correction |
|---|---|---|---|---|
| P01 | Composant bloquant en mémoire | Info, Alerte sur une grosse table | tSortRow sans tri externe, tAggregateRow, tUniqRow, tDenormalize | Tri ou agrégat en base, option « sur disque » |
| P02 | Grosse table chargée entièrement en mémoire par un lookup | Alerte | Lookup de tMap ou tXMLMap en `LOAD_ONCE`, alimenté par une lecture sans WHERE d'une table d'au moins 1 000 000 de lignes estimées (export de la base). Calculée à l'affichage ; rien sans base importée. Limite : un lookup sur une mémoire tampon (tHashInput) n'est pas suivi jusqu'à sa table | Filtrer les colonnes, « Store temp data », jointure SQL |
| P03 | Commit trop fréquent | Info | tDBOutput `COMMIT_EVERY` inférieur à 1 000, batch désactivé | Commit toutes les 10 000 lignes, mode batch |
| P04 | `SELECT *` | Info | Requête d'un tDBInput avec `*` | Lister les colonnes utiles |
| P05 | tLogRow dans le flux | Info | tLogRow avec un lien sortant, ou en PROD | Retirer ou désactiver |
| P06 | Requête ligne à ligne | Alerte | tFlowToIterate ou tLoop suivi d'un tDBRow ou d'un tDBInput | Traitement ensembliste (jointure, bulk) |
| P07 | Connexions ouvertes à répétition | Info | Plusieurs composants en connexion « Built-in » vers la même base | Connexion partagée (tDBConnection) |
| P08 | Lookup relu à chaque ligne | Alerte | Lookup de tMap en `lookupMode="RELOAD"` (ajoutée le 30/11/2026) | « Load once », ou jointure en SQL |
| P09 | Jointure sans clé (produit cartésien) | Alerte | Lookup de tMap en `matchingMode="ALL_ROWS"` (ajoutée le 30/11/2026) | Définir la clé de jointure |
| P10 | Écriture « insert ou update » ligne à ligne | Alerte | Sortie base en `INSERT_OR_UPDATE` ou `UPDATE_OR_INSERT` : une lecture et une écriture par ligne, sans lots (ajoutée le 30/11/2026) | Table de travail en insert de masse, puis MERGE en SQL |
| P11 | Mise à jour ou suppression ligne à ligne | Info | Sortie base en `UPDATE` ou `DELETE` (ajoutée le 30/11/2026) | Index sur la clé ; table de travail puis UPDATE/DELETE en SQL |
| P12 | Nombreux lookups chargés en mémoire | Info | tMap avec 5 lookups ou plus (ajoutée le 30/11/2026) | Réduire les colonnes, « Store temp data », jointure SQL |

## Bonnes pratiques Talend

| Code | Règle | Gravité | Détection | Correction |
|---|---|---|---|---|
| B01 | Connexion « Built-in » au lieu du référentiel | Alerte | `PROPERTY_TYPE=BUILT_IN` sur les composants de base | Métadonnée du référentiel et connexion partagée |
| B02 | Valeurs en dur au lieu du contexte | Alerte | Hôte, base, schéma ou chemin écrits en dur dans un composant | Variables de contexte |
| B03 | Composants non renommés | Info | Libellé par défaut (`__UNIQUE_NAME__`) sur plus de la moitié des composants | Libellés métier |
| B04 | Job trop gros | Info | Plus de 40 composants actifs. Le critère « plus de 5 sous-jobs » est abandonné le 30/11/2026 : dans Talend, chaque composant relié par OnComponentOk forme un sous-job (médiane de 14 sur le projet réel) | Découper en jobs enfants ou en joblets |
| B05 | Code Java dupliqué | Alerte | Même bloc Java (empreinte) dans plusieurs jobs | Routine partagée |
| B06 | Pas de tPrejob ni de tPostjob | Info | Connexions ouvertes sans tPrejob, ou pas de fermeture | tPrejob et tPostjob |
| B07 | Nom de job hors convention | Info | Nom du job hors des motifs déclarés par le client (section `[conventions]` de sa configuration, par défaut et par projet Talend, jokers). Sans section : la convention est déduite des noms (débuts de noms suivis par au moins 2 % des jobs, majuscules indifférentes ; dominante si 30 % des jobs la suivent) et montrée en remarque générale avec les copies, les essais et les autres écarts, sans pénaliser les jobs. `jobs = []` : rien. Les composants relèvent de B03 | Renommer |
| B08 | Contexte inutilisé | Info | Variable de contexte déclarée mais jamais lue | Nettoyer le contexte |
| B09 | Table vidée deux fois | Info | Déroulé du job : la même table vidée par deux étapes (TRUNCATE d'un tDBRow, option « Action sur la table » d'une sortie) (ajoutée le 02/12/2026) | Garder un seul vidage |
| B10 | Colonne de sortie jamais alimentée | Info | Mapping du tMap : colonne de sortie sans expression, dans une sortie reliée à une écriture en base. Souvent voulu (date de fin de validité à l'insertion), d'où Info (ajoutée le 05/12/2026) | Alimenter la colonne ou la retirer du schéma |

## Sécurité

| Code | Règle | Gravité | Détection | Correction |
|---|---|---|---|---|
| S01 | Mot de passe enregistré dans le job | Erreur | Paramètre `PASS` ou `…PASSWORD` qui n'est pas une variable de contexte : en clair, **ou chiffré `enc:`** (le Studio chiffre avec une clé par défaut connue, ce qui ne protège pas). Hors connexions du référentiel et composants qui réutilisent une connexion | Type « Password » dans le contexte, valeur fournie par TMC/TAC |
| S03 | Secret affiché dans la console | Alerte | `System.out` d'une variable dont le nom évoque un jeton ou un mot de passe (ajoutée le 30/11/2026) | Ne jamais afficher un secret : les journaux de TMC ou TAC le conservent |
| S02 | SQL construit par concaténation | Alerte | Requête contenant `" + ` avec une variable non maîtrisée | Requête paramétrée. Signale aussi un lineage partiel |

## Documentation

| Code | Règle | Gravité | Détection | Correction |
|---|---|---|---|---|
| D01 | Job non documenté | Info | `purpose` et `description` vides dans le `.properties` | Renseigner dans le Studio |
| D02 | Code Java sans explication | Info | tJava, tJavaRow ou tJavaFlex d'au moins 5 lignes de code sans aucun commentaire (une ligne de tirets ou d'étoiles ne compte pas ; du code mis en commentaire compte, limite connue) | Ajouter une note. L'explication générée par l'outil peut servir de base |
| D03 | Tables écrites sans description | Info | Table (pas une vue) écrite par le job, reliée à l'export de la base, sans description en base (plus tard : ni dans la fiche table du catalogue). Calculée à l'affichage ; rien sans base importée. Si aucune table de la base n'a de description : une seule remarque générale sur « Analyse du projet », hors note | Compléter la fiche table |

## Orchestration (audit de TMC ou TAC)

Ajoutées le 30/11/2026. Elles portent sur l'orchestration (modèle commun), pas sur un job. Code : `audit_tmc.py`, rapport `audit.md` écrit à chaque collecte.

| Code | Règle | Gravité | Détection | Correction |
|---|---|---|---|---|
| ORCH-01 | Artefact utilisé par aucune task | Alerte | Aucun `artefact_id` de task ne le cite | Candidat à la suppression |
| ORCH-02 | Plus de 10 versions publiées | Info | Taille de la liste des versions | Purger les anciennes versions |
| ORCH-03 | Task sans planification et hors plan | Alerte | Déclencheur absent ou `MANUAL`, aucun plan | Candidate à la suppression, ou documenter le lancement manuel |
| ORCH-04 | Task planifiée seule, hors plan | Info | Déclencheur propre, aucun plan | Vérifier ses dépendances, sinon la mettre dans un plan |
| ORCH-05 | Task planifiée seule et dans un plan | Erreur | Déclencheur propre et au moins un plan | Risque de double lancement |
| ORCH-06 | Task ou plan en pause | Alerte | `taskPauseDetails.pause` ou `planPauseDetails.pause` | Réactiver ou supprimer |
| ORCH-07 | Plan sans planification | Info | Déclencheur absent ou `MANUAL` | Vérifier s'il est lancé à la main |
| ORCH-08 | Artefact sans lien avec Git | Alerte | `repository` vide dans la version | Republier depuis le Studio relié à Git |
| ORCH-09 | Non republié depuis plus de 2 ans | Info | Date de la dernière version | Confirmer qu'il sert encore (indice faible) |
| ORCH-10 | Task dans un workspace personnel | Alerte | Workspace « Personal » | Déplacer dans un workspace partagé |
| ORCH-11 | Nom de task en double dans un environnement | Info | Même nom, même environnement | Renommer |

Limite : TMC ne dit pas si un traitement est lancé par un appel d'API ou à la main. Tout constat de suppression est un **candidat**.

## Ce que le client peut configurer

Les conventions de nommage (B07) se déclarent déjà dans la configuration du client : voir `docs/exemples/sources.toml`, section `[conventions]`. Le reste est prévu :

```yaml
regles:
  P02:
    seuil_lignes: 500000      # au-delà, le lookup en mémoire devient une alerte
  B04:
    max_composants: 40
  P05:
    actif: false              # désactiver une règle
```
