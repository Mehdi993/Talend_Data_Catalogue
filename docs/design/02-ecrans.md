# Phase A · 02 · L'arborescence et les écrans

## 1. L'arborescence

```
/                                   Accueil (toutes plateformes)
/recherche?q=…                      Recherche globale
/bases                              Bases et tables (catalogue partagé)
/bases/<base>/<schéma>/<table>      Fiche table
/admin                              Connexions, collectes, utilisateurs, correspondances

/projets/<projet>                   Vue d'ensemble du projet
/projets/<projet>/orchestration     Plans, tasks, planning de la nuit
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
- **En-tête** : plateformes connectées (TMC, TAC), date de la dernière collecte, alerte si une collecte a échoué.
- **La nuit dernière** : plans exécutés, en échec et en retard, avec la durée totale.
- **Les projets** : une carte par projet avec le nombre de jobs, de tasks et de tables, un indicateur de santé et la couverture du lineage.
- **À surveiller** : les 5 constats les plus graves, tous projets confondus.

### Orchestration du projet (le planning de la nuit)
- **Frise horaire** de 18:00 à 08:00 : une barre par plan, positionnée à son heure de déclenchement, de la longueur de sa durée moyenne, colorée selon le statut de la dernière exécution.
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
- **Un graphe en colonnes** : Plans → Tasks → Jobs → Tables sources → Tables cibles.
- On **déplie** un nœud pour descendre d'un niveau : une table affiche ses colonnes, un job ses composants.
- On **part de n'importe quel nœud** et on choisit amont, aval ou les deux.
- **Filtres** : environnement, couche (EDS → DWH), niveau de confiance.
- **Panneau de détail** à droite pour le nœud sélectionné.

### Fiche table
- Base, schéma, **couche**, colonnes (type, clé, commentaire).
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
| Manager | « Où en est notre parc Talend ? Quels sont les risques ? » | Accueil → Santé |

## 4. Les écrans maquettés en phase A

1. Accueil
2. Planning de la nuit (orchestration du projet)
3. Lineage de bout en bout
4. Fiche job avec le code Java
5. Fiche table avec la fraîcheur

Ils sont maquettés avec des données fictives mais réalistes, à remplacer par les vraies données du pilote TMC.

**Maquettes cliquables** : https://claude.ai/artifact/5jApxw7BpHmr1KPgQrCgef (mode Play pour naviguer d'un écran à l'autre).
