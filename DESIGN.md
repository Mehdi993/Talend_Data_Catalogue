# DESIGN.md : le design validé

Ce document décrit le design **validé** de la page « Version 2 · documentation » des maquettes (`maquettes/project/V2*.dc.html`, publiée sur https://claude.ai/artifact/5jApxw7BpHmr1KPgQrCgef). Les valeurs viennent directement des fichiers. En cas de doute, **le fichier de maquette fait foi**.

## 1. Les principes

- **Documenter, pas surveiller.** Aucun statut d'exécution (succès, échec, durée réelle). On montre ce qui est **prévu** : « mise à jour prévue chaque nuit vers 02:31 ».
- **Une question par écran.** Une liste ou un graphe, plus un panneau de détail.
- **Les couleurs sont réservées** aux couches de données (Source, ODS, DWH, Datamart) et aux statuts. Le reste est neutre.
- **Interface en français**, vocabulaire de la data governance (amont, aval, data steward, glossaire).
- **Noms techniques en police à chasse fixe** (tables, colonnes, jobs, plans, code).
- Chaque élément cliquable mène quelque part : table → fiche table, job → fiche job, plan → orchestration.
- Accessibilité : `aria-label`, `aria-pressed` sur les filtres, `aria-current` sur l'onglet et la page actifs, `role="tab"` sur les onglets.

## 2. Les couleurs

### Neutres

| Rôle | Couleur |
|---|---|
| Texte principal, onglet actif, bouton principal, carte sombre | `#172033` |
| Texte secondaire fort | `#3A4556` |
| Texte secondaire, libellés | `#5B6577` |
| Texte tertiaire, aide, pied de tableau | `#8A94A6` |
| Fond de page | `#F6F7F9` |
| Fond d'en-tête de tableau, pied de carte | `#FAFBFC` |
| Pastille neutre, fond de sélection | `#EEF1F5` (sélection de ligne `#F3F5F9`) |
| Bordure de carte et de séparation | `#E3E7EE` (lignes de tableau `#EEF1F5`) |
| Bordure de filtre (puce) | `#D5DAE2` |
| Bordure de champ de saisie | `#C9D0DB` |
| Fond de carte | `#FFFFFF` |

### Liens et information

| Rôle | Couleur |
|---|---|
| Lien | `#2453C9`, au survol `#173A94` |
| Fond d'information (règle métier, « héritée », « modifiée par vous ») | `#E8EEFB` avec texte `#173A94` |
| Zone en cours d'édition | fond `#F5F8FE`, bordure `#B9CCF2`, champ actif `#2453C9` |
| Carte sombre « Ce que le code Java révèle » | fond `#172033`, texte `#C9D2E3`, lien `#9FC0FF` |

### Couches de données (couleur forte / fond clair)

| Couche | Texte ou plein | Fond clair |
|---|---|---|
| Source | `#3A4556` | `#EEF1F5` |
| ODS | `#0F766E` | `#E0F2F0` |
| DWH | `#4338CA` | `#ECEBFC` |
| Datamart (DTM) | `#B45309` | `#FDF1DC` |
| Export (liste des jobs) | `#334155` | `#E2E8F0` |
| Technique (liste des jobs) | `#5B6577` | `#EEF1F5` |

Sur l'accueil, les cartes ODS, DWH et Datamart sont pleines (fond de la couleur forte, texte blanc).

### Statuts

| Statut | Texte | Fond | Usage |
|---|---|---|---|
| Validé, confirmé | `#1D6B42` | `#E3F3EA` | Description validée, confirmé par le DPO |
| À valider, attention | `#7A4800` | `#FDF1DC` | À valider, version en retard sur Git, valeurs en dur |
| Écart avec le code | `#5C3A00` | `#FDF1DC` ou `#FFF8EB`, bordure `#EFCB8A` | Glossaire contre code Java |
| Donnée personnelle, à rédiger, problème | `#8A2727` | `#FBE9E9` | PII, sans description, aucun job |
| Rouge fort | `#C23B3B` | | Note E, alerte données personnelles |

### Notes de qualité A à E

| Note | Pastille (liste des jobs) | Barre de répartition (accueil) |
|---|---|---|
| A | `#1D7A4A` | `#1D7A4A` |
| B | `#4E9A6E` | `#6BAF8A` |
| C | `#B7860B` | `#D9A441` |
| D | `#C2611F` | `#D97C3E` |
| E | `#C23B3B` | `#C23B3B` |

Pastille : carré de 30 px, rayon 8 px, lettre blanche en gras. Seuils : A ≥ 90, B 75 à 89, C 60 à 74, D 40 à 59, E < 40 (score = 100 − 8 par erreur − 4 par alerte − 1 par info, voir `docs/design/03-regles-analyse.md`).

## 3. La typographie

- **IBM Plex Sans** (400, 500, 600, 700) pour toute l'interface, repli `'Segoe UI', sans-serif`.
- **IBM Plex Mono** (400, 500) pour les noms techniques et le code.
- Chargées depuis Google Fonts dans les maquettes. Dans le produit, les **embarquer localement** (installation hors ligne chez le client).

| Élément | Taille | Graisse |
|---|---|---|
| Texte courant | 14 px, interligne 1,5 | 400 |
| Titre de page (h1) | 24 à 28 px | 700 |
| Titre de carte (h2) | 15 à 17 px | 600 |
| Libellé de section en capitales | 11 à 12 px, espacement 0,05 em | 600 |
| En-tête de tableau | 12 px | 600 |
| Pastilles, aides | 11,5 à 12,5 px | 400 |
| Chiffres clés | 20 à 24 px | 700 |

## 4. La mise en page

- **En-tête** blanc, hauteur 60 px, bordure basse `#E3E7EE`, marges 24 px. De gauche à droite :
  - logo carré 28 px, rayon 7 px, fond `#172033`, lettres « TC » blanches ;
  - nom du client (« Groupe Distrib ») ;
  - bouton de périmètre en pastille (« PROD · VENTES_DWH ▾ », « PROD · tous les projets ▾ » sur Accueil et Données) ;
  - menu ;
  - recherche (à droite, fond `#F6F7F9`) ;
  - bouton Réglages.
- **Menu** : Accueil · Données · Jobs · Orchestration · Lineage. Entrée active : texte `#172033`, gras, soulignement 2 px `#172033`. Les autres : `#5B6577`.
- **Contenu** : largeur maximale 1240 à 1280 px, centré, marges 24 px, espacement vertical 16 à 18 px entre blocs.
- **Cartes** : fond blanc, bordure 1 px `#E3E7EE`, rayon 12 à 16 px, marge intérieure 14 à 20 px.
- **Fil d'Ariane** au-dessus du titre des fiches (« Données / Oracle DWHPRD / DWH », « Jobs / process / DWH »).

## 5. Les composants

| Composant | Description |
|---|---|
| Puce de filtre | Rayon 20 px, bordure `#D5DAE2`. Active : fond et bordure de la couleur du filtre (`#172033`, couleur de couche, ou `#2453C9` pour les signaux), texte blanc. Affiche un compteur. `aria-pressed`. |
| Pastille | 11,5 à 12 px, rayon 20 px, couleurs de couche ou de statut. |
| Onglets | Texte, soulignement 2 px `#172033` sur l'onglet actif, compteur gris à côté du libellé. |
| Tableau en grille | En-tête 12 px gras sur fond `#FAFBFC`, lignes séparées par `#EEF1F5`, pied de tableau 12 px `#8A94A6` (source des données, précisions). |
| Carte d'alerte | Bordure gauche 4 px de couleur (version, données personnelles, doublon), petit libellé en capitales, titre, texte. Cliquable : applique le filtre correspondant. |
| Carte chiffre clé | Chiffre 20 à 24 px gras, libellé 12,5 px. Cliquable quand elle filtre la liste. |
| Liste et détail | Colonne de 370 px (liste groupée par couche, élément actif avec bordure gauche 3 px de la couleur de couche) et panneau de détail. |
| Saisie en ligne | La description devient un champ (`textarea` pour une table, champ texte pour une colonne), boutons « Enregistrer » (plein `#172033`) et « Annuler » (contour), avec la mention « Écrit dans le catalogue uniquement, jamais dans la base du client ». |
| Champ de recherche | Icône loupe, fond `#F6F7F9` ou blanc, bordure `#C9D0DB`, rayon 8 à 12 px. |
| Listes de choix (accueil) | Environnement, Workspace TMC, Projet Talend, avec libellé en capitales au-dessus. |
| Chaîne de données | Cartes Sources → ODS → DWH → Datamarts, flèche et nombre de jobs entre chaque. |

## 6. Les écrans validés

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
- Onglets : Résumé, Flux, **Code Java : analyse** (onglet par défaut), Analyse, Lineage. Les tables lues et écrites mènent à la fiche table.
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

- La page de résultats de la recherche.
- L'administration : connexions TMC ou TAC, fichier SQL, dépôt Git, collectes, utilisateurs et rôles.
