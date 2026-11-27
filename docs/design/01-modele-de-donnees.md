# Phase A · 01 · Le modèle de données commun

Ce document décrit **ce que le catalogue contient** : les objets, leurs liens et leurs identifiants.
C'est la fondation de tout le reste. Les collecteurs (TMC, TAC, jobs, base) remplissent ce modèle, et les écrans ne lisent que lui.

> **Règle d'or :** aucun écran, aucun calcul de lineage ne doit savoir si une donnée vient de TMC ou de TAC.
>
> **Un client a soit TMC, soit TAC, jamais les deux.** Il n'y a donc **qu'un seul produit** : à l'installation, la configuration indique le type de plateforme, et le connecteur correspondant est activé. Le modèle garde l'objet Plateforme pour rester générique, mais une installation n'en contient normalement qu'une.

## 1. Vue d'ensemble

```
                        ┌──────────────────────────── ORCHESTRATION ────────────────────────────┐
Plateforme ─► Environnement ─► Workspace ─► Plan ─► Étape ─► Task ─► Version d'artefact ─► Artefact
   (TMC|TAC)     (DEV/REC/PROD)                │                 │  └─► Moteur d'exécution
                                               └─► Déclencheur ◄─┘  └─► Surcharge de contexte
                                               └─► Exécution   ◄────┘
                        └────────────────────────────────┬──────────────────────────────────────┘
                                                         │ rapprochement (nom + version)
                        ┌──────────────────────────── CODE TALEND ───────────────────────────────┐
Projet Talend (Git) ─► Job ─► Composant ─► Code Java (tJava, tJavaRow…)
        │               │        └─► Usage de table (lecture / écriture)
        ├─► Routine     └─► Sous-job (tRunJob), Joblet
        └─► Contexte (variables par environnement)
                        └────────────────────────────────┬──────────────────────────────────────┘
                                                         │ rapprochement (nom réel de la table)
                        ┌──────────────────────────── DONNÉES ───────────────────────────────────┐
Base ─► Schéma (couche EDS / STG / DWH…) ─► Table ─► Colonne
                        └────────────────────────────────────────────────────────────────────────┘

LINEAGE : Usage de table (job ↔ table) et Lien de colonne (colonne → colonne), avec une confiance.
```

## 2. L'orchestration

| Objet | Champs principaux | TMC | TAC |
|---|---|---|---|
| **Plateforme** | type (TMC/TAC), nom, région ou URL, version, date de la dernière collecte | Un compte TMC (région) | Une instance TAC |
| **Environnement** | nom, rôle (DEV/REC/PROD), est_référence | Environnement TMC | Une instance TAC = un environnement (paramétrable) |
| **Workspace** | nom, environnement, propriétaire | Workspace TMC | Implicite : un par projet TAC |
| **Moteur d'exécution** | nom, type, cluster, statut | Remote Engine, cluster, Cloud Engine | Job server, serveur virtuel |
| **Artefact** | nom, type (job standard, route, pipeline…), workspace | Artefact | Job référencé par la task (ou artefact Nexus) |
| **Version d'artefact** | numéro, date de publication, publié par, empreinte | Version d'artefact | Version du job dans la task |
| **Task** | nom, workspace, version d'artefact (fixe ou « dernière »), moteur, actif | Task | Task du Job Conductor |
| **Surcharge de contexte** | task, variable, valeur (masquée si mot de passe) | Paramètres de la task | Paramètres de contexte de la task |
| **Plan** | nom, workspace, actif | Plan | Execution plan |
| **Étape de plan** | plan, ordre, condition (toujours / si succès / si échec), tasks en parallèle | Étape | Nœud du plan |
| **Déclencheur** | cible (task ou plan), type (CRON, simple, quotidien, fichier, webhook), expression, fuseau, actif, prochaines exécutions | Schedule et triggers | Trigger (simple, CRON, fichier) |
| **Exécution** | cible, début, durée (pour calculer la **durée habituelle** et l'heure habituelle de fin ; le produit n'affiche pas de statut en temps réel) | Exécutions de task et de plan | `taskLog` (+ Stats & Logs / AMC si activés) |

### 2 bis. Plans : un modèle commun TMC / TAC (vérifié dans la documentation Talend, 27/11/2026)

| Notion | TMC (API Orchestration) | TAC (MetaServlet) | Modèle commun |
|---|---|---|---|
| Ordre | Étapes séquentielles (`chart` → `nextStep`) | Arbre de nœuds parent → enfants | **Étape**, avec un ordre |
| Parallélisme | Toutes les tasks d'une étape démarrent ensemble (`flows`) | Nœud en « exécution parallèle », avec un nombre de tasks simultanées | Étape **parallèle** ou **séquence**, avec un maximum simultané (TAC) |
| Condition de passage | `condition` (ex. `ALL_SUCCEEDED`) | OnOK, OnError, After | **Condition** : si succès, si échec, toujours |
| En cas d'échec | `handlerOnFailure` (tasks ou plans) | Branche OnError | **Gestionnaire d'échec** (tasks ou plans) |
| Task → job | `artifactBase` (version de l'artefact), `artifactId` | Projet, branche, job, version | **Version d'artefact** → job Git |
| Moteur | `runtime` dans la configuration d'exécution | Job server, serveur virtuel | **Moteur** |
| Déclencheurs | `ONCE`, `DAILY`, `WEEKLY`, `MONTHLY`, `CRON`, webhook ; `startTime`, `atTimes`, `atDays`, `timeZone`, `interval` | Triggers simple, CRON, fichier | **Déclencheur**, traduit en français (« du lundi au samedi à 04:30 ») |
| Prochaines exécutions | Simulation d'événements du schedule, ou `POST /orchestration/executables/events/search` | Calculées à partir des triggers | **Prochaines exécutions**, sans rien lancer |

L'écran « Ce qui est planifié » et le schéma « Plan d'exécution » du lineage des jobs ne lisent que ce modèle commun.

## 3. Le code Talend

| Objet | Champs principaux | Source |
|---|---|---|
| **Projet Talend** | nom, dépôt Git, branche de référence, version de Talend | Git (+ `listProjects` côté TAC) |
| **Job** | projet, dossier, nom, version, type, objectif, description, auteur, dates | `.item` et `.properties` |
| **Composant** | job, nom unique (`tMap_1`), type, libellé, catégorie (source, transformation, sortie), actif, paramètres résolus | `.item` |
| **Code Java** | composant ou routine, code source, affectations analysées, appels de routines, variables `globalMap` et `context` | `.item`, `code/routines` |
| **Routine** | projet, nom, méthodes, code | `code/routines` |
| **Sous-job / Joblet** | job appelant, job ou joblet appelé, appel dynamique ou non | `tRunJob`, joblets |
| **Contexte** | projet, groupe, environnement, variable, type, valeur (masquée si mot de passe) | `context/` |
| **Métadonnée de connexion** | projet, nom, type de base, base, schéma (sans identifiants) | `metadata/connections` |

## 4. Les données

| Objet | Champs principaux | Source |
|---|---|---|
| **Base** | nom logique, SGBD, serveur (alias, sans identifiants) | Configuration du client |
| **Schéma** | base, nom, **couche** (Source, ODS, STG, DWH, DTM…) | Export du DBA + correspondance schéma → couche, paramétrée par client |
| **Table** | schéma, nom, type (table, vue), commentaire, nombre de colonnes | Export du DBA |
| **Colonne** | table, nom, type, longueur, nullable, clé primaire, commentaire | Export du DBA |
| **Code SQL de la base** | vue ou procédure, code | Export du DBA |

Les bases, schémas, tables et colonnes sont **partagés entre projets**. Un projet ne possède pas ses tables : il les **utilise**.

## 5. Le lineage

| Objet | Champs principaux |
|---|---|
| **Usage de table** | job, composant, table, mode (lecture, écriture, mise à jour, suppression, appel de procédure), **confiance** |
| **Lien de colonne** | colonne ou champ source → colonne ou champ cible, composant, nature (copie, expression, agrégat, jointure, Java, SQL), expression, **confiance** |
| **Annotation manuelle** | objet visé, auteur, date, contenu (lien déclaré, explication). Conservée entre deux collectes |

**La confiance** est affichée partout. C'est ce qui rend le produit honnête et vendable :

| Niveau | Signification | Exemple |
|---|---|---|
| Certain | Lu directement dans le job | Nom de table en dur dans un `tDBOutput` |
| Résolu | Calculé avec les contextes de l'environnement de référence | `context.schema + ".T_CLIENT"` avec `schema = EDS` en PROD |
| Déduit | Analyse de code (SQL ou Java) | `output_row.NOM = input_row.NOM.trim()` dans un `tJavaRow` |
| Manuel | Déclaré par un expert | Logique d'une procédure stockée |
| Non résolu | Inconnu à l'analyse : affiché comme tel | Nom de table chargé par `tContextLoad` |

## 5 bis. L'enrichissement métier

Le catalogue doit pouvoir être **enrichi par les utilisateurs** : descriptions métier des tables et des colonnes, propriétaires, termes de glossaire.

| Objet | Champs principaux |
|---|---|
| **Description métier** | objet visé (table ou colonne, par sa clé stable), texte, statut (brouillon, validée), auteur, date, source (saisie, import Excel, commentaire de la base) |
| **Terme du glossaire** | nom, définition, synonymes, propriétaire ; relié à des tables et des colonnes |
| **Propriétaire** | personne ou équipe responsable d'une table, d'un projet ou d'un terme |
| **Historique des modifications** | qui a changé quoi et quand (audit) |

Règles :
- Ces données sont **saisies par des personnes** : elles ne sont jamais écrasées par une nouvelle collecte. Elles sont rattachées aux objets par leur **clé stable** (section 7).
- Si une table ou une colonne disparaît de la base, sa description est conservée et signalée « orpheline ».
- Les commentaires existants dans la base (`COMMENT ON TABLE/COLUMN`) servent de point de départ, affichés comme « commentaire technique ».
- Les descriptions validées partent dans l'export OpenMetadata.

## 6. Les rapprochements entre les trois mondes

1. **Task → version d'artefact → job**
   - TAC : direct (la task indique le projet, la branche, le job et la version).
   - TMC : par le nom et la version de l'artefact, qui correspondent au job publié depuis le Studio. Une table de correspondance manuelle couvre les cas où les noms diffèrent (CI/CD, renommage).
2. **Job → table** : nom de table lu dans le composant, puis contextes résolus. On prend en priorité les surcharges de la task de PROD, puis le contexte PROD du projet, puis le contexte par défaut. Le résultat est rapproché des tables de la base.
3. **Colonne → colonne** : schéma de l'Input ou SQL (sqlglot), puis tMap, tJavaRow et les autres composants, puis le schéma de l'Output. Les noms de colonnes Talend sont rapprochés des colonnes de la base.

Chaque rapprochement qui échoue devient un **constat** visible dans la section Santé : artefact sans job, job jamais planifié, table introuvable, colonne non tracée…

## 7. Les identifiants stables

Chaque objet a une clé lisible et stable d'une collecte à l'autre. Elle sert aux comparaisons, aux URL et à l'export OpenLineage :

| Objet | Clé |
|---|---|
| Task | `orch:<plateforme>:<environnement>:task:<id source>` |
| Plan | `orch:<plateforme>:<environnement>:plan:<id source>` |
| Job | `job:<projet>:<dossier>/<nom>` (+ version) |
| Composant | `job:<projet>:<dossier>/<nom>#<tMap_1>` |
| Table | `table:<base>.<schéma>.<table>` |
| Colonne | `table:<base>.<schéma>.<table>.<colonne>` |

## 8. L'historique

Chaque collecte est horodatée (date, source, version de l'outil, statut). On conserve les collectes successives. On peut alors afficher **ce qui a changé** : nouvelle version d'artefact, nouveau job, table qui n'est plus alimentée, horaire modifié…

## 9. Questions ouvertes à valider avec Mehdi

1. Chez les clients TMC, comment les artefacts sont-ils publiés : depuis le Studio, ou par CI/CD (Maven, Nexus) ? Les noms d'artefacts correspondent-ils toujours aux noms de jobs ?
2. Chez les clients TAC, y a-t-il une instance TAC par environnement, ou une seule instance qui distingue les environnements par les serveurs ou des conventions de nommage ?
3. Quelles conventions de nommage des schémas permettent de déduire la couche (EDS, STG, DWH…) ?
4. Les tables Stats & Logs / AMC sont-elles activées chez les clients ? Elles conditionnent les durées détaillées.
