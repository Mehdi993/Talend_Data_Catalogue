# Talend Data Catalogue

Catalogue de données et lineage de bout en bout pour les plateformes Talend :
**orchestration (TMC ou TAC) → artefacts → jobs et code Java → tables → colonnes**.

L'outil **documente et explique l'existant** : ce qui tourne, quand, avec quel code Java, sur quelles tables, avec quel sens métier. Il lit les fichiers et les API **en lecture seule** (rien n'est exécuté), fonctionne **sans IA**, et peut alimenter un catalogue existant (export OpenMetadata). Ce n'est pas un outil de monitoring.

Nom de travail. Le nom commercial ne doit pas reprendre la marque Talend.

## État actuel

- **Prototype** : analyse d'un dossier de jobs et site statique avec lineage colonne.
- **Phase A close** : design du produit et maquettes de la version 2.
- **Phase B en cours** : collecteur TMC écrit et testé sur un faux TMC, à valider sur un vrai TMC.

Détail dans `PROGRESS.md`, suite dans `ROADMAP.md`.

## Le contenu du dépôt

| Élément | Rôle |
|---|---|
| `analyzer.py` | Lit les jobs Talend (`.item`, `.properties`) et produit `catalog.json` |
| `build_site.py`, `template.html` | Produisent le site du prototype `catalogue.html` |
| `collecte_tmc.py`, `collecteurs/tmc.py` | Collecte de l'orchestration TMC, en lecture seule |
| `tests/` | Tests sans réseau (faux TMC) |
| `maquettes/` | Maquettes validées (Claude Design), référence : `V2*.dc.html` |
| `docs/design/` | Modèle de données, écrans, règles d'analyse |
| `CLAUDE.md` | Instructions permanentes pour Claude Code |
| `HANDOVER.md` | Tout le contexte pour reprendre le travail |
| `REQUIREMENTS.md` | Besoins fonctionnels et techniques (version 1, version 2) |
| `ARCHITECTURE.md` | Architecture technique, actuelle et cible |
| `DESIGN.md` | Couleurs, polices, composants et écrans validés |
| `DECISIONS.md` | Décisions et justifications |
| `PROGRESS.md`, `ROADMAP.md` | Avancement et prochaines étapes |

## Installation

Prérequis : Python 3.11 ou plus, Git.

```
git clone https://github.com/Mehdi993/Talend_Data_Catalogue.git
cd Talend_Data_Catalogue
pip install -r requirements.txt
python -m unittest discover -s tests
```

## Utilisation

### Analyser un dossier de jobs (prototype)

```
python analyzer.py "<dossier process d'un projet Talend>" catalog.json
python build_site.py catalog.json catalogue.html
```

Ouvrez ensuite `catalogue.html` dans un navigateur (pas `template.html`).

### Collecter l'orchestration TMC, en lecture seule

Le collecteur lit les environnements, workspaces, projets, artefacts (avec projet Studio, branche et commit Git), tasks, plans et prochaines exécutions. Il ne fait que des lectures (GET) et n'a besoin d'aucune bibliothèque externe.

Dans PowerShell, depuis le dossier du projet :

```
$env:TMC_TOKEN = "votre jeton"     # valable pour cette fenêtre seulement, jamais dans un fichier
$env:TMC_REGION = "eu"             # eu, us, us-west, ap ou au
python collecte_tmc.py
```

Options : `--environnement PROD` (répétable), `--jours 7`, `--sans-prochaines`.

Les résultats vont dans `exports/tmc/<date>/` (exclu de Git) :
- `orchestration.json` : le modèle commun, celui qu'utilisera l'outil ;
- `resume.md` : un résumé lisible pour vérifier la collecte ;
- `brut.json` : les réponses de l'API, valeurs des paramètres sensibles masquées.

## Feuille de route

A. Design du produit (fait) → B. Orchestration (TMC, puis TAC) → C. Jobs et Java → D. Lineage tables → E. Lineage colonnes → F. Industrialisation. Voir `ROADMAP.md`.
