"""Fiabilité du lineage d'un job : complet, partiel ou non fiable, avec les raisons. Python déterministe, sans IA.

Le lineage est lu dans le code du job, sans l'exécuter : ce qui n'est connu qu'à l'exécution (SQL construit par
concaténation, nom de table calculé, sous-job choisi à l'exécution, SQL exécuté depuis le Java) le rend incomplet.
Le produit le dit job par job plutôt que de montrer un lineage faussement sûr.
- « non fiable » : les tables touchées ne peuvent pas être connues (SQL exécuté depuis le Java, ou aucune des
  tables écrites n'est résolue) ;
- « partiel » : une partie des tables manque ou n'est que déduite ;
- « complet » : tout ce que le job lit et écrit est lu dans ses composants et ses requêtes.
Calculée à l'import (jobs/importeur.py, separer), quand le code Java est encore dans le contenu.
"""

import re

NIVEAUX = ("complet", "partiel", "non fiable")
LIBELLES = {"complet": "Lineage complet", "partiel": "Lineage partiel", "non fiable": "Lineage non fiable"}

# Requête SQL exécutée à la main dans un bloc Java (JDBC) : ses tables échappent aux composants.
SQL_JAVA = re.compile(r"\.(?:executeUpdate|executeQuery|executeLargeUpdate|execute|addBatch)\s*\(|"
                      r"\b(?:prepareStatement|prepareCall|createStatement)\s*\(")
NOM_SIMPLE = re.compile(r"[\w\[\]\".]+")
COMMENTAIRE = re.compile(r'("(?:[^"\\]|\\.)*")|//[^\n]*|/\*.*?\*/', re.DOTALL)


def _sans_commentaires(code):
    return COMMENTAIRE.sub(lambda m: m.group(1) or "", code or "")


def fiabilite_lineage(contenu):
    """{"niveau", "raisons": [{"code", "libelle", "detail", "niveau"}]} pour un contenu de job (avec son Java)."""
    c = contenu or {}
    raisons = []

    def ajouter(code, niveau, libelle, elements):
        elements = sorted(set(e for e in elements if e))
        if elements:
            raisons.append({"code": code, "niveau": niveau, "libelle": libelle, "detail": ", ".join(elements[:6])
                            + (f" et {len(elements) - 6} autres" if len(elements) > 6 else "")})

    tables = c.get("tables", [])
    java = [b["composant"] for b in c.get("java", [])
            if any(SQL_JAVA.search(_sans_commentaires(p.get("code"))) for p in b.get("parties", []))]
    ajouter("java", "non fiable", "SQL exécuté depuis le code Java : ses tables ne sont pas lues", java)
    ecrites = [t for t in tables if t["mode"] == "écrite"]
    # Nom de table inconnu (variable non résolue) ; à part, nom connu mais schéma inconnu (connexion d'un autre job).
    # Un nom simple (« ODS.T », lu dans une requête) est connu même si sa résolution reste incertaine.
    nom_connu = lambda t: bool(t.get("table") or NOM_SIMPLE.fullmatch(t.get("nom") or ""))
    inconnu = lambda t: t.get("confiance") == "non résolu" and not nom_connu(t) and not t.get("candidats")
    inconnues = [t for t in tables if inconnu(t)]
    if ecrites and all(inconnu(t) for t in ecrites):
        ajouter("ecrites", "non fiable", "Aucune table écrite n'a pu être identifiée", [t["composant"] for t in ecrites])
        inconnues = [t for t in inconnues if t["mode"] != "écrite"]
    ajouter("non_resolue", "partiel", "Table au nom inconnu à la lecture du code (variable non résolue)",
            [t["composant"] for t in inconnues])
    ajouter("schema", "partiel", "Schéma inconnu (connexion ouverte par un autre job ou variable non résolue)",
            [t["composant"] for t in tables if t.get("confiance") == "non résolu" and nom_connu(t)])
    ajouter("calculee", "partiel", "Table choisie à l'exécution : tables possibles déduites du code",
            [t["composant"] for t in tables if t.get("candidats")])
    ajouter("concatene", "partiel", "SQL construit par concaténation : tables lues en partie",
            [n for x in c.get("constats", []) if x.get("regle") == "S02" for n in x.get("composants") or ["requête"]])
    ajouter("sql_non_analyse", "partiel", "Requête SQL non analysée (syntaxe non reconnue)",
            [r["composant"] for r in c.get("requetes_non_analysees", [])])
    ajouter("sous_job", "partiel", "Sous-job choisi à l'exécution (tRunJob dynamique)",
            [s["composant"] for s in c.get("sous_jobs", []) if s.get("dynamique")])
    niveau = max((r["niveau"] for r in raisons), key=NIVEAUX.index, default="complet")
    return {"niveau": niveau, "raisons": raisons}


def fiabilite_du_job(contenu):
    """Celle calculée à l'import, sinon (lecture plus ancienne) recalculée sans le Java."""
    c = contenu or {}
    return c.get("fiabilite_lineage") or fiabilite_lineage(c)
