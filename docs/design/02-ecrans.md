# Phase A · 02 · L'arborescence et les écrans

> **Mise à jour du 27/11/2026 (version 2)** : le produit **documente**, il ne surveille pas. Les statuts d'exécution sont retirés (c'est le rôle de TMC ou de TAC). Le menu passe à 5 entrées : **Accueil · Données · Jobs · Orchestration · Lineage**. « Catalogue » est abandonné : dans le monde data, ce mot désigne les données, pas les jobs. Le détail est au §5.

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


## 5. Version 2 : le menu et les huit écrans (27/11/2026)

| Menu | Écran | Ce qu'on y trouve |
|---|---|---|
| Accueil | Accueil | Chaîne Sources → ODS → DWH → Datamarts, ce que le code Java révèle, qualité, changements depuis la dernière lecture |
| Données | Catalogue des tables | Toutes les tables et leurs colonnes, regroupées par couche. À gauche la liste (filtres couche, sans description, données personnelles, jamais relue, aucun job) ; à droite la table choisie avec sa description et toutes ses colonnes. **On y ajoute et modifie les descriptions** (proposer, puis valider par le steward), et on importe ou exporte en Excel |
| Données | Glossaire métier | Chaque terme confronté aux règles trouvées dans le code Java ; un **écart** est signalé quand le code ne fait pas ce que dit la définition |
| Données | Données personnelles | Inventaire : chemin de la donnée de la source au datamart, traitement dans le code, conservation (purge trouvée ou non), sortie du SI par un export, statut DPO |
| Données | Fiche table | Aperçu (description validée, règles à connaître, responsables, mise à jour prévue par job → task → plan), Colonnes (description, origine, transformation, confiance), Utilisation (jobs, impact, colonnes jamais lues) |
| Jobs | Liste des jobs | Couche, quand il tourne (plan, sous-job tRunJob, jamais planifié), version déployée contre Git, contenu du code (blocs Java, règles métier, données personnelles), note A à E |
| Jobs | Fiche job | Le cœur du produit : analyse du code Java, règles métier, données personnelles, valeurs en dur, analyse qualité |
| Orchestration | Ce qui est planifié | Plans triés par prochaine exécution, dépliables en étapes et tasks avec leur artefact |
| Lineage | Données et Jobs | Lineage colonne par colonne ; vue des jobs avec le plan d'exécution |

**Choix de data governance retenus**

- **Héritage des descriptions** : une colonne copiée à l'identique (lineage certain) peut reprendre la description de sa colonne d'origine. Elle reste marquée « héritée » jusqu'à validation par le steward. C'est déterministe, sans IA.
- **Glossaire confronté au code** : les règles extraites du Java (RM-01…) sont reliées aux termes. Un écart entre la définition et le code est un constat, pas une correction automatique.
- **Signaux de gouvernance** dans les listes : table écrite mais jamais relue, table du fichier SQL sans aucun job, job jamais planifié, copie probable d'un autre job, version déployée en retard sur Git, données personnelles qui sortent du SI.
- **« Mise à jour prévue »** vient de la planification (plans et déclencheurs), jamais d'un suivi d'exécution.
- Le bouton « reprendre les descriptions » écrit dans **la base du catalogue**, jamais dans TMC, TAC ou les bases du client.

**Écrans de la version 2** : page « Version 2 · documentation » des maquettes, dans l'ordre du menu (1 Accueil, 2 Données, 3 Fiche table, 4 Jobs, 5 Fiche job, 6 Ce qui est planifié, 7 Lineage des données, 8 Lineage des jobs).
