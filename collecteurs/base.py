"""Lecture d'un export de métadonnées de base de données au standard 1.0 (docs/design/04-metadonnees-base.md).

L'export est produit chez le client par une requête en lecture seule (extracteurs/sqlserver.sql pour SQL Server).
Ce module ne se connecte à aucune base : il lit le fichier JSON, le vérifie et le met à plat, objet par objet.
Python déterministe, bibliothèque standard seulement.
"""

import json
from collections import Counter
from pathlib import Path

VERSIONS_ACCEPTEES = ("1.",)
TYPES = ("TABLE", "VIEW", "PROCEDURE", "FUNCTION", "TRIGGER", "SYNONYM", "SEQUENCE")
# Préfixe de la clé stable : les vues sont lues et écrites par les jobs comme des tables.
PREFIXES = {"TABLE": "table", "VIEW": "table", "PROCEDURE": "procedure", "FUNCTION": "fonction",
            "TRIGGER": "trigger", "SYNONYM": "synonyme", "SEQUENCE": "sequence"}
# Champs gardés à part ; tout le reste de l'objet (colonnes, index, clés, dépendances…) va dans « details ».
CHAMPS_A_PART = {"object_id", "schema_name", "object_name", "qualified_name", "object_type", "native_object_type",
                 "object_type_code", "create_date", "modify_date", "description", "estimated_row_count",
                 "sql_definition", "source_code_status"}


def lire(chemin):
    """Lit et vérifie un fichier metadata.json. Lève ValueError avec un message en français s'il n'est pas conforme."""
    chemin = Path(chemin)
    if not chemin.exists():
        raise FileNotFoundError(f"Fichier introuvable : {chemin}")
    try:
        d = json.loads(chemin.read_text(encoding="utf-8-sig"))
    except json.JSONDecodeError as e:
        raise ValueError(f"{chemin.name} n'est pas un JSON valide (ligne {e.lineno}) : export incomplet ?") from e
    if not isinstance(d, dict):
        raise ValueError(f"{chemin.name} : un objet JSON est attendu à la racine.")
    version = str(d.get("metadata_version") or "")
    if not version.startswith(VERSIONS_ACCEPTEES):
        raise ValueError(f"{chemin.name} : version du standard « {version} » non prise en charge (1.x attendue).")
    for champ in ("database_engine", "database_name"):
        if not d.get(champ):
            raise ValueError(f"{chemin.name} : champ obligatoire « {champ} » absent.")
    if not isinstance(d.get("schemas"), list):
        raise ValueError(f"{chemin.name} : la liste « schemas » est absente.")
    return d


def sensible_a_la_casse(d):
    """Les noms sont-ils sensibles à la casse ? SQL Server : selon la collation (_CS_ ou _CI_)."""
    if "case_sensitive" in d:
        return bool(d["case_sensitive"])
    return "_CS_" in (d.get("database_collation") or "").upper()


def cle(type_objet, base_logique, schema, nom, casse=False):
    """Clé stable, la même d'un environnement à l'autre : table:<base logique>.<schéma>.<nom>."""
    texte = f"{base_logique}.{schema}.{nom}"
    return f"{PREFIXES.get(type_objet, 'objet')}:{texte if casse else texte.upper()}"


def objets(d, base_logique):
    """Met l'export à plat : un dictionnaire par objet (table, vue, procédure…), avec sa clé stable."""
    casse = sensible_a_la_casse(d)
    for s in d["schemas"]:
        schema = s.get("schema_name") or ""
        for o in s.get("objects") or []:
            t = o.get("object_type") or "AUTRE"
            details = {k: v for k, v in o.items() if k not in CHAMPS_A_PART and v not in (None, [], {})}
            yield {
                "cle": cle(t, base_logique, schema, o.get("object_name") or "", casse),
                "schema": schema, "nom": o.get("object_name") or "", "type": t,
                "type_natif": o.get("native_object_type") or "",
                "description": o.get("description") or "",
                "lignes": o.get("estimated_row_count"),
                "cree_le": o.get("create_date") or "", "modifie_le": o.get("modify_date") or "",
                "code": o.get("sql_definition") or "", "statut_code": o.get("source_code_status") or "",
                "nb_colonnes": len(o.get("columns") or []),
                # Index nommés (le « tas » d'une table SQL Server sans index cluster n'a pas de nom).
                "nb_index": sum(1 for i in o.get("indexes") or [] if i.get("index_name")),
                "sans_index_cluster": t == "TABLE" and not any(
                    "CLUSTERED" in (i.get("index_type") or "") and "NONCLUSTERED" not in (i.get("index_type") or "")
                    for i in o.get("indexes") or []),
                "details": details,
            }


def bilan(d, base_logique):
    """Chiffres de l'export, pour la ligne de commande et le résumé."""
    liste = list(objets(d, base_logique))
    tables = [o for o in liste if o["type"] == "TABLE"]
    return {
        "schemas": [s.get("schema_name") for s in d["schemas"]],
        "schemas_invisibles": [s.get("schema_name") for s in d.get("requested_schemas") or []
                               if not s.get("is_visible")],
        "par_type": dict(Counter(o["type"] for o in liste)),
        "colonnes": sum(o["nb_colonnes"] for o in liste),
        "tables_vides": sum(1 for o in tables if o["lignes"] == 0),
        "tables_sans_index": sum(1 for o in tables if not o["nb_index"]),
        "sans_description": sum(1 for o in liste if o["type"] in ("TABLE", "VIEW") and not o["description"]),
        "code_indisponible": sum(1 for o in liste if o["statut_code"] == "UNAVAILABLE"),
    }
