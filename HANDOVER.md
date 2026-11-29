# HANDOVER.md : reprendre le projet dans Claude Code Desktop

Ce document permet à une nouvelle session Claude Code de reprendre le travail **sans que Mehdi ait à réexpliquer le projet**. Il résume environ trois semaines de travail dans claude.ai (du 12 au 30/11/2026).

## 1. À lire, dans cet ordre

1. `CLAUDE.md` : les règles permanentes (chargé automatiquement).
2. Ce fichier.
3. `PROGRESS.md` puis `ROADMAP.md` : où on en est, et la suite.
4. `DECISIONS.md` : toutes les décisions, avec leur justification. Lire d'abord la section 0, qui liste les décisions remplacées.
5. Selon la tâche :
   - `ARCHITECTURE.md` (technique) ;
   - `REQUIREMENTS.md` (besoins, version 1 ou version 2) ;
   - `DESIGN.md` (interface) ;
   - `docs/design/` (modèle, écrans, règles d'analyse).

## 2. Le projet en cinq phrases

- Mehdi travaille chez KEYRUS. Son entreprise a vendu Talend (Cloud avec TMC, ou on-prem avec TAC) à une vingtaine de clients. Il veut leur vendre un outil qui **documente et explique** leur existant Talend.
- L'outil montre ce qui tourne et quand (plans, tasks, artefacts), ce que fait le code (jobs, Java), sur quelles tables et colonnes, et avec quel sens métier (descriptions, glossaire).
- Son atout face à OpenMetadata, DataHub ou Collibra : **la compréhension fine de Talend**, surtout l'analyse du **code Java** (tJava, tJavaRow, routines) dans la **fiche job**, qui est le cœur du produit.
- Il fonctionne seul ou alimente un catalogue existant par export OpenMetadata. Ce n'est pas un outil de monitoring.
- Version 1 vendable vite (« audit flash »), version 2 complète. Phase A (design) close, phase B (collecteur TMC) en cours.

## 3. Comment travailler avec Mehdi

- Il est **expert Talend et débutant avec Claude Code**. Expliquer chaque commande à lancer, pas à pas, en français simple.
- Il demande explicitement de :
  - **rappeler l'objectif** du produit à chaque séance ;
  - le **challenger** et lui **poser des questions** ;
  - travailler en **expert Talend et data governance** ;
  - le prévenir de toute remarque, correction, meilleure approche, skill ou ajout utile.
- **Avancer par petites étapes qu'il valide.** Ne pas reconstruire, ne pas changer une décision sans son accord, ne pas ajouter de fonctionnalité non demandée.
- Un commit par étape validée, avec un message clair en français.
- Il préfère voir quelque chose de concret (maquette, résultat) plutôt que de longues explications.
- Retours qu'il a déjà donnés, à ne pas refaire :
  - trop d'informations sur un écran ;
  - parler de monitoring ;
  - la frise de 24 heures ;
  - le mot « Catalogue » pour la liste des jobs ;
  - un bouton d'import dans la page Données.

## 4. L'environnement

| Élément | Emplacement |
|---|---|
| Dépôt Git (copie locale) | `D:\IA\Talend_Data_Catalogue` depuis le 30/11/2026 (l'ancien `D:\claude\talend_catalogue` n'est plus utilisé) |
| Dépôt GitHub | https://github.com/Mehdi993/Talend_Data_Catalogue (branche `main`) |
| Projets Talend de Mehdi (Studio) | `D:\TALEND\Personal_Talend_Projects\STUDIO_EIGHT\studio\workspace` (projets KEYRUS et RAM_PROJECT) |
| Jobs d'exercice du prototype | `…\workspace\KEYRUS\process\Data_Processing` (14 jobs) |
| Maquettes en ligne | https://claude.ai/artifact/5jApxw7BpHmr1KPgQrCgef (page « Version 2 · documentation ») |
| Maquettes (fichiers) | `maquettes/project/V2*.dc.html` |
| Whiteboard du plan initial | https://claude.ai/artifact/RFhmcg6pgX6ZXEyoFMbS4t |
| Prototype publié | https://claude.ai/artifact/DC1TYdcbDsmgZv3KhHffJa |

**Différence importante avec claude.ai.** Dans claude.ai, Claude travaillait dans un espace distant, sans accès à TMC : Mehdi devait lancer le collecteur lui-même. **Dans Claude Code Desktop, les commandes s'exécutent sur le PC de Mehdi**, donc Claude peut lancer `python collecte_tmc.py` lui-même, à deux conditions :
- **Ne jamais demander le jeton dans la conversation.** Mehdi définit `TMC_TOKEN` et `TMC_REGION` lui-même, dans le terminal qui lance Claude Code ou dans ses variables d'environnement Windows. Ne jamais l'écrire dans un fichier du dépôt.
- **Ne lancer que des lectures.** Aucun job, aucune écriture dans TMC, TAC ou une base.

## 5. Les commandes

```
pip install -r requirements.txt
python analyzer.py "<dossier process>" catalog.json
python build_site.py catalog.json catalogue.html      # ouvrir catalogue.html, pas template.html
python collecte_tmc.py [--environnement PROD] [--jours 7] [--sans-prochaines]
python -m unittest discover -s tests
```

## 6. La toute prochaine action

1. Demander à Mehdi s'il a créé les variables d'environnement utilisateur Windows `TMC_TOKEN` et `TMC_REGION`, puis lancer `collecte_tmc.py` selon la procédure de `PROGRESS.md` (rubrique « En cours »). Lire aussi la rubrique « Séance de reprise (30/11/2026) » : incohérences relevées et avis sur les maquettes, en attente de validation.
2. Lire `exports/tmc/<date>/resume.md` et `orchestration.json`, et vérifier avec lui les points listés dans `PROGRESS.md`, rubrique « En cours ».
3. Corriger le collecteur si besoin, avec des tests.
4. Proposer l'étape suivante, priorité 2 de `ROADMAP.md`, et lui poser la question du choix : site statique ou application Django.

## 7. Les questions encore ouvertes

Elles sont listées à la fin de `ROADMAP.md` : client pilote, compte TMC, dépôts Git des clients, export des métadonnées, prix de l'audit flash, juridique. Un point technique s'y ajoute : **la répartition fine des fonctions entre la version 1 et la version 2** dans `REQUIREMENTS.md`. Les grandes lignes ont été validées par Mehdi ; le détail fonction par fonction est une proposition, à lui faire confirmer.

## 8. Ce qui n'a pas pu être transmis

- **La conversation complète.** Elle a été résumée à plusieurs reprises : certains échanges anciens ne sont plus disponibles mot pour mot. Les décisions qu'ils contenaient sont dans `DECISIONS.md` et `docs/design/`.
- **Le moteur d'affichage des maquettes** (`support.js` de Claude Design) n'est pas inclus : les fichiers `.dc.html` ne s'affichent correctement que dans Claude Design, au lien ci-dessus. `DESIGN.md` décrit tout ce qu'il faut pour les reproduire.
- **Le contenu du Whiteboard** « Plan du catalogue Talend » n'a pas été exporté. Il datait du 12/11/2026 et ses décisions sont reprises et mises à jour dans `DECISIONS.md`.
- **Aucune donnée TMC réelle** : la collecte n'a jamais été lancée.
- **Les jobs Talend de Mehdi et les sorties du prototype** (`catalog.json`, `catalogue.html`) ne sont pas dans Git, et c'est voulu. Ils se régénèrent avec `analyzer.py` et `build_site.py` depuis le dossier des jobs. L'archive de transfert en contient une copie à part, dans `hors_git/`.
- **Aucun secret** n'est transmis : il n'y en a aucun dans le projet.
