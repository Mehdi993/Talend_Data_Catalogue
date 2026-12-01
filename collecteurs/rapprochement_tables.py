"""Rapprochement table citée dans un job ↔ table de l'export de la base (standard 1.0). Python déterministe, sans IA.

Entrées : les tables citées (collecteurs/contenu_job.py : schéma résolu, nom, confiance) et les tables et vues
de l'export ({cle, schema, nom}). Sortie, pour chaque table citée :
- « reliée » : clé stable de la table, avec la confiance de la résolution du schéma ;
  si le schéma est vide (schéma par défaut de l'utilisateur), on cherche dans dbo, puis un nom unique dans la base
  (confiance « déduit ») ;
- « ignorée » : schéma exclu de l'analyse pour ce projet (configuration, pas l'extracteur) ;
- « ambiguë » : schéma inconnu et nom présent dans plusieurs schémas ;
- « absente de la base » : schéma et nom connus, mais pas dans l'export ;
- « non résolue » : nom ou schéma calculé à l'exécution (globalMap, contexte absent…).
"""

from collections import defaultdict


def indexer(objets, casse=False):
    """objets : [{cle, schema, nom}] (tables et vues). Renvoie l'index (schéma, nom) → clé et nom → [clés]."""
    n = (lambda x: x) if casse else (lambda x: x.upper())
    par_schema, par_nom = {}, defaultdict(list)
    for o in objets:
        par_schema[(n(o["schema"]), n(o["nom"]))] = o["cle"]
        par_nom[n(o["nom"])].append((n(o["schema"]), o["cle"]))
    return {"par_schema": par_schema, "par_nom": par_nom, "n": n}


def relier_table(t, index, ignores=()):
    """t : table citée par un job. Renvoie {statut, cle, confiance, schema}."""
    n = index["n"]
    ignores = {n(s) for s in ignores}
    nom, schema = n(t.get("table") or ""), n(t.get("schema") or "")
    if not nom or t.get("confiance") == "non résolu":
        return {"statut": "non résolue", "cle": "", "confiance": "non résolu", "schema": schema}
    if schema:
        if schema in ignores:
            return {"statut": "ignorée", "cle": "", "confiance": t["confiance"], "schema": schema}
        cle = index["par_schema"].get((schema, nom))
        return {"statut": "reliée" if cle else "absente de la base", "cle": cle or "",
                "confiance": t["confiance"], "schema": schema}
    # Schéma vide : le schéma par défaut de l'utilisateur de connexion, le plus souvent dbo.
    cle = index["par_schema"].get((n("dbo"), nom))
    if cle:
        return {"statut": "reliée", "cle": cle, "confiance": "déduit", "schema": n("dbo")}
    candidats = [(s, c) for s, c in index["par_nom"].get(nom, []) if s not in ignores]
    if len(candidats) == 1:
        return {"statut": "reliée", "cle": candidats[0][1], "confiance": "déduit", "schema": candidats[0][0]}
    if candidats:
        return {"statut": "ambiguë", "cle": "", "confiance": "non résolu", "schema": ""}
    if any(s in ignores for s, _ in index["par_nom"].get(nom, [])):
        return {"statut": "ignorée", "cle": "", "confiance": "déduit", "schema": ""}
    return {"statut": "absente de la base", "cle": "", "confiance": t["confiance"], "schema": ""}


def job_hors_perimetre(statuts):
    """Un job est masqué pour ce projet s'il cite des tables et qu'elles sont toutes dans des schémas ignorés."""
    return bool(statuts) and all(s == "ignorée" for s in statuts)
