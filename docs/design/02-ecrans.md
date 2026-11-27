# Phase A · 02 · L'arborescence et les écrans

> **Mise à jour du 27/11/2026 (version 2)** : le produit **documente**, il ne surveille pas. Les statuts d'exécution sont retirés (c'est le rôle de TMC ou de TAC). Le menu passe à 4 entrées : **Accueil, Orchestration, Lineage, Catalogue**. Le lineage est **orienté données** (Source → ODS → DWH → DTM, colonne par colonne) ; l'orchestration y apparaît en contexte (jobs sur le chemin, task/plan/heure dans le panneau) et a son propre onglet (journée type, carte du projet). Les écrans v2 maquettés : Accueil, Orchestration (journée type), Lineage des données. La fiche job et la fiche table restent à repasser en v2.

## 1. L'arborescence

```
/                                   Accueil (toutes plateformes)
/recherche?q=…                      Recherche globale
/bases                              Bases et tables (catalogue partagé)
/bases/<base>/<schéma>/<table>      Fiche table
/admin                              Connexions, collectes, utilisateurs, correspondances

/projets/<projet>                   Vue d'ensemble du projet
/projets/<projet>/carte             Carte du projet (plan → task → artefact → table → colonnes)
/projets/<projet>/orchestration     Plans, tasks, planning sur 24 heures
/projets/<projet>/plans/<plan>      Fiche plan
/projets/<projet>/tasks/<task>      Fiche task
/projets/<projet>/jobs              Liste des jobs
/projets/<projet>/jobs/<job>        Fiche job (flux, code Java, tables, lineage colonne)
/projets/<projet>/tables            Tables utilisées par le projet
/projets/<projet>/lineage           Lineage de bout en bout
/projets/<projet>/impact            Analyse d'impact
/projets/<projet>/sante             Santé et constats
```

Un sélecteur d'**environnement** (PROD par défaut) est présent en haut de chaque page projet. Il détermine les tasks, les horaires et les valeurs de contexte affichés.

## 2. Les écrans principaux

### Accueil
- **En-tête** : la plateforme du client (TMC **ou** TAC), date de la dernière collecte, alerte si une collecte a échoué.
- **Les dernières 24 heures** : exécutions réussies, en échec et bloquées, et les tables qui n'ont donc pas été mises à jour.
- **Les projets** : une carte par projet avec le nombre de jobs, de tasks et de tables, un indicateur de santé et la couverture du lineage.
- **À surveiller** : les 5 constats les plus graves, tous projets confondus.

### Carte du projet
- Un **arbre dépliable** de tout le projet : plan → étape → task → artefact et job → tables alimentées → colonnes.
- Pour chaque ligne : type, horaire, version d'artefact (avec l'écart Git), détail, état.
- Boutons « Tout déplier », « Tout replier » et « Voir en graphe » (vers le lineage).

### Orchestration du projet (le planning sur 24 heures)
- **Frise horaire de 00:00 à 24:00** : les jobs peuvent tourner à toute heure. Une barre par exécution, positionnée à son heure de déclenchement, de la longueur de sa durée, colorée selon le statut. Les plans récurrents (toutes les heures…) affichent une barre par exécution.
- Un repère **« maintenant »** sépare ce qui a tourné de ce qui est à venir (pointillés). Navigation jour par jour.
- **Liste des plans** : déclencheur en clair (« tous les jours à 02:00 »), prochaine exécution, dernière exécution, durée moyenne, tendance.
- **Tasks hors plan** et **tasks jamais planifiées**.

### Fiche plan
- Les étapes en graphe : étape 1 → étape 2 (si succès) → étape 3, avec les tasks parallèles côte à côte.
- Pour chaque task : l'artefact et sa version, le job, et **les tables qu'elle alimente**.
- L'historique des exécutions (durée, statut) sur 30 jours.

### Fiche task
- Environnement, workspace, moteur, déclencheurs.
- Artefact : nom, version déployée, date de publication, **écart avec Git** si la version déployée n'est pas la dernière.
- Surcharges de contexte (mots de passe masqués).
- Tables lues et écrites (issues du job).

### Fiche job
- **En-tête** : projet, dossier, version, objectif, tasks et plans qui le lancent, horaires.
- **Flux** : le graphe des composants, déplaçable (comme le prototype).
- **Tables** : lues et écrites, avec le mode et la confiance.
- **Code Java** : chaque tJava, tJavaRow et routine appelée, avec le code coloré, les affectations comprises (`output_row.X ← input_row.Y`) et le schéma des dépendances.
- **Lineage colonne** : comme le prototype, enrichi du Java et du SQL.
- **Constats** du job.

### Lineage de bout en bout (le cœur du produit)
- **En plein écran, dans l'esprit de la documentation dbt** : un graphe de gauche à droite, des nœuds colorés par couche (EDS, STG, DWH), les jobs en blanc, des liens courbes.
- **Cliquer sur un nœud** allume son amont et son aval et efface le reste. Une barre de sélection (`+TABLE+`, amont, aval, les deux) pilote le graphe.
- Affichage par couches : tables et jobs, puis on ajoute les plans et tasks, puis les colonnes.
- On **déplie** un nœud pour descendre d'un niveau : une table affiche ses colonnes, un job ses composants.
- On **part de n'importe quel nœud** et on choisit amont, aval ou les deux.
- **Filtres** : environnement, couche (EDS → DWH), niveau de confiance.
- **Panneau de détail** à droite pour le nœud sélectionné.

### Fiche table
- Base, schéma, **couche**, colonnes (type, clé, commentaire).
- **Description métier** de la table et de chaque colonne, modifiable : propriétaire, termes du glossaire, statut (brouillon ou validée), commentaire technique de la base à côté.
- **Alimentée par** : job → task → plan, avec l'heure. On en déduit la **fraîcheur** (« mise à jour chaque nuit vers 02:15, dernière fois aujourd'hui 02:17 »).
- **Lue par** : les jobs en aval.
- **Lineage de chaque colonne** : origine et transformations.

### Analyse d'impact
- On choisit une table, une colonne ou un job.
- On obtient tout ce qui est touché en aval : jobs, tables, colonnes, tasks et plans, avec leurs horaires.
- Le résultat s'exporte en liste, pour une demande de changement.

### Santé
- Les constats par catégorie (fiabilité, performance, qualité, documentation, lineage) et par gravité.
- Les rapprochements qui échouent : artefact sans job, job jamais planifié, table introuvable, colonne non tracée.

### Administration
- Connexions : plateformes TMC ou TAC (sans secret affiché), dépôts Git, exports de base.
- Correspondances : schéma → couche, artefact → job, annotations manuelles.
- Collectes : historique, lancement manuel, journal des erreurs.
- Utilisateurs et rôles (v2).

## 3. Les parcours par profil

| Profil | Question type | Parcours |
|---|---|---|
| Développeur Talend | « Si je modifie ce job, qu'est-ce que je casse ? » | Fiche job → Analyse d'impact |
| Développeur Talend | « Que fait ce tJavaRow écrit il y a 3 ans ? » | Fiche job → Code Java |
| Exploitation | « Qu'est-ce qui a échoué cette nuit, et qu'est-ce que ça bloque ? » | Accueil → Planning de la nuit → Fiche plan |
| Exploitation | « Quelle task alimente cette table, et à quelle heure ? » | Recherche → Fiche table → Alimentée par |
| Métier et data | « D'où vient le chiffre d'affaires du DWH ? Est-il à jour ? » | Recherche → Fiche table → Lineage colonne + fraîcheur |
| Métier et data | « Je veux documenter le sens de cette colonne » | Fiche table → Modifier la description |
| Manager | « Où en est notre parc Talend ? Quels sont les risques ? » | Accueil → Santé |

## 4. Les écrans maquettés en phase A

1. Accueil
2. Planning sur 24 heures
3. Lineage de bout en bout (plein écran, interactif)
4. Fiche job avec le code Java
5. Fiche table avec la fraîcheur et les descriptions métier
6. Carte du projet (arbre dépliable)

Ils sont maquettés avec des données fictives mais réalistes, à remplacer par les vraies données du pilote TMC.

**Maquettes cliquables** : https://claude.ai/artifact/5jApxw7BpHmr1KPgQrCgef (mode Play pour naviguer d'un écran à l'autre).
