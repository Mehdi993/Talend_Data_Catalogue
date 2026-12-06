"""Contexte d'un job à l'exécution : valeurs du Studio comparées à celles que donnent les tasks qui le lancent,
et chargements du contexte à l'exécution (tContextLoad, chargement implicite). Python déterministe, sans IA.

Les valeurs du Studio (contexte de référence) servent à résoudre les tables du lineage : si une task TMC les
remplace par une autre valeur, le lineage lu dans le code peut être faux pour cette exécution. On le signale.
"""

from .fiabilite import NIVEAUX

MASQUE = "***"


def _brut(v):
    """Valeur comparable : guillemets autour retirés (une valeur saisie « "*.csv" » dans le Studio vaut *.csv)."""
    v = str(v or "").strip()
    return v[1:-1] if len(v) >= 2 and v[0] == v[-1] == '"' else v


def contexte_a_l_execution(contenu, tasks):
    """tasks : objets Task (orchestration) qui lancent le job. Renvoie
    {"reference", "remplacees": [{nom, studio, executions: [{task, environnement, valeur}], tables}],
     "identiques", "chargements": [phrases], "tables_touchees": [noms]}."""
    c = contenu or {}
    studio = {v["nom"]: v["valeur"] for v in c.get("contexte", [])}
    tables_par_variable = {}
    for t in c.get("tables", []):
        for v in t.get("variables") or ():
            tables_par_variable.setdefault(v, set()).add(t.get("nom") if t.get("table") or "(" not in t.get("nom", "")
                                                          else "table au nom calculé")
    remplacees, identiques = [], 0
    for nom in sorted(studio):
        executions = []
        for task in tasks:
            p = task.parametres or {}
            if nom not in p:
                continue
            valeur = p[nom]
            if MASQUE in (valeur, studio[nom]) or _brut(valeur) == _brut(studio[nom]):
                continue
            executions.append({"task": task.nom, "environnement": task.environnement, "valeur": valeur})
        if executions:
            remplacees.append({"nom": nom, "studio": studio[nom], "executions": executions,
                               "tables": sorted(tables_par_variable.get(nom, ()))})
        elif any(nom in (t.parametres or {}) for t in tasks):
            identiques += 1
    chargements = [f"{x['composant']} charge le contexte à l'exécution" + (f" depuis {x['source']}" if x["source"] else "")
                   for x in c.get("chargements_contexte", [])]
    implicite = c.get("chargement_implicite") or {}
    if implicite.get("actif"):
        chargements.append("Chargement implicite du contexte" + (" (réglage du projet)" if implicite.get("projet") else "")
                           + (f" depuis {implicite['source']}" if implicite.get("source") else ""))
    elif implicite.get("projet") and implicite.get("actif") is None:
        chargements.append("Chargement implicite : le job suit le réglage du projet, qui n'a pas pu être lu")
    return {"reference": c.get("contexte_reference", ""), "remplacees": remplacees, "identiques": identiques,
            "chargements": chargements, "nb_variables": len(studio),
            "tables_touchees": sorted({n for r in remplacees for n in r["tables"]})}


def fiabilite_a_l_execution(fiabilite, contexte):
    """Ajoute à la fiabilité du lineage (jobs/fiabilite.py) ce que l'exécution change : tables nommées avec une
    variable que la task remplace, contexte chargé à l'exécution. Renvoie une nouvelle fiabilité."""
    raisons = list(fiabilite["raisons"])
    if contexte["tables_touchees"]:
        raisons.append({"code": "contexte_task", "niveau": "partiel",
                        "libelle": "Table nommée avec une variable de contexte que la task remplace à l'exécution",
                        "detail": ", ".join(contexte["tables_touchees"][:6])})
    if contexte["chargements"]:
        raisons.append({"code": "contexte_charge", "niveau": "partiel",
                        "libelle": "Contexte chargé à l'exécution : valeurs inconnues à la lecture du code",
                        "detail": " ; ".join(contexte["chargements"])})
    niveau = max([fiabilite["niveau"]] + [r["niveau"] for r in raisons], key=NIVEAUX.index)
    return {"niveau": niveau, "raisons": raisons}
