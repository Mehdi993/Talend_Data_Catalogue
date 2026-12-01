# DESIGN.md : le design de l'application

Ce document décrit le **design réel de l'application** (`noyau/static/noyau/style.css`, gabarits Django). Il remplace, depuis le 30/11/2026, le design des maquettes V2 : Mehdi a indiqué que les maquettes ne sont pas une règle et qu'il attend un design moderne proposé en expert. Les maquettes V2 (`maquettes/project/V2*.dc.html`) restent une **référence fonctionnelle** (contenu des écrans, § 6), pas visuelle.

## 1. Les principes

- **Documenter, pas surveiller.** Aucun statut d'exécution (succès, échec, durée réelle). On montre ce qui est **prévu**.
- **Une question par écran**, et l'Accueil répond à « que dois-je regarder ? ».
- **Chaque chiffre est cliquable** et ouvre la liste filtrée correspondante.
- **La couleur porte un sens** : l'accent indigo pour l'interaction (liens, sélection, focus), les couleurs de statut et de note pour les constats. Le reste est neutre.
- **Interface en français**, vocabulaire de la data governance. **Noms techniques en chasse fixe.**
- **Rien n'est chargé depuis Internet** : polices du système, icônes dessinées en SVG dans la page, pas de bibliothèque JavaScript.
- Accessibilité : `aria-current` (menu, onglets), `aria-pressed` (filtres), `role="search"`, focus visible, contraste du texte au moins AA.

## 2. Les jetons (variables CSS, définies une seule fois dans `:root`)

### Encre et surfaces

| Variable | Valeur | Usage |
|---|---|---|
| `--encre` | `#0F172A` | Titres, chiffres clés, barre latérale |
| `--texte` / `--texte-2` | `#1E293B` / `#334155` | Texte courant, texte secondaire fort |
| `--libelle` / `--aide` | `#64748B` / `#94A3B8` | Libellés, aides, compteurs |
| `--fond` | `#F5F7FB` | Fond de page |
| `--surface` / `--surface-2` | `#FFFFFF` / `#F8FAFC` | Cartes ; en-têtes de tableau, champs au repos |
| `--neutre` / `--selection` | `#F1F5F9` / `#F5F7FF` | Pastille neutre, séparateurs ; survol de ligne |
| `--bord` / `--bord-fort` / `--bord-champ` | `#E5E9F0` / `#D5DBE5` / `#CBD5E1` | Cartes ; puces ; champs |

### Accent et statuts

| Variable | Valeur | Usage |
|---|---|---|
| `--accent` / `--accent-fonce` | `#4F46E5` / `#3730A3` | Liens, onglet actif, puce active, bouton principal, focus |
| `--accent-fond` / `--accent-bord` | `#EEF2FF` / `#C7D2FE` | Recommandation (« Correction »), pastille info, pictogrammes |
| `--ok`, `--ok-fond` | `#047857`, `#ECFDF5` | Job qui tourne, validé |
| `--attention`, `--attention-fond`, `--attention-bord` | `#92400E`, `#FFFBEB`, `#F59E0B` | Alerte, « Pourquoi c'est un problème », écart avec Git |
| `--probleme`, `--probleme-fond`, `--rouge` | `#B91C1C`, `#FEF2F2`, `#DC2626` | Erreur, sécurité |

### Notes A à E

| Note | Couleur | Sens |
|---|---|---|
| A | `#059669` | Conforme |
| B | `#65A30D` | Correct |
| C | `#D97706` | À améliorer |
| D | `#EA580C` | Risqué |
| E | `#DC2626` | Critique |

Pastille : carré arrondi, lettre blanche en gras (22 px dans les listes, 32 px pour une moyenne ou une catégorie, 68 px en tête d'analyse).

### Couches de données (pour Données et Lineage, à venir)

Source `#334155` sur `#F1F5F9` · ODS `#0F766E` sur `#E0F2F0` · DWH `#4338CA` sur `#ECEBFC` · Datamart `#B45309` sur `#FDF1DC`.

## 3. La typographie

- **Segoe UI Variable** (Windows), repli Segoe UI, IBM Plex Sans, police du système. Chasse fixe : **Cascadia Mono**, repli IBM Plex Mono, Consolas.
- Texte courant 14 px, interligne 1,55. Titre de page 24 px, graisse 650, approche −0,015 em. Titre de carte 15 px, 650. Chiffre clé 26 px, 700. Libellés de section, d'en-tête de tableau et de groupe de filtres : 10,5 à 11 px, capitales, espacement 0,08 em, 650.

## 4. La mise en page

- **Barre latérale** sombre (`--encre`), 232 px, fixe : logo (dégradé indigo) et nom du client, menu avec icônes (Accueil · Données · Jobs · Orchestration · Lineage, entrée active sur fond `#1E293B` avec un trait indigo à gauche), puis en bas « Sources lues » (TMC et date, Git, branche et date, « Lecture seule »).
- **Barre haute** blanche translucide, collante : **recherche globale** (loupe, raccourci **Ctrl K** ou « / ») et **périmètre** en un seul bloc « ENV. ▾ │ PROJET ▾ ».
- **Contenu** : largeur maximale 1320 px, marges 28 px, cartes espacées de 14 à 16 px.
- **Écran étroit** (moins de 1020 px) : la barre latérale devient un bandeau horizontal, la recherche prend toute la largeur, les groupes de filtres s'empilent, les tableaux défilent dans leur carte ; sous 560 px, deux chiffres clés par ligne.

## 5. Les composants

| Composant | Description |
|---|---|
| Carte | Fond blanc, bordure `--bord`, rayon 12 px, ombre très légère ; au survol (si cliquable), bordure `--accent-bord` et ombre plus marquée. |
| Chiffre clé | Pictogramme (carré indigo clair), chiffre 26 px, libellé 12,5 px. Toujours cliquable. |
| Signal (Accueil) | Carte avec bordure gauche de 3 px (rouge, ambre ou indigo selon la gravité), pictogramme, catégorie en capitales, chiffre, phrase, lien « Voir … → ». |
| Barre de filtres | Une carte par écran ; un groupe par ligne : libellé en capitales à gauche (130 px), puces à droite. Le filtre actif par règle s'y affiche avec « retirer ce filtre ». |
| Puce de filtre | Rayon 8 px, bordure `--bord-fort`, compteur gris ; active : fond `--accent`, texte blanc. `aria-pressed`. |
| Pastille | Rayon 6 px, fond teinté et liseré de la couleur du statut (ok, attention, problème, info). |
| Onglets | Libellé 500, onglet actif en indigo souligné de 2 px ; onglet pas encore disponible grisé. |
| Tableau | En-tête en capitales 11 px sur `--surface-2`, lignes séparées par `--neutre`, survol `--selection`. |
| Constat | Bordure gauche de 3 px selon la gravité, code de la règle en chasse fixe, titre, « Pourquoi c'est un problème » (ambre), « Correction » (indigo). |
| Champ de recherche | Rayon 9 px, loupe à gauche ; au focus, bordure indigo et halo `--accent-fond`. |
| Accordéon | `details` HTML, chevron qui pivote, sans JavaScript. |
| Icônes | Traits de 1,8 px, 18 px, dessinées dans `base.html` (`<symbol>`), aucune bibliothèque. |

## 6. Les écrans des maquettes V2 (référence fonctionnelle)

Ce que chaque écran doit montrer, d'après les maquettes V2. L'aspect visuel suit les § 1 à 5 ci-dessus. Déjà construits (30/11/2026) : Accueil (en vue d'ensemble), Jobs (liste et Analyse du projet), Fiche job (Résumé, Flux, Analyse), Orchestration (Ce qui est planifié, Audit), Recherche globale.

### 1. Accueil (`V2Accueil.dc.html`)
- Sous-titre : plateforme, environnement, périmètre, heure de lecture (« lu aujourd'hui à 13:45, sans rien exécuter »). Titre « Plateforme Talend du Groupe Distrib ». Grande recherche.
- **Barre de périmètre** : Environnement (PROD, RECETTE, DEV), Workspace TMC, Projet Talend (la liste suit le workspace), « Tout afficher ». Note : le code vient de Git, l'environnement change tasks, horaires, versions et contextes ; un workspace peut contenir plusieurs projets.
- Tous les blocs suivent le périmètre :
  - **chaîne de données** : sources, tables ODS, DWH et datamarts, nombre de jobs entre les couches ;
  - **ligne d'orchestration** : plans planifiés, tasks, prochain plan, jobs déployés en retard sur Git ;
  - **« Ce que le code Java révèle »** : règles métier, données personnelles, valeurs en dur, blocs Java ;
  - **« Qualité des jobs »** : note moyenne, répartition A à E, règles les plus enfreintes ;
  - **« Depuis la dernière lecture »** : changements étiquetés Version, Table, Horaire, Doc, Job ;
  - **cartes projet**, cliquables pour filtrer.

### 2. Données (`V2Donnees.dc.html`), trois onglets
**Mise en œuvre (01/12/2026)** : un seul écran pour l'instant, le catalogue des tables. Trois chiffres clés, barre de filtres (recherche, schéma, signal), tableau Table · Schéma · Colonnes · Lignes estimées · Écrite par · Lue par ; vue « Citées par un job, absentes de la base » avec la raison et les jobs. La fiche table reprend la mise en page de la fiche job (fil d'Ariane, titre en chasse fixe, cartes empilées) ; le code SQL d'une vue est replié (`.code-sql`). Couches, descriptions saisies et onglets Données personnelles et Glossaire restent à faire.

- **Catalogue des tables** (onglet par défaut), en liste et détail :
  - **à gauche** : filtres par couche (Toutes, Source, ODS, DWH, Datamart) et par signal (Sans description, Données perso., Jamais relue, Aucun job), avec leurs compteurs. Les tables sont groupées par couche (nom, nombre de colonnes, description, pastilles). En bas, « Exporter le catalogue (Excel, OpenMetadata) ». **Pas d'import.**
  - **à droite**, la table choisie :
    - nom, couche, base et lien « Fiche complète » ;
    - description métier modifiable : « Modifier » ou « Ajouter une description », puis « Valider (steward) » ;
    - statut de la description, data steward, job qui l'alimente, mise à jour prévue, part des colonnes décrites ;
    - liste des colonnes, avec filtres (Toutes, À rédiger, Données perso., À valider) et recherche. Chaque description se modifie en ligne (icône ✎). Statuts : Validée, Proposée à valider, Héritée de la source, Saisie à valider, Proposée par vous, Validée à l'instant, À rédiger.
  - **Circuit** : un contributeur propose, le steward valide. La table modifiée porte la pastille « modifiée par vous ».
- **Glossaire métier** :
  - chaque terme affiche sa définition, son statut (validée, à valider, à rédiger) et son responsable ;
  - en regard, les **règles trouvées dans le code** (RM-01…) avec le job concerné, et les colonnes reliées ;
  - un encadré **« Écart avec le code »** apparaît quand le code ne fait pas ce que dit la définition (exemple : la définition déduit les retours, le code les exclut) ;
  - filtres : Tous, Écart avec le code, À valider, À rédiger.
- **Données personnelles** :
  - chiffres clés : colonnes concernées, données qui sortent du SI, données sans purge, données à confirmer par le DPO ;
  - tableau : donnée et catégorie, chemin de la source au DWH, ce que le code en fait, conservation et sortie du SI, statut et mode de repérage ;
  - filtres : Toutes, Sortent du SI, À confirmer.

### 3. Fiche table (`V2FicheTable.dc.html`), exemple DWH.FAIT_VENTES
- En-tête : nom, pastilles (couche, description validée, données personnelles), description métier, grain, clé, volume, origine de la structure (fichier SQL et date).
- **Aperçu** :
  - à gauche : « À savoir avant d'utiliser cette table », les règles trouvées dans le code (RM-01 à RM-04, dont l'écart avec le glossaire sur les retours) ; puis « D'où viennent les données, où elles vont » (sources → ODS → cette table → utilisée par) ;
  - à droite :
    - **responsables** : propriétaire, data steward, contact technique, classification, termes métier ;
    - **mise à jour prévue** : job ← task ← plan, étape, mode d'écriture, version déployée contre Git ;
    - **documentation des colonnes** : bouton « Reprendre les descriptions de ODS.VENTES » (héritage).
- **Colonnes** : filtres Toutes, Transformées, Copiées, Données personnelles, Sans description. Pour chaque colonne : description, origine, transformation et emplacement dans le code, confiance (Certain, Résolu (contexte), Déduit du Java, Manuel).
- **Utilisation** : jobs qui écrivent ou lisent la table (heure, plan, colonnes utilisées, alerte si des données personnelles sortent), « Si cette table change » (impact aval) et colonnes jamais lues.

### 4. Jobs (`V2Jobs.dc.html`)
- Trois cartes d'alerte cliquables : versions en retard sur Git, job non planifié qui exporte des données personnelles, copie probable d'un autre job.
- Filtres :
  - **par couche** : Source → ODS, ODS → DWH, DWH → Datamart, Export, Technique ;
  - **par signal** : Code Java, Règles métier, Données personnelles, Version en retard sur Git, Jamais planifié, Note D ou E ;
  - **tri** : Prochaine exécution, Note la pire d'abord, Nom. Plus une recherche.
- Colonnes : Job et ce qu'il fait (dossier), Couche, Quand il tourne (plan et heure, sous-job appelé par tRunJob, ou jamais planifié), Version (déployée contre Git), Ce que le code contient (blocs Java, règles métier, données personnelles), Note.

### 5. Fiche job (`V2FicheJob.dc.html`), exemple J_DWH_FAIT_VENTES : le cœur du produit
- Onglets : Résumé, Flux, **Code Java : analyse** (onglet par défaut), Analyse, Lineage. **Remplacé le 30/11/2026** (`DECISIONS.md` § 0) : onglet Code Java retiré, la fiche ouvre sur le Résumé avec une description générée. Les tables lues et écrites mènent à la fiche table.
- **Code Java : analyse** :
  - blocs isolés : tJavaRow_1, tMap_1, tJava_1, routine Nettoyage.normaliserTelephone ;
  - chaque ligne est annotée : règle métier (RM-01…), donnée personnelle, valeur en dur, variable partagée (`globalMap`, `context`), risque, contrôle qualité ;
  - liste des constats cliquable, qui surligne les lignes concernées ;
  - lineage déduit du code, colonne par colonne.
- **Analyse** : constats par catégorie (fiabilité, performance, bonnes pratiques, sécurité, documentation) et note (exemple : 64, C).

### 6. Orchestration (`V2Orchestration.dc.html`) : « Ce qui est planifié »
- Les plans, triés par prochaine exécution, en accordéon :
  - chaque **plan** se déplie en **étapes** ;
  - chaque étape indique son mode (parallèle ou seule), sa condition et sa gestion des échecs ;
  - chaque étape se déplie en **tasks** : artefact cliquable vers la fiche job, version (écart avec Git en orange), moteur.
- Un encadré explique la chaîne plan → étape → task → artefact → job. En bas, les tasks planifiées hors plan. **Pas de frise de 24 heures.**

### 7. Lineage des données (`V2Lineage.dc.html`) : « D'où vient la donnée ? »
- Onglets « Données | Jobs ».
- **Mode focus** sur une colonne : seules les colonnes de son chemin s'affichent, le reste est résumé en « + N autres colonnes », dépliables.
- **Vue d'ensemble** pour les grandes tables.
- **Navigation** :
  - recherche avec suggestions ;
  - boutons **Amont** (« d'où ça vient »), **Aval** (« où ça va ») et **Les deux** ;
  - option « afficher les jobs sur le chemin » ;
  - tables déplaçables par leur en-tête, déplacement du fond et zoom.
- **Panneau de détail** : étapes de transformation, code Java correspondant, lien « Fiche de la table ».

### 8. Lineage des jobs (`V2LineageJobs.dc.html`)
- **Mode « Plan d'exécution »** (par défaut) : schéma plan → étapes → tasks → artefacts, avec le mode parallèle ou séquence et le gestionnaire d'échec. Plans proposés : PL_NUIT_VENTES, PL_REFERENTIEL, PL_FLUX_FOURNISSEURS.
- **Mode données** : graphe des jobs coloré par plan, nœuds déplaçables (comme dbt).
  - **clic sur un lien** : table transmise, job qui l'écrit et job qui la lit, dépendance entre plans ;
  - **clic sur un job** : son détail ;
  - filtre Amont / Aval.

## 7. Les données d'exemple (cohérentes entre écrans)

- Client fictif : Groupe Distrib.
- Projets : VENTES_DWH (48 jobs), REFERENTIEL (42), FINANCE (57), STOCKS (39), soit 186 jobs. Workspaces : Ventes (VENTES_DWH, REFERENTIEL), Finance, Supply (STOCKS). Environnements : PROD, RECETTE, DEV.
- Tables vedettes :
  - ODS.VENTES ;
  - DWH.FAIT_VENTES (200 colonnes, 16 décrites, 141 jamais lues) ;
  - DWH.DIM_PRODUIT, DWH.DIM_CLIENT ;
  - DTM.CA_MENSUEL, DTM.MARGE_JOUR (nouvelle).
- Jobs vedettes : J_ODS_VENTES, J_DWH_FAIT_VENTES (déployé en 0.3, Git en 0.4, note C 64), J_DTM_CA_MENSUEL, J_STK_CALCUL, J_FIN_MARGE, J_BI_EXPORT_VENTES, J_TEST_EXPORT_CLIENTS.
- Plans : PL_NUIT_VENTES (étape 1 à 02:00, étape 2 vers 02:31, étape 3 vers 02:50), PL_REFERENTIEL (23:30), PL_STOCKS (04:30), PL_FINANCE (05:15), PL_EXPORT_BI (06:30), PL_WEB_HORAIRE, PL_CLOTURE_JOUR, PL_FLUX_FOURNISSEURS (webhook).
- Règles métier extraites du code :
  - RM-01 : TTC = HT × (1 + TVA / 100) ;
  - RM-02 : remise plafonnée à 30 % ;
  - RM-03 : canal WEB si le code magasin commence par « WEB » ;
  - RM-04 : retours exclus ;
  - RM-05 : téléphone au format +33.
- Personnes fictives : N. Trabelsi (steward ventes), A. Haddad (produit), F. Morel (contrôle de gestion), S. Ben Ali (équipe Talend).

## 8. Ce qui n'est pas encore maquetté

- La page de résultats de la recherche : construite le 30/11/2026 (jobs, tables, procédures, plans, tasks, artefacts).
- L'administration : connexions TMC ou TAC, fichier SQL, dépôt Git, collectes, utilisateurs et rôles.
