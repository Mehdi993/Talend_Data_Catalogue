# Talend Data Catalogue

Catalogue de données et lineage de bout en bout pour les plateformes Talend :
**orchestration (TMC ou TAC) → artefacts → jobs et code Java → tables → colonnes**.

L'outil lit les fichiers et les API (rien n'est exécuté) et génère une application web par projet.
Il fonctionne sans IA.

## État actuel : prototype

| Fichier | Rôle |
|---|---|
| `analyzer.py` | Lit les jobs Talend (`.item`, `.properties`) et produit `catalog.json` |
| `build_site.py` | Injecte `catalog.json` dans `template.html` et produit `catalogue.html` |
| `template.html` | L'application web : vue d'ensemble, jobs, lineage colonnes, santé |
| `DECISIONS.md` | Toutes les décisions du projet : architecture, feuille de route, organisation du produit |
| `CLAUDE.md` | Le contexte pour Claude Code |

## Utilisation

```
pip install -r requirements.txt
python analyzer.py "<dossier process d'un projet Talend>" catalog.json
python build_site.py catalog.json catalogue.html
```

Ouvrez ensuite `catalogue.html` dans un navigateur.

## Collecte TMC (phase B), en lecture seule

Le collecteur lit l'orchestration de TMC : environnements, workspaces, projets, artefacts (avec projet Studio, branche et commit Git), tasks, plans et prochaines exécutions. Il ne fait que des lectures (GET) et n'a besoin d'aucune bibliothèque externe.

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

Tests (sans réseau, avec un faux TMC) : `python -m unittest discover -s tests`

## Feuille de route

A. Design du produit → B. Orchestration (TMC, puis TAC) → C. Jobs et Java → D. Lineage tables → E. Lineage colonnes → F. Industrialisation.

Voir `DECISIONS.md` pour le détail.
