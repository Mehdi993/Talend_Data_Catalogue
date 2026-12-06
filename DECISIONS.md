# Catalogue et lineage pour Talend : décisions du projet

Dernière mise à jour : 04/12/2026

## 0. Lire d'abord : les décisions en vigueur

Ce fichier est chronologique. Certaines décisions anciennes ont été **remplacées** par des décisions plus récentes, plus bas dans le fichier. Le texte d'origine est conservé pour l'historique ; voici ce qui fait foi.

| Ancienne formulation | Remplacée par |
|---|---|
| Menu à 4 entrées « Accueil, Orchestration, Lineage, Catalogue » (§ 6 ter) | Menu **Accueil · Données · Jobs · Orchestration · Lineage** (§ 6 quinquies) |
| Planning sur 24 heures, frise de la journée (§ 6 ter, § 6 quater) | Écran « **Ce qui est planifié** », la frise de 24 heures est abandonnée (§ 6 ter, Orchestration) |
| Descriptions en YAML versionnés et import depuis Excel en v1 (§ 6 quater) | **Saisie directe dans l'application**, rôles contributeur et data steward, **pas d'import** dans la page Données, export seulement (§ 6 quinquies, 28/11/2026) |
| « Exécutions », « dernière exécution, statut, durée », « fraîcheur », « échecs » dans les tableaux du § 3 et du § 6 bis | Le produit **ne fait pas de monitoring** : on montre ce qui est prévu, pas les exécutions (§ 6 ter) |
| httpx pour les API (§ 4) | Le collecteur TMC utilise la **bibliothèque standard** de Python : rien à installer chez le client, proxy pris en compte (phase B, 28/11/2026) |
| Onglet « Code Java : analyse » de la fiche job, onglet par défaut (§ 6 ter, `DESIGN.md` § 5, `REQUIREMENTS.md`) | **Onglet retiré** (30/11/2026) : ses constats vont dans l'onglet Analyse, ses affectations dans le Lineage ; la fiche ouvre sur le Résumé, avec une **description générée sans IA** |
| Cytoscape.js pour les graphes (`CLAUDE.md`, § 4, `ARCHITECTURE.md` § 3) | **SVG dessiné à la main**, sans bibliothèque, pour le lineage (01/12/2026) : voir « Décisions du lineage » |
| Livraison v1 site statique, v2 Django (§ 4, § 6 quater) | **Application web Django dès la version 1** (30/11/2026). Le site statique reste celui du prototype. Le **périmètre** des versions 1 et 2 est toujours défini au § 6 quinquies |

Décision du 30/11/2026, validée par Mehdi :
- **Le produit est une application web Django dès la version 1** (Python, Django, HTMX, Cytoscape.js, SQLite), installée chez le client et utilisée dans le navigateur. Raison : la V1 comprend la saisie historisée des descriptions, qu'un site statique ne permet pas, et plusieurs profils doivent partager les mêmes données. Pas d'application de bureau.
- **Méthode de construction** : l'application est la base définitive de la plateforme. On y livre d'abord le **périmètre de la V1** (§ 6 quinquies, l'audit flash), puis on l'enrichit **fonction par fonction** avec celles de la V2, dans la même application, sans rien jeter.

Décisions du lineage (01/12/2026), validées par Mehdi :
- **Dessin en SVG fait main**, repris du prototype (blocs déplaçables, zoom, « Réorganiser »), au lieu de Cytoscape.js : les colonnes s'affichent dans les blocs et les liens d'une colonne à l'autre restent possibles pour le niveau colonne. Aucune bibliothèque, aucun appel à Internet.
- **Lineage par le flux du job** (01/12/2026, remplace « le job lit A et écrit B ») : A → B seulement si, dans le `.item`, le composant qui lit A alimente par les liens de données (main, lookup, filter, reject, tHashOutput → tHashInput) le composant qui écrit B, ou si la même instruction SQL lit A et écrit B. Confiance « certain ». Raison (cas réel signalé par Mehdi) : un job qui enchaîne plusieurs traitements indépendants reliait chaque table lue à chaque table écrite ; sur le projet réel, les liens sont passés de 494 à 279. Une vue crée le lien table → vue (dépendances de la base).
- **Entrées** : un seul écran Lineage (recherche d'une table, puis Amont / Aval / Les deux) et bouton « Voir le lineage » sur la fiche table.
- **Toute la chaîne, sans choix de profondeur** (01/12/2026, remplace « profondeur 2 par défaut ») : avec le lineage par le flux, une table et toute sa chaîne font 4 tables en médiane et 29 au plus sur le projet réel ; un choix de profondeur ajoutait une décision inutile et pouvait faire croire qu'on voyait l'origine de la donnée.
- **Schémas techniques masqués par défaut** (ici AUDIT, framework de logs : 38 liens parasites), avec un bouton pour les afficher. Réglage par projet : `importer_base --schemas-techniques AUDIT`.
- **Pas d'onglet « Jobs » dans le Lineage** (décision de Mehdi, 01/12/2026) : il faisait doublon visuel avec l'Orchestration (plan → task → artefact → job, sous-jobs tRunJob). La dépendance **de données** entre jobs (un job écrit une table qu'un autre lit, même dans un autre plan), que l'orchestration ne montre pas, est dans la **fiche job**, section « Dépendances de données » (alimenté par, alimente), une vue étant transparente et les tables techniques ne reliant pas les jobs. À venir, à décider : une règle d'audit « dépendance de données dans le mauvais ordre ».
- **Seulement les jobs qui tournent, par défaut**, dans le lineage (demande de Mehdi) : les copies et anciennes versions jamais planifiées sont masquées, une puce les fait réapparaître. **Complété le 04/12/2026** : le filtre ne cache jamais une source en silence ; un encart liste les jobs masqués qui écrivent ou lisent la table (avec leurs sources, API comprises) et signale une table qu'aucun job qui tourne n'alimente.
- **Pas de vue d'ensemble par schéma** (retirée le 01/12/2026, avis de Mehdi) : sur le projet réel, deux blocs (ODS, DWH) et une flèche, rien d'utile. Ses deux informations intéressantes pourraient devenir des signaux : flux à rebours (DWH → ODS) et tables alimentées sans table source (points d'entrée).
- **Pas de filtre par schéma dans le graphe pour l'instant** : cacher les autres schémas couperait les chaînes sans le dire. À reprendre avec la correspondance schéma → couche, en signalant la limite sur les blocs (« ◂ 3 tables ODS en amont »).
- **Fichiers et API dans le lineage** (01/12/2026, validé par Mehdi) : ce sont des données, comme les tables, donc des **blocs du même graphe** (pas un lineage à part, pas dans l'Orchestration) ; les jobs restent sur les liens. Détection automatique dans `collecte_git.py` : chemin ou URL recomposé avec le contexte de PROD, partie connue seulement à l'exécution remplacée par « * » (confiance « déduit »), clé `fichier:<motif>` ou `api:<motif>` ; deux jobs qui ont le même motif parlent du même fichier. Les appels d'authentification (oauth, token) ne sont pas des données.
- **Option A** (choix de Mehdi, 01/12/2026 ; l'onglet est remplacé le 06/12/2026 par le tableau « Ce qu'il lit et écrit » du Résumé, voir plus bas) : le détail des fichiers et API d'un job est dans la **fiche job, onglet « Fichiers et API »** (sens, chemin ou URL, format, colonnes, composant, confiance, copies vers l'archive comprises). Le Lineage reste centré sur les tables : sa recherche et sa liste ne proposent que des tables et des vues ; fichiers et API n'y apparaissent qu'en origine ou en destination d'une chaîne ; les copies vers l'archive (tFileCopy) n'y sont pas. La structure d'un fichier vient du composant qui a un schéma, jamais d'un tFileCopy.
- **Clic dans le graphe du lineage** (demande de Mehdi, 06/12/2026) : un clic sur une table ou une vue ouvre sa fiche, un clic sur le nom d'un job ouvre la fiche du job (Ctrl + clic ou clic du milieu : nouvel onglet) ; le détail s'affiche au survol dans le panneau. Un lien porté par plusieurs jobs, une vue, un fichier ou une API (sans fiche) gardent le détail au clic.

Décisions de la phase D (01/12/2026), validées par Mehdi :
- **Standard de métadonnées 1.0** = le JSON produit par l'extracteur SQL Server de Mehdi, pris tel quel (`docs/design/04-metadonnees-base.md`). Objectif à long terme : un extracteur universel (SQL Server, Oracle, PostgreSQL, MySQL) qui produit ce même fichier ; les autres moteurs viendront avec les clients qui en ont besoin.
- **Clé stable des tables** : `table:<base logique>.<schéma>.<table>`. La base logique est choisie par projet avec Mehdi (le nom physique change entre REC et PROD).
- **Analyse SQL avec sqlglot** (accord de Mehdi, 01/12/2026) pour les requêtes saisies dans les jobs : la requête fait foi pour un composant d'entrée (son paramètre Table n'est plus lu) ; une requête illisible est signalée, jamais devinée ; confiance « déduit ».
- **Règles propres à un projet hors de l'extracteur** : pour ce projet, les schémas SAS et ADM ne sont pas analysés ; leurs tables sont ignorées et les jobs qui ne touchent **que** ces schémas sont masqués (un job mixte reste, sans ses tables SAS/ADM). À mettre dans la configuration du projet.

Décisions « Sources des jobs » (04/12/2026), validées par Mehdi :
- **Déclaration** : une section `[[depots]]` dans le fichier de configuration du client. Pour chaque dépôt : un clone en lecture seule fourni par Mehdi (il fait lui-même `git fetch`), la branche de référence, des branches complémentaires (avec les dossiers à prendre, facultatif), le niveau de dossier qui forme un sous-projet et les dossiers ignorés. Les projets Talend sont détectés seuls (`talend.project`). Une seule collecte par client lit tous les dépôts : le rapprochement avec TMC a besoin de les voir ensemble. Aucun nom propre à un client dans le code.
- **Lecture sans checkout** : déjà en place. Seulement `ls-tree`, `cat-file`, `log`, `diff`, `rev-parse` sur une référence (`origin/<branche>`) ou un commit ; le dossier de travail du clone n'est jamais touché.
- **Ce qui tourne fait foi** (amende la règle « main fait foi » proposée par Mehdi) : un job publié dans TMC est documenté **à la version du commit cité par l'artefact**. Un job non publié : la branche de référence fait foi ; une branche complémentaire n'apporte que les jobs absents de la référence. Raison, mesurée sur le client actuel : 19 des 36 artefacts publiés depuis `SALES_FORCE` ont un job de même nom **différent** dans `main` ; documenter `main` décrirait du code qui ne tourne pas.
- **Écart signalé** : nouveau constat d'alerte quand la version publiée diffère de la référence, comparée sur le contenu **utile** (composants actifs, paramètres, tMap, Java), pas sur la mise en page du Studio (410 jobs sur 425 diffèrent entre les deux branches, en grande partie par simple réenregistrement). Bandeau dans la fiche job avec les deux versions.
- **Clé d'un job** : `job:<projet>:<nom>` (le Studio interdit deux jobs de même nom dans un projet) ; le dossier devient un attribut. Raison : 247 jobs ont changé de dossier entre `main` et `SALES_FORCE`. Un homonyme dans une même branche est signalé, jamais fusionné en silence.
- **Origine affichée** : chaque job porte dépôt, branche, commit, chemin, dossier et motif (référence, complément, publié), montrés dans le Résumé de la fiche.
- **Rapprochement artefact → job** : ordre actuel (commit, nom et version, nom), cherché d'abord dans le dépôt du projet de l'artefact. Sans lien : l'artefact reste « non relié » avec sa raison, jamais de lien deviné.
- **Sous-projets** : un dossier sous `process/` (niveau réglable), filtre « Sous-projet » à côté du filtre « Projet Talend ».
- **Modèle commun TMC/TAC** : inchangé. Une task TAC porte projet, branche, job et version sans commit : même rapprochement, sans l'étape « par commit ».
- **Client actuel** : référence `main` ; complément `SALES_FORCE` limité aux dossiers `DIGITALL/OPENFLEX` et `GUEST_SUITE` (choix de Mehdi).
- **Version qui tourne, mise en œuvre (04/12/2026 ; REC et « la plus récente » validés par Mehdi)** : seul l'**environnement de référence** compte (`environnement_reference` du fichier client ; PROD par défaut s'il existe, sinon tous) ; ici **REC**, le TMC n'ayant pas de PROD. Parmi les artefacts reliés par commit dans cet environnement, la **publication la plus récente** fait foi ; les autres versions publiées sont listées (constat **R11**, « Plusieurs versions du job tournent »). R08 décrit les écarts utiles avec la branche de référence (composants ajoutés, retirés, activés ou désactivés, noms des paramètres modifiés, jamais leurs valeurs). Un artefact relié sans commit (par nom) ne permet pas de lire la version publiée : la référence reste documentée.
- **Risques du mapping (05/12/2026, validé par Mehdi)** : R14 « Conversion de nombre sans protection » reste une **alerte** malgré sa fréquence (52 jobs chez VGRF) : une seule valeur vide ou mal formée arrête le job. B10 « Colonne de sortie jamais alimentée » reste une **info visible** par défaut, même si l'absence d'expression est souvent voulue.
- **Plafond de sécurité (05/12/2026, validé par Mehdi)** : une erreur de sécurité (S01) plafonne la note du job à D. Chez VGRF : 132 jobs sur 501 passent en D (presque tous B avant).
- **Dossiers exclus de l'analyse (05/12/2026, voulu par Mehdi dès le départ)** : chaque client choisit dans sa configuration (`dossiers_ignores`, par dépôt) les dossiers à ne pas analyser ; jokers permis. Les jobs exclus ne sont pas lus, mais jamais en silence : le résumé de la collecte les compte par dossier et signale ceux qui sont publiés dans TMC (« ce qui tourne fait foi » : l'exclusion est peut-être à revoir).
- **B05, code Java dupliqué (05/12/2026)** : même bloc (une partie de tJava, tJavaRow ou tJavaFlex, au moins 5 lignes de code, commentaires et mise en forme ignorés) dans plusieurs jobs ; calculée à la fin de la collecte. Gravité alerte, celle du document des règles (Mehdi ne l'a pas changée). Chez VGRF : 67 blocs, 241 jobs sur 501, dont un bloc d'initialisation copié dans 90 jobs.
- **B07, convention de nommage (05/12/2026, validé par Mehdi)** : trois cas selon la configuration du client. 1) Il fournit ses motifs (`[conventions]` par défaut, `[conventions.projets.<PROJET>]` pour un projet, jokers) : constat B07 (info) sur chaque job hors convention. 2) Il ne dit rien : l'outil déduit la convention suivie (débuts de noms les plus fréquents) et l'affiche en **remarque générale** sur la page Analyse du projet (convention constatée et jobs qui s'en écartent, ou « aucune convention »), sans pénaliser les jobs. 3) `jobs = []` : aucune règle, aucune remarque. Noms de jobs seulement pour commencer (les composants relèvent de B03).
- **R02 reste une alerte (05/12/2026, validé par Mehdi)** malgré sa fréquence (253 jobs sur 536 chez VGRF, réglage par défaut de Talend) : des lignes écartées sans trace rendent la cible incomplète sans que personne ne le sache.
- **D03 devient une remarque générale quand la base n'a aucune description (05/12/2026, validé par Mehdi)** : chez VGRF, aucune des 589 tables n'est décrite, et D03 touchait 251 jobs sans en distinguer aucun. Dans ce cas, une seule remarque sur « Analyse du projet » (hors note) ; dès que la base a des descriptions, D03 revient job par job. Même logique que B07 sans convention du client.
- **R01 dans les tMap : un test du null ou du vide suffit (05/12/2026, validé par Mehdi)** : une date du flux convertie dans un tMap ou un tXMLMap n'est signalée que sans aucun test (ni `isDate`, ni null ou vide) et sans sortie ErrorReject. La valeur vide est l'échec fréquent ; exiger `isDate` aurait mis ~80 jobs de plus en erreur chez VGRF.
- **Gestion des erreurs hors de la séquence du déroulé (05/12/2026, demande de Mehdi)** : un sous-job qui contient un tLogCatcher actif, directement ou par une joblet qui en contient un (lue dans le dépôt, par exemple `jlt_gestion_des_erreurs`), écoute tout le job. Ce n'est pas une étape : le déroulé l'affiche à part, « À tout moment, en cas d'erreur », sans numéro. La description du job dit quelle joblet prend en charge ses erreurs.
- **Une seule lecture Git dans la base (05/12/2026, avec Mehdi)** : l'import remplace la lecture précédente en entier, pas job par job (un job supprimé dans Git disparaît aussi, pas de job fantôme), puis compacte la base SQLite. L'historique est le dossier `exports/git/<date>` de chaque collecte (jobs.json, images, résumé), à garder : réimporter un dossier revient à cet état. Pas de bouton « revenir à une ancienne exécution » pour l'instant : la lecture Git est reliée à une collecte TMC d'une date donnée (un retour arrière du seul Git fausserait les liens), et le serveur est partagé (un retour changerait la vue de tous). Piste proposée à la place : « ce qui a changé depuis la collecte précédente », calculé à l'import.
- **Page « Historique des collectes » en lecture seule (05/12/2026, choix de Mehdi, option A)** : à chaque import, un résumé de la collecte (par job : version, commit, note, règles) entre dans l'historique ; la page liste les collectes et compare chacune à la précédente (jobs ajoutés, supprimés, modifiés, écart de note, constats apparus ou résolus par règle). Chaque collecte note la version de l'outil qui l'a faite : si elle diffère, la page prévient qu'une règle nouvelle fait apparaître des constats sans changement du code. Le bouton de restauration est reporté en version 2 (ROADMAP.md).
- **Tables au nom calculé et schéma Dynamic (06/12/2026, demande de Mehdi)** : un job « modèle » (tFileList, schéma Dynamic, sortie vers `globalMap.get("tableName")`) n'affiche plus « table au nom calculé » seul. On montre l'expression en clair (globalMap « tableName », context.table) et les **tables possibles lues dans le Java** qui fait `globalMap.put` : liste exacte des constantes (if / else if), ou motif (« CROSS_PIAZ_BI_* ») complété par les tables du même job qui lui correspondent. Code commenté ignoré. Chaque table possible compte comme une table écrite, marquée « si choisie à l'exécution » (fiche, description, lineage, jobs en aval) ; la vue d'ensemble relie l'étape de chargement à chacune par un trait violet pointillé. Schéma Dynamic signalé : le lineage s'arrête aux tables, sans colonnes. Sans IA, rien n'est exécuté.
- **Plus d'onglet « Fichiers et API » (06/12/2026, choix de Mehdi)** : fichiers et API sont des sources et des cibles comme les tables ; ils sont dans le tableau « Ce qu'il lit et écrit » du Résumé, dans l'ordre des étapes. Le suivi d'un fichier de job en job se fait dans le lineage. La fiche job garde alors trois onglets : Résumé, Flux, Analyse (Flux retiré le même jour, voir plus bas).

Décisions de la fiche job (30/11/2026), validées par Mehdi :
- **L'onglet « Code Java : analyse » est retiré.** Raison : un développeur voit déjà ce code dans le Studio, le métier et les managers ne lisent pas le Java, et sur le projet réel 80 % des annotations sont du bruit (globalMap, affichages console) ; la logique métier y est surtout dans les procédures stockées, le SQL et les tMap. Le moteur d'analyse (`collecteurs/java_talend.py`) est gardé : ses constats (secrets affichés, valeurs en dur, catch vide…) iront dans l'onglet **Analyse**, ses affectations dans le **Lineage**.
- **Description du job générée sans IA** dans l'onglet Résumé : phrases types remplies avec ce que l'analyse trouve (lit, écrit, appelle, quand il tourne, points d'attention). Elle dit ce que fait le job, pas pourquoi. Ordre d'affichage prévu : description saisie dans le catalogue (à construire), puis celle du Studio, la description générée restant visible comme résumé technique.
- **Onglet Flux = images du Studio** (fichier `.screenshot` lu dans Git) : le job et la fenêtre de mapping de chaque tMap. Plus rapide et plus parlant pour un développeur Talend qu'un graphe redessiné, qui reste possible plus tard.
- **Révisé le 02/12/2026 (demande de Mehdi)** : la capture du job passe dans le **Résumé** ; le Résumé gagne un **« Déroulé du job »** redessiné : étapes numérotées dans l'ordre d'exécution (parallèle et conditions RunIf visibles), plomberie (journalisation, connexions, commit, chronomètre) repliée par défaut, un **graphe interactif par étape** (sources, lookups avec leur jointure, filtres, transformations, cibles, rejets ; clic = détail, survol = chemin) et une **vue d'ensemble** (étapes et tables). Les tables de la fiche : une ligne par table, opérations dans l'ordre avec le numéro d'étape. L'onglet Flux garde les mappings des tMap.
- **Plus d'onglet Flux (06/12/2026, choix de Mehdi)** : il doublait le Résumé (image du job) et le déroulé (mapping de chaque tMap lu dans le code). L'image de la fenêtre de mapping du Studio reste accessible depuis le bloc du tMap dans le déroulé (« Voir la fenêtre de mapping dans le Studio »). La fiche job a deux onglets : Résumé et Analyse.
- **Fiabilité du lineage par job (06/12/2026, demande de Mehdi)** : chaque job est classé « complet », « partiel » ou « non fiable », avec ses raisons et les composants en cause, calculé à l'import (`jobs/fiabilite.py`). Non fiable : SQL exécuté depuis le Java (JDBC), ou aucune table écrite identifiable. Partiel : SQL concaténé (S02), requête non analysée, table au nom inconnu, schéma inconnu, table choisie à l'exécution (tables possibles déduites), tRunJob dynamique. Affiché sur la fiche (« Ce qu'il lit et écrit ») et en filtre de la liste des jobs. Ce n'est pas une règle notée : c'est la limite de ce que l'outil sait lire.
- **Routines appelées (06/12/2026, choix de Mehdi)** : affichées sur la fiche job seulement (pas de page par routine pour l'instant) : méthode appelée, composants, code de la méthode seule (pas toute la classe), version la plus récente. Les routines système de Talend (TalendDate, StringHandling…) sont ignorées : leur code n'est pas chez le client et elles sont documentées par Talend.
- **Reprise après échec, R16 et R17 (06/12/2026, choix de Mehdi)** : R16 « job non relançable » en alerte (Mehdi l'a préférée à une info « à vérifier ») ; R17 « écriture non transactionnelle » en alerte seulement si le job est aussi non relançable, sinon en info (une relance répare l'écriture partielle) ; R17 ne compte que les jobs à plusieurs sorties base. Une table écrite en UPDATE et en INSERT est relançable (modèle lookup sur la cible). Tables de journal, de rejet, d'archive et d'historique exclues par motifs de nom (`MOTIFS_JOURNAL`, à rendre configurables par client si besoin).
- **Contexte à l'exécution (06/12/2026, demande de Mehdi)** : le lineage est lu avec les valeurs du contexte de référence du Studio (PROD par défaut). Trois mécanismes peuvent les remplacer : les paramètres de la task TMC (valeurs lues par le collecteur, secrets masqués), un tContextLoad actif (fichier ou table) et le chargement implicite du contexte (réglage du job, ou du projet dans `.settings/project.settings`). La fiche montre la section « Contexte à l'exécution » (variable, valeur du Studio, valeur donnée par chaque task, tables qu'elle sert à nommer). La fiabilité du lineage passe à « partiel » si une task remplace une variable qui nomme une table, ou si le contexte est chargé à l'exécution. Une valeur masquée n'est jamais comparée. Pour TAC, le même champ `Task.parametres` sera rempli par la MetaServlet.
- **Révisé le 03/12/2026 (demande de Mehdi)** : la matrice étapes × tables n'est pas dans le Résumé ; c'est une vue de la section Tables (bascule Liste | Matrice), seulement pour les gros jobs. Les signaux utiles passent en constats de l'Analyse (R10, B09) plutôt qu'en bandeau.
- **Onglet Analyse** : règles de `03-regles-analyse.md` avec leurs gravités d'origine (choix de Mehdi), note de A à E. Ajustements d'expert : un constat par règle et par job ; B04 sur le seul nombre de composants actifs ; S01 compte aussi les mots de passe chiffrés `enc:` ; règles ajoutées R09 (exception avalée) et S03 (secret affiché).
- **Analyse du projet** (onglet de la rubrique Jobs) : note moyenne et répartition A à E, note par catégorie (part des jobs avec une alerte ou une erreur), section performance détaillée (impact et correction de chaque défaut, jobs qui tournent à optimiser en premier), règles par nombre de jobs, jobs qui tournent les moins bien notés ; filtre « seulement les jobs qui tournent ». Note de catégorie selon le défaut le plus grave (voir `03-regles-analyse.md`).
- **Design moderne** (30/11/2026, Mehdi : « ce que j'ai mis dès le début n'est pas une règle ») : barre latérale sombre avec icônes, barre haute avec recherche globale (Ctrl K) et périmètre, accent indigo, cartes aérées. `DESIGN.md` décrit désormais le design réel ; les maquettes V2 restent une référence fonctionnelle.
- **Design global revu le 30/11/2026** (demande de Mehdi, voir `DESIGN.md` § 2, « Mise en œuvre ») : couleurs alignées sur `DESIGN.md`, recherche globale et périmètre regroupé dans l'en-tête, une barre de filtres par écran, Accueil en vue d'ensemble avec signaux prioritaires.
- Rappel : aucune IA dans la chaîne. Une explication en langage clair par IA ne peut être qu'une option, à la demande, et le produit fonctionne entièrement sans elle.

Décision du 02/12/2026, demandée par Mehdi : la **journée type des plans revient**, sous la forme d'un onglet « **Horaires** » dans Orchestration. Un seul graphe de 0 h à 23 h, avec le nom des plans qui démarrent à chaque heure. Ce n'est pas la frise abandonnée le 27/11/2026 : pas de calendrier, pas de statut d'exécution, seulement ce qui est **prévu** dans TMC. Les heures viennent du détail des planifications (`/orchestration/schedules`).

Décisions de l'écran Orchestration (30/11/2026), validées par Mehdi :
- Filtre d'environnement : **« Tous » par défaut**, liste déroulante pour en choisir un (le TMC réel n'a pas d'environnement nommé « PROD »). Le choix suit l'utilisateur d'un écran à l'autre.
- L'**audit** de l'orchestration est un **onglet** de la rubrique Orchestration (le menu reste à 5 entrées).
- Chaque import de collecte est une **photo datée** ; les écrans montrent la plus récente.
- HTMX, Cytoscape.js et la police IBM Plex seront **copiés localement** quand une fonction en aura besoin (rien n'est chargé depuis Internet).

Décisions de la phase B (28/11/2026) :
- Le collecteur TMC ne fait que des GET, masque les paramètres qui ressemblent à des secrets, et écrit dans `exports/tmc/<date>/`, exclu de Git.
- Le lien artefact → projet Studio passe par `repositorySources` (projet, branche, commit) des versions d'artefact.
- Dans claude.ai, Claude ne peut pas joindre TMC (réseau bloqué) : le collecteur tourne chez Mehdi, comme il tournera chez les clients.

## 1. Le contexte

- Nous avons vendu Talend (on-prem avec TAC, ou Cloud avec TMC) à une vingtaine de clients, pour des besoins d'intégration de données.
- Le but est de construire une solution vendable : un catalogue de données, de la documentation et du lineage pour les plateformes Talend de ces clients.
- Point de départ : l'application d'audit SSIS faite par un ami avec Claude Code (catalogue, lineage, performance).
- Prototype actuel : `D:\claude\talend_catalogue`
  - `analyzer.py` lit les `.item` et `.properties` et produit un catalogue JSON ;
  - `build_site.py` et `template.html` génèrent le site `catalogue.html` ;
  - testé sur KEYRUS/process/Data_Processing : 14 jobs, 77 composants, 270 liens entre colonnes, graphes interactifs (glisser, zoom).

## 2. Notre atout

Les catalogues du marché (OpenMetadata, DataHub, Collibra…) ne comprennent pas finement Talend. Nous, si :

- tMap, tJoin, agrégats, filtres : le lineage colonne par colonne ;
- **le code Java** (tJava, tJavaRow, routines), analysé et schématisé ;
- les contextes, résolus avec les valeurs de PROD ;
- l'orchestration TMC ou TAC : tasks, plans, horaires, versions déployées.

**Le positionnement dépend du client :**
- s'il n'a pas de catalogue de données, notre outil est la solution ;
- s'il en a un (OpenMetadata ou équivalent), notre outil génère un export (OpenLineage / API OpenMetadata) qui s'y intègre.

## 3. L'architecture

```
Sources                  Collecteurs Python (sans IA)    Catalogue           Application
TMC (API REST)  ─┐
TAC (MetaServlet)┘─►  connecteur orchestration ─┐
Jobs (Git, .item) ─►  analyseur Talend + Java  ─┼─►  modèle commun ─►  SQLite ─►  site / app par projet
Métadonnées base ─►  collecteur base          ─┘                                  + export OpenLineage
```

### Le connecteur d'orchestration : un modèle commun, deux implémentations

| Modèle commun | TMC | TAC |
|---|---|---|
| Périmètre | Workspace + environnement | Projet (+ branche) |
| Task | Task | Task du Job Conductor |
| Plan | Plan | Execution plan |
| Déclencheur | Schedule / trigger (CRON…) | Trigger (simple, CRON, fichier) |
| Version déployée | Artefact | Job + version, ou artefact Nexus |
| Moteur | Remote Engine / cluster | Job server / serveur virtuel |
| Exécutions | API processing / events | `taskLog`, statuts (+ Stats & Logs / AMC si activés) |

**TMC**
- API REST Orchestration sur `https://api.<région>.cloud.talend.com`.
- Authentification : Bearer token, de préférence un compte de service.
- Points d'accès utiles : `/orchestration/workspaces`, `/orchestration/executables/tasks`, `/orchestration/executables/plans`, schedules, `/orchestration/executables/events/search`.
- Les chemins ont changé selon les versions : à vérifier sur le compte du client.

**TAC**
- MetaServlet : API HTTP de style RPC, avec un JSON encodé en base64 dans l'URL.
- Commandes de lecture : `listTasks`, `listExecutionPlans`, `getTasksRelatedToJobs`, `listTrigger`, `taskLog`, `listServer`, `listProjects`, `getArtifactLocation`.
- Exige HTTPS et un compte en lecture seule. Lancer `help` pour connaître les commandes de la version installée.

### Les rapprochements
- Task / artefact ↔ job, par le nom et la version.
- Contexte de PROD (paramètres de la task) → noms réels des schémas et des tables.
- Table citée dans un job ↔ métadonnées de la base.
- Colonnes : SQL des Input → tMap / tJavaRow → schéma des Output → SQL des tDBRow.
- Annotations manuelles pour le code opaque : elles sont conservées entre deux analyses.

### L'analyse du code Java
1. **Motifs Talend** (sans IA) :
   - `output_row.X = …input_row.Y…` ;
   - `globalMap.put` / `globalMap.get` ;
   - `context.x = …` ;
   - appels de routines.
2. **Analyse AST** (sans IA, tree-sitter) : variables intermédiaires, conditions et boucles, puis un schéma des dépendances.
3. **Explication en langage clair par IA** : en option seulement, éventuellement avec un modèle installé chez le client.
4. **Limites**, signalées dans l'interface : JDBC dans le code, réflexion Java, bibliothèques compilées.

## 4. Les outils

| Besoin | Choix |
|---|---|
| Langage | Python 3.11+ |
| Lecture | lxml (jobs), sqlglot (SQL multi-dialecte), httpx (API), tree-sitter (Java) |
| Stockage | SQLite par défaut, PostgreSQL en option |
| Application | Django (comptes, rôles, admin, LDAP/SSO) + HTMX + Cytoscape.js, sans build JS, hors ligne |
| Configuration | Un fichier YAML par client et par projet |
| Mise à jour | Commande `catalog refresh`, lancée chaque nuit (Planificateur Windows ou cron) |
| Installation | Docker Compose, ou service Windows (waitress) / Linux (gunicorn) |
| Sécurité | Lecture seule partout, secrets en variables d'environnement, collectes horodatées |

**Livraison :**
- v1 : un site statique par projet, sur un serveur web interne ;
- v2 : l'application Django avec comptes et rôles.

## 5. Les sources à demander à chaque client

- **Talend** : le dépôt Git du projet, la branche de PROD et la version de Talend (7.3, 8.0…).
- **Orchestration** :
  - TMC : la région et un compte de service ;
  - ou TAC : l'URL et un compte en lecture seule ;
  - l'environnement de référence (PROD).
- **Base** : un export des métadonnées par le DBA (tables, colonnes, vues, code des procédures), le SGBD et le rôle de chaque schéma (EDS, DWH…).
- **Application** : les rôles voulus, le type de connexion (comptes simples ou AD / SSO) et l'hébergement.

## 6. La feuille de route (révisée le 27/11/2026)

On commence par **concevoir le produit**, puis on développe en partant de l'orchestration.

| Phase | Contenu | Livrable |
|---|---|---|
| A. Design du produit | Modèle de données, arborescence, maquettes cliquables avec des données réalistes ; le diagnostic d'un pilote nourrit le design | Maquette validée par nous et 1 ou 2 clients |
| B. Orchestration | Collecteur **TMC d'abord** (APIs déjà connues), puis TAC, avec le même modèle | Plans → tasks → artefacts, planning de la nuit |
| C. Jobs et Java | Rapprochement artefact ↔ job (Git), documentation, analyse du code Java | Fiches jobs complètes |
| D. Lineage tables | Job ↔ tables, contextes de PROD, métadonnées de la base | Chaîne plan → task → job → table |
| E. Lineage colonnes | tMap, Java, SQL, annotations manuelles | Chaîne complète jusqu'à la colonne |
| F. Industrialisation | Installation, comptes et rôles, export OpenMetadata | Produit installable chez un client |

Le produit doit fonctionner avec **TMC et TAC** : nous avons des clients des deux types. **Un client a soit TMC, soit TAC, jamais les deux** : c'est **un seul produit**, dont le connecteur est choisi par la configuration à l'installation. Pas deux versions à maintenir.

## 6 ter. Positionnement : documenter, pas surveiller (27/11/2026)

**Le produit documente et explique l'existant pour le rendre facile à comprendre. Ce n'est pas un outil de monitoring** : le suivi des exécutions (succès, échecs, retards) est le rôle de TMC ou de TAC.
- On montre **quand** chaque plan est prévu (déclencheurs, journée type, durée habituelle), pas le statut des exécutions.
- On ne parle pas de « fraîcheur en temps réel », mais de « mise à jour prévue chaque nuit vers 02:50 ».
- Les « constats » portent sur la **qualité de la documentation et du code** (description manquante, chemin incomplet, version déployée différente de Git), pas sur la production.

**Un seul lineage, orienté données** (décision du 27/11/2026) :
- Source → ODS → DWH → DTM (datamart s'il existe), table par table et colonne par colonne.
- L'orchestration y apparaît **en contexte**, pas dans un second graphe : une option « afficher les jobs sur le chemin » place le nom des jobs sur les liens, et le panneau de détail indique « alimentée par J_…, task T_…, plan PL_…, étape n, vers HH:MM ».
- La compréhension de l'orchestration (qui lance quoi, et quand) passe par l'onglet **Orchestration** : la journée type (frise 24 h) et la carte du projet (arbre plan → étape → task → artefact → job → tables).
- Raisons : un seul graphe évite la confusion ; c'est le standard du marché (dbt, OpenMetadata, OpenLineage) ; il met en valeur l'analyse Java ; un seul moteur de graphe à développer.

**Vue « Jobs » du lineage** (ajoutée à la demande, 27/11/2026) : un onglet « Données | Jobs » dans l'écran Lineage.
- Graphe des jobs : chaque lien est une table écrite par un job et lue par le suivant ; sources et sorties aux extrémités ; jobs colorés par plan.
- **Interactif comme dbt** : blocs déplaçables, déplacement du fond, zoom, bouton « Réorganiser ».
- **Clic sur un lien** : la table, le nombre de colonnes transmises et transformées, le job qui l'écrit et celui qui la lit (task, plan, étape, heure). L'outil signale les **dépendances entre plans**, par exemple une table écrite par PL_REFERENTIEL à 23:45 et lue par PL_NUIT_VENTES à 02:52.
- **Clic sur un job** : version déployée, durée habituelle, tables lues et écrites, composants, présence de code Java.

**Amont et Aval** : termes standards de la gouvernance des données (*upstream* / *downstream*), conservés dans les deux vues avec un sous-titre (« d'où ça vient », « où ça va ») et l'option « Les deux ». L'aval sert à l'analyse d'impact.

**Analyse des jobs** (fiche job, onglet « Analyse ») : santé, performance, bonnes pratiques Talend, sécurité, documentation. C'est de l'analyse statique du code, pas du monitoring. Chaque constat donne le composant concerné et la correction proposée. Le job reçoit une note de A à E. Le catalogue des règles est dans `docs/design/03-regles-analyse.md` et chaque règle est paramétrable par client.

**La fiche job est le cœur du produit** (27/11/2026). Son onglet « Code Java : analyse » montre ce qu'un catalogue classique ne voit pas. L'outil isole les blocs Java (tJavaRow, tJava, expressions et filtres des tMap, routines appelées) et annote chaque ligne :
- **règles métier** extraites et traduites en français (RM-01…), à verser au glossaire ;
- **données personnelles** repérées et suivies jusqu'au DWH (RGPD), à classer dans le catalogue ;
- **valeurs en dur** à externaliser (taux, préfixes, indicatifs, formats) ;
- **variables partagées** (`globalMap`, `context`) : qui les écrit, qui les lit, et les écrasements ;
- **contrôles qualité** cachés dans le code (filtres, rejets) et **exclusions de lignes** (ex. retours exclus du chiffre d'affaires) ;
- **risques** de fiabilité, reliés aux règles de l'onglet Analyse.
On peut ensuite exporter vers OpenMetadata : règles → glossaire, données personnelles → tags de classification, lineage colonne.

**Orchestration** (27/11/2026) : écran « Ce qui est planifié » (tous les plans et tasks planifiés, triés par prochaine exécution, plans dépliables en étapes puis tasks, artefact cliquable vers la fiche job), plus un schéma « Plan d'exécution » dans le lineage des jobs (plan → étapes → tasks → artefacts, mode parallèle ou séquence, gestionnaire d'échec). La frise 24 h est abandonnée.

**Installation rapide chez n'importe quel client** :
1. Un seul fichier de configuration : type de plateforme (TMC ou TAC), région ou URL, dépôt Git et branche de PROD, schéma → couche, règles activées.
2. Trois accès en lecture seule : API TMC ou compte TAC, Git, export des métadonnées par le DBA (une requête fournie, par SGBD).
3. Aucun code spécifique au client : tout passe par le modèle commun et la configuration.
4. Objectif : première collecte et premier catalogue en moins d'une journée.

**Grandes tables (200 colonnes et plus)** :
- Par défaut, une **vue d'ensemble** : tables repliées, lineage table → table, et pour chaque table « N copiées à l'identique · M transformées ».
- On part d'une **colonne** (recherche, ou clic dans la liste des colonnes transformées d'une table) et le graphe passe en **mode focus** : seules les colonnes de son chemin s'affichent, le reste est résumé en « + N autres colonnes ».
- Les colonnes simplement copiées sont regroupées ; on met en avant les colonnes transformées (calcul, Java, jointure, agrégat).

Les couches (Source, ODS, STG, DWH, DTM…) se paramètrent par client, par correspondance schéma → couche.

**Principes d'interface de la version 2 :** une question par écran ; une liste ou un graphe, plus un panneau de détail à droite ; 4 entrées de menu (Accueil, Orchestration, Lineage, Catalogue) ; couleurs réservées aux couches de données.

## 6 quater. Retours sur les maquettes (27/11/2026)
- Planning sur **24 heures** (et non la nuit seulement) : les jobs tournent à toute heure.
- Lineage **dynamique**, dans l'esprit de la **documentation dbt** : graphe plein écran, nœuds colorés par couche, clic = amont et aval mis en évidence.
- Une **carte du projet** : plan → étape → task → artefact et job → tables → colonnes.
- **Enrichissement métier** à prévoir : descriptions métier des tables et des colonnes, propriétaires, glossaire.

**Impact de l'enrichissement métier sur la technique :**
- Le catalogue n'est plus seulement généré, il est aussi **saisi** : il faut un stockage en écriture (SQLite dès la v1), des **clés stables** pour rattacher les descriptions aux objets, et un **historique** des modifications.
- Les descriptions ne sont **jamais écrasées** par une collecte. Elles sont conservées et signalées si l'objet disparaît.
- v1 : descriptions dans des fichiers YAML versionnés dans Git, comme le `schema.yml` de dbt, avec un import depuis Excel pour le métier.
- v2 : saisie dans l'application, avec un rôle « data steward » et une validation.
- Les descriptions validées partent dans l'export OpenMetadata.
- Le site statique de la v1 reste possible pour la consultation ; la saisie dans l'application demande la v2 (Django).

## 6 quinquies. Le menu et la section Données (27/11/2026)
- Menu validé : **Accueil · Données · Jobs · Orchestration · Lineage**. « Catalogue » est retiré : ce mot désigne les données, pas les jobs.
- **Données** regroupe trois onglets : Tables, Glossaire métier, Données personnelles. La fiche table s'y rattache.
- **Jobs** devient une entrée à part, car la fiche job est le cœur du produit.
- Le glossaire est **confronté au code Java** : un écart entre une définition et une règle extraite du code est signalé. C'est un atout que les catalogues généralistes n'ont pas.
- Une colonne copiée à l'identique peut **hériter** de la description de sa source, marquée « héritée » jusqu'à validation par le steward.
- L'inventaire des données personnelles suit la donnée de la source à l'export, avec la purge trouvée dans le code (ou son absence).
- **Données est le catalogue complet** : toutes les tables et toutes leurs colonnes, de la source au datamart. C'est **l'endroit où l'on saisit** les descriptions métier des tables et des colonnes (la fiche table reste la vue détaillée : lineage, règles, usage).
- Circuit de saisie : un contributeur propose une description (« à valider »), le data steward la valide. Chaque modification est historisée (auteur, date). Rien n'est écrit dans la base du client ; une collecte n'écrase jamais une description.
- Saisie **directe dans l'application**, avec les rôles contributeur et data steward (validé le 28/11/2026 ; le détail sera vu avec la gestion des utilisateurs et des rôles). Pas d'import dans la page Données ; seul l'export (Excel, OpenMetadata) y reste. Une reprise initiale d'un dictionnaire existant du client pourra être un outil d'administration.
- **Périmètre** : environnement, workspace TMC et projet Talend se choisissent en haut de l'accueil et suivent l'utilisateur sur toutes les pages. Le code vient de Git (le même partout) ; l'environnement change les tasks, horaires, versions déployées et valeurs de contexte. Chez un client TAC, il n'y a pas de workspace : le filtre se limite à l'environnement (l'instance TAC) et au projet.
- Un TMC contient **plusieurs projets Talend** : les filtres projet et environnement sont présents sur presque tous les écrans (Accueil, Jobs, Orchestration, Lineage ; Données filtre les tables utilisées par un projet). Conséquence pour le modèle : chaque objet collecté porte son environnement, son workspace et son projet.
- **Deux versions du produit** (validé le 28/11/2026) :
  - **Version 1, vendable vite** (l'« audit flash ») : jobs et analyse Java, orchestration TMC, lineage au niveau des tables, catalogue des tables et colonnes avec leurs descriptions, export OpenMetadata.
  - **Version 2** : lineage colonne, glossaire confronté au code, données personnelles, utilisateurs et rôles (contributeur, data steward), connecteur TAC.
  - Hors périmètre : concurrencer les grands catalogues, profiler les données, promettre un lineage colonne complet, certifier la conformité RGPD.
- **La maquette de référence est la page « Version 2 · documentation »** (Accueil · Données · Jobs · Orchestration · Lineage). Elle montre le produit cible ; la version 1 en construit une partie. La page « Version 1 (archive) » n'est plus suivie.
- Phase A close le 28/11/2026 : les maquettes suffisent pour démarrer. Recherche et administration seront maquettées plus tard. On passe à la **phase B, collecteur TMC**.

## 6 bis. L'organisation du produit

**Deux précisions d'expert :**
- **Un workspace TMC n'est pas un projet Talend.** Un workspace peut recevoir des artefacts de plusieurs projets, et un projet peut être déployé dans plusieurs workspaces ou environnements. Côté TAC, les tasks pointent explicitement vers un projet, une branche, un job et une version.
- **Les tables n'appartiennent pas à un projet.** Plusieurs projets alimentent souvent le même DWH. Les bases et les tables forment donc un catalogue partagé, que chaque projet référence.

```
Plateforme (une connexion TMC ou TAC)
├── Environnements : DEV, REC, PROD
│     └── Workspaces (TMC) : plans, tasks, artefacts déployés
├── Projets Talend (le code, depuis Git)
│     └── Jobs, joblets, routines Java, contextes
└── Bases de données (catalogue partagé)
      └── Schémas (EDS, STG, DWH…) → tables → colonnes
```

**Les sections :**
- **Niveau global** : accueil, recherche, bases et tables, administration (connexions, utilisateurs, mises à jour).
- **Niveau projet** (`/projets/<nom>`) : vue d'ensemble, orchestration, jobs et code Java, tables utilisées, lineage de bout en bout, analyse d'impact, santé.

**Le lineage de bout en bout**, au cœur du produit. On le déplie niveau par niveau, et on peut le lire dans les deux sens :

```
Plan ─► Étape ─► Task ─► Artefact (version) ─► Job ─► Tables lues / écrites ─► Colonnes
```

| Nœud | Infos affichées |
|---|---|
| Plan | Déclencheur, étapes, dernière exécution, durée, statut |
| Task | Environnement, workspace, moteur, paramètres de contexte, dernière exécution |
| Artefact | Nom, version, date de publication, écart avec Git |
| Job | Composants, sous-jobs (tRunJob), code Java expliqué, tables lues et écrites |
| Table | Couche, colonnes, jobs qui l'alimentent, plans et heures qui l'alimentent |
| Colonne | Origine, transformations (tMap, Java, SQL), destinations |

Exemple de lecture inverse, depuis une table du DWH : « alimentée par le job X, lancé par la task Y du plan Z, chaque nuit à 02:00, dernière exécution OK en 12 min ».

**Les utilisateurs chez le client** (tous les quatre sont visés) :

| Profil | Ce qu'on met en avant |
|---|---|
| Développeurs Talend | Fiche job, code Java expliqué, lineage colonne, analyse d'impact |
| Exploitation | Planning de la nuit, exécutions, échecs, durées, chaîne plan → table |
| Métier et data | Fiche table, origine de la donnée, fraîcheur (« mise à jour à 02:15 ») |
| Managers | Tableau de bord du parc : volume, santé, risques, couverture de la documentation |

## 7. Les points de vigilance

- **Code opaque** : tJava, routines, SQL construit par concaténation. On l'analyse au maximum (voir la partie Java) et on le complète par des annotations.
- **Contextes dynamiques** : tContextLoad, contexte implicite, tRunJob dynamique.
- **Transformations hors Talend** : DWH chargé par des procédures stockées ou des composants ELT. Le lineage est alors dans le SQL de la base.
- **Vérité de production** : partir de Git et de la version déployée, pas d'un workspace de poste.
- **Promesse de couverture** : la mesurer en phase 0 avant de l'annoncer au client.

## 8. Les pistes commerciales

- Vendre d'abord un **audit flash** (la phase 0, outillée). Il finance le produit et enrichit l'analyseur.
- Prendre 2 ou 3 clients pilotes, au moins un TMC et un TAC, avec des SGBD différents.
- Installer chez le client par défaut (confidentialité). Un SaaS éventuellement plus tard.
- Arguments de vente :
  - documentation automatique ;
  - analyse d'impact ;
  - préparation de migration (TAC vers TMC / Qlik Talend Cloud, montée en 8.0) ;
  - RGPD ;
  - planning et performance de la nuit.
- À faire vérifier par un juriste :
  - ne pas utiliser la marque « Talend » dans le nom du produit (« pour Talend ») ;
  - ce que le contrat de partenariat Qlik/Talend dit des produits complémentaires ;
  - une clause sur l'utilisation des jobs clients, anonymisés, pour les tests.

## 9. La méthode de travail avec Claude Code

- Un dépôt Git et un `CLAUDE.md` à la racine du projet.
- Des tests sur des cas réels validés par l'expert métier : le lineage attendu de quelques jobs connus.
- Avancer par petites étapes, en suivant la feuille de route.
- Des skills plus tard, quand la procédure « ajouter un projet au catalogue » sera stabilisée.

## 10. Liens
- Whiteboard « Plan du catalogue Talend » : https://claude.ai/artifact/RFhmcg6pgX6ZXEyoFMbS4t
- Prototype « Catalogue Talend KEYRUS » : https://claude.ai/artifact/DC1TYdcbDsmgZv3KhHffJa
- Maquettes de la phase A : https://claude.ai/artifact/5jApxw7BpHmr1KPgQrCgef (page « Version 2 · documentation »)
- Design détaillé : `docs/design/01-modele-de-donnees.md` et `docs/design/02-ecrans.md`
