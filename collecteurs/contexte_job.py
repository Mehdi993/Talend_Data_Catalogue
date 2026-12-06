"""Contexte d'un job et ce qui le remplace à l'exécution. Lecture statique du .item, sans IA, rien n'est exécuté.

Les valeurs lues dans le Studio (contexte de référence, PROD par défaut) ne sont pas toujours celles de
l'exécution. Trois mécanismes les remplacent :
- les paramètres de la task TMC (ou du plan de TAC), lus par le collecteur d'orchestration ;
- un tContextLoad actif dans le job, alimenté par un fichier ou une table ;
- le chargement implicite du contexte (onglet « Extra » du job, ou réglage du projet : .settings/project.settings).
Ici : les valeurs du contexte de référence (secrets masqués), les tContextLoad et le chargement implicite.
"""

import json
import re

SECRET = re.compile(r"pass|pwd|secret|token|key|credential", re.IGNORECASE)
MASQUE = "***"


def _local(e):
    return e.tag.rsplit("}", 1)[-1]


def _texte(v):
    v = (v or "").strip()
    return v[1:-1] if len(v) >= 2 and v[0] == v[-1] == '"' else v


def variables_du_contexte(racine, nom):
    """[{nom, valeur, type}] du contexte nommé ; une valeur secrète (type Password ou nom évocateur) est masquée."""
    for e in racine:
        if _local(e) == "context" and e.get("name") == nom:
            res = []
            for cp in e:
                if _local(cp) != "contextParameter" or not cp.get("name"):
                    continue
                type_ = (cp.get("type") or "").replace("id_", "")
                secret = type_ == "Password" or SECRET.search(cp.get("name"))
                res.append({"nom": cp.get("name"), "valeur": MASQUE if secret else (cp.get("value") or ""),
                            "type": type_})
            return res
    return []


def parametres_du_job(racine):
    """Paramètres du job (onglets « Extra » et « Stats & Logs ») : <parameters><elementParameter …/>."""
    return {p.get("name"): p.get("value") for e in racine if _local(e) == "parameters"
            for p in e if _local(p) == "elementParameter" and p.get("name")}


def chargement_implicite(p):
    """Chargement implicite déclaré dans le job ; « projet » : le job suit le réglage du projet (à compléter)."""
    return {"projet": p.get("IMPLICITCONTEXT_USE_PROJECT_SETTINGS") == "true",
            "actif": p.get("IMPLICIT_TCONTEXTLOAD") == "true", "source": _source_implicite(p)}


def _source_implicite(p):
    if p.get("FROM_FILE_FLAG_IMPLICIT_CONTEXT") == "true" or (_texte(p.get("IMPLICIT_TCONTEXTLOAD_FILE")) and
                                                                p.get("FROM_DATABASE_FLAG_IMPLICIT_CONTEXT") != "true"):
        return f"fichier {_texte(p.get('IMPLICIT_TCONTEXTLOAD_FILE'))}".strip()
    if p.get("FROM_DATABASE_FLAG_IMPLICIT_CONTEXT") == "true":
        table = _texte(p.get("TABLE_IMPLICIT_CONTEXT") or p.get("DBTABLE_IMPLICIT_CONTEXT"))
        return f"table {table}".strip()
    return ""


def reglage_du_projet(contenu):
    """Chargement implicite réglé pour tout le projet (.settings/project.settings, JSON du Studio), ou None."""
    try:
        d = json.loads(contenu)
    except (TypeError, ValueError):
        return None
    params = {}

    def parcourir(x):
        if isinstance(x, dict):
            if "name" in x and "value" in x and isinstance(x["name"], str):
                params.setdefault(x["name"], str(x["value"]))
            for v in x.values():
                parcourir(v)
        elif isinstance(x, list):
            for v in x:
                parcourir(v)
    parcourir(d)
    if "IMPLICIT_TCONTEXTLOAD" not in params:
        return None
    return {"actif": params["IMPLICIT_TCONTEXTLOAD"] == "true", "source": _source_implicite(params)}


def chargements_explicites(composants, liens):
    """tContextLoad actifs : [{composant, source}] où source est le composant qui lit les valeurs (fichier, table,
    requête), trouvé en remontant le flux de données (tMap, tFilterRow… traversés)."""
    par_nom = {c["nom"]: c for c in composants}

    def quoi(x):
        p = x.get("params", {})
        return _texte(p.get("FILENAME")) or _texte(p.get("TABLE")) or _texte(p.get("QUERY"))[:80]

    def amont(nom):
        return [l["source"] for l in liens if l["cible"] == nom and l["type"] in ("FLOW", "MAIN")]

    res = []
    for c in composants:
        if c["type"] != "tContextLoad" or not c["actif"]:
            continue
        sources, vus, a_voir = [], {c["nom"]}, amont(c["nom"])
        while a_voir:
            a = a_voir.pop(0)
            if a in vus:
                continue
            vus.add(a)
            x = par_nom.get(a, {})
            plus = amont(a)
            if quoi(x) or not plus:
                sources.append(f"{a} ({x.get('type', '')}{' : ' + quoi(x) if quoi(x) else ''})")
            else:
                a_voir.extend(plus)
        res.append({"composant": c["nom"], "source": ", ".join(sources)})
    return res


def variables_utilisees(*expressions):
    """Variables de contexte citées par des expressions Java (nom de table, schéma, requête)."""
    return sorted({m for e in expressions for m in re.findall(r"context\.(\w+)", e or "")})
