# Phase A · 03 · Les règles d'analyse des jobs Talend

L'onglet **Analyse** de la fiche job applique ces règles au code des jobs (`.item`, contextes, métadonnées) et aux informations de TMC ou TAC.

**Principes :**
- Analyse statique : rien n'est exécuté. Ce n'est pas du monitoring.
- Chaque règle a un **code**, une **catégorie**, une **gravité** par défaut, une **détection** (comment l'outil la repère dans le XML) et une **correction** proposée.
- Les règles sont **paramétrables par client** : activer ou désactiver une règle, changer sa gravité, ajuster les seuils et les conventions de nommage.
- **La note du job** se calcule à partir de 100, moins 8 par erreur, 4 par alerte et 1 par info. A : 90 et plus, B : 75 à 89, C : 60 à 74, D : 40 à 59, E : moins de 40. Le projet a aussi sa note moyenne.

## Fiabilité

| Code | Règle | Gravité | Détection | Correction |
|---|---|---|---|---|
| R01 | Conversion de date sans gestion d'erreur | Erreur | `TalendDate.parseDate` dans un tJavaRow, un tMap ou un tFilterRow sans `isDate` ni rejet, ou un format incohérent avec la valeur | Tester le format, envoyer les lignes invalides vers un rejet |
| R02 | Rejet non relié | Alerte | Connecteur REJECT ou sortie de rejet d'un tMap (`reject`, `innerJoinReject`) sans lien sortant | Relier à une table ou un fichier d'erreurs |
| R03 | Composants désactivés | Alerte | `ACTIVATE=false` | Supprimer, ou documenter pourquoi ils sont gardés |
| R04 | Erreur base ignorée | Alerte | tDBOutput avec `DIE_ON_ERROR=false` et sans rejet | Activer l'arrêt sur erreur ou gérer le rejet |
| R05 | Pas de gestion d'erreur au niveau du job | Info | Aucun tLogCatcher, tDie, tWarn ni lien OnSubjobError / OnComponentError | Ajouter un sous-job de gestion d'erreur |
| R06 | Sous-job appelé sans arrêt sur erreur | Alerte | tRunJob avec `DIE_ON_CHILD_ERROR=false` | Activer l'option, ou tester le code retour |
| R07 | Nombre de lignes codé en dur | Alerte | tAggregateSortedRow `ROW_COUNT` fixe, tSampleRow aux bornes en dur | Utiliser une variable ou un autre composant |
| R08 | Version déployée différente de Git | Alerte | Version de l'artefact (TMC/TAC) différente de celle du `.properties` sur la branche de PROD | Publier la bonne version ou documenter l'écart |

## Performance

| Code | Règle | Gravité | Détection | Correction |
|---|---|---|---|---|
| P01 | Composant bloquant en mémoire | Info, Alerte sur une grosse table | tSortRow sans tri externe, tAggregateRow, tUniqRow, tDenormalize | Tri ou agrégat en base, option « sur disque » |
| P02 | Lookup chargé entièrement en mémoire | Alerte | tMap, lookup en `LOAD_ONCE` sur une grosse table (volume connu par l'export DBA) | Filtrer les colonnes, « Store temp data », jointure SQL |
| P03 | Commit trop fréquent | Info | tDBOutput `COMMIT_EVERY` inférieur à 1 000, batch désactivé | Commit toutes les 10 000 lignes, mode batch |
| P04 | `SELECT *` | Info | Requête d'un tDBInput avec `*` | Lister les colonnes utiles |
| P05 | tLogRow dans le flux | Info | tLogRow avec un lien sortant, ou en PROD | Retirer ou désactiver |
| P06 | Requête ligne à ligne | Alerte | tFlowToIterate ou tLoop suivi d'un tDBRow ou d'un tDBInput | Traitement ensembliste (jointure, bulk) |
| P07 | Connexions ouvertes à répétition | Info | Plusieurs composants en connexion « Built-in » vers la même base | Connexion partagée (tDBConnection) |

## Bonnes pratiques Talend

| Code | Règle | Gravité | Détection | Correction |
|---|---|---|---|---|
| B01 | Connexion « Built-in » au lieu du référentiel | Alerte | `PROPERTY_TYPE=BUILT_IN` sur les composants de base | Métadonnée du référentiel et connexion partagée |
| B02 | Valeurs en dur au lieu du contexte | Alerte | Hôte, base, schéma ou chemin écrits en dur dans un composant | Variables de contexte |
| B03 | Composants non renommés | Info | Libellé par défaut (`__UNIQUE_NAME__`) sur plus de la moitié des composants | Libellés métier |
| B04 | Job trop gros | Info | Plus de 40 composants, ou plus de 5 sous-jobs | Découper en jobs enfants ou en joblets |
| B05 | Code Java dupliqué | Alerte | Même bloc Java (empreinte) dans plusieurs jobs | Routine partagée |
| B06 | Pas de tPrejob ni de tPostjob | Info | Connexions ouvertes sans tPrejob, ou pas de fermeture | tPrejob et tPostjob |
| B07 | Convention de nommage non respectée | Info | Nom du job, des contextes ou des composants hors du motif défini par le client | Renommer |
| B08 | Contexte inutilisé | Info | Variable de contexte déclarée mais jamais lue | Nettoyer le contexte |

## Sécurité

| Code | Règle | Gravité | Détection | Correction |
|---|---|---|---|---|
| S01 | Mot de passe en clair | Erreur | Paramètre `PASS` non vide en clair dans un composant, ou variable de contexte mot de passe de type String | Type « Password » dans le contexte, valeur fournie par TMC/TAC |
| S02 | SQL construit par concaténation | Alerte | Requête contenant `" + ` avec une variable non maîtrisée | Requête paramétrée. Signale aussi un lineage partiel |

## Documentation

| Code | Règle | Gravité | Détection | Correction |
|---|---|---|---|---|
| D01 | Job non documenté | Info | `purpose` et `description` vides dans le `.properties` | Renseigner dans le Studio |
| D02 | Code Java sans explication | Info | tJava ou tJavaRow sans commentaire ni note | Ajouter une note. L'explication générée par l'outil peut servir de base |
| D03 | Tables cibles sans description métier | Info | Table écrite par le job sans description dans le catalogue | Compléter la fiche table |

## Ce que le client peut configurer

```yaml
regles:
  P02:
    seuil_lignes: 500000      # au-delà, le lookup en mémoire devient une alerte
  B04:
    max_composants: 40
  B07:
    motif_job: "^J_(ODS|STG|DWH|DTM)_[A-Z0-9_]+$"
  P05:
    actif: false              # désactiver une règle
```
