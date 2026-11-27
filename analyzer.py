"""
Analyseur statique de jobs Talend.
Lit les fichiers .item / .properties d'un dossier (sans rien exécuter)
et produit un catalogue JSON : jobs, composants, liens, schémas,
lineage colonne par colonne, et constats qualité / performance.

Usage : python analyzer.py <dossier_jobs> <sortie.json>
"""
import glob
import json
import os
import re
import sys
from collections import defaultdict
from datetime import datetime

from lxml import etree

# ---------------------------------------------------------------- catégories
SOURCES = {"tFixedFlowInput", "tRowGenerator", "tFileInputDelimited", "tFileInputExcel",
           "tFileInputJSON", "tFileInputXML", "tFileInputPositional"}
SINKS = {"tLogRow", "tFileOutputDelimited", "tFileOutputExcel", "tFileOutputJSON",
         "tFileOutputXML", "tBufferOutput"}
BLOCKING = {  # composants qui chargent tout le flux en mémoire avant de produire
    "tSortRow": "trie tout le flux en mémoire",
    "tAggregateRow": "agrège tout le flux en mémoire",
    "tUniqRow": "garde toutes les clés en mémoire pour détecter les doublons",
    "tDenormalize": "regroupe toutes les lignes en mémoire",
}
COMPONENT_DOC = {
    "tFixedFlowInput": "Génère des lignes saisies en dur dans le job.",
    "tLogRow": "Affiche les lignes dans la console (débogage).",
    "tReplicate": "Duplique un flux vers plusieurs sorties identiques.",
    "tMap": "Mappe, transforme, joint et filtre les colonnes.",
    "tAggregateRow": "Regroupe les lignes et calcule des agrégats (somme, moyenne…).",
    "tAggregateSortedRow": "Agrège un flux déjà trié (plus économe en mémoire).",
    "tSortRow": "Trie les lignes selon une ou plusieurs colonnes.",
    "tConvertType": "Convertit le type des colonnes.",
    "tFilterColumns": "Ne garde qu'une partie des colonnes.",
    "tFilterRow": "Filtre les lignes selon des conditions.",
    "tJoin": "Joint le flux principal à un flux de référence (lookup).",
    "tNormalize": "Éclate une valeur multiple en plusieurs lignes.",
    "tDenormalize": "Regroupe plusieurs lignes en une seule valeur concaténée.",
    "tReplace": "Remplace des chaînes dans certaines colonnes.",
    "tSampleRow": "Extrait certaines lignes par leur numéro.",
    "tSplitRow": "Découpe chaque ligne d'entrée en plusieurs lignes de sortie.",
    "tUniqRow": "Sépare les lignes uniques des doublons.",
    "tUnite": "Fusionne plusieurs flux en un seul (UNION ALL).",
    "tRunJob": "Appelle un autre job.",
}
TYPE_LABEL = {"id_String": "String", "id_Integer": "Integer", "id_Date": "Date",
              "id_Double": "Double", "id_Float": "Float", "id_Long": "Long",
              "id_BigDecimal": "BigDecimal", "id_Boolean": "Boolean", "id_Object": "Object"}


def unq(v):
    if v is None:
        return ""
    v = v.strip()
    if len(v) >= 2 and v[0] == '"' and v[-1] == '"':
        return v[1:-1]
    return v


def params_of(node):
    simple, tables = {}, {}
    for e in node.findall("elementParameter"):
        name = e.get("name")
        if e.get("field") == "TABLE":
            rows, cur, first = [], {}, None
            for x in e.findall("elementValue"):
                ref = x.get("elementRef")
                if first is None:
                    first = ref
                elif ref == first:
                    rows.append(cur)
                    cur = {}
                cur[ref] = x.get("value")
            if cur:
                rows.append(cur)
            tables[name] = rows
        else:
            simple[name] = e.get("value")
    return simple, tables


def category(ctype):
    if ctype in SOURCES or (ctype.endswith("Input") and ctype.startswith("t")):
        return "source"
    if ctype in SINKS or (ctype.endswith("Output") and ctype.startswith("t")):
        return "sink"
    return "transform"


def read_properties(path):
    info = {}
    if not os.path.exists(path):
        return info
    r = etree.parse(path).getroot()
    for el in r.iter():
        if el.tag.endswith("Property") and el.get("label"):
            info["label"] = el.get("label")
            info["version"] = el.get("version")
            info["purpose"] = el.get("purpose") or ""
            info["description"] = el.get("description") or ""
            info["status"] = el.get("statusCode") or ""
        if el.tag == "additionalProperties":
            info[el.get("key")] = el.get("value")
        if el.tag.endswith("ItemState") and el.get("path") is not None:
            info["folder"] = el.get("path")
    return info


REF = re.compile(r"\b([A-Za-z_]\w*)\.([A-Za-z_]\w*)\b")
DATE_PARSE = re.compile(r'TalendDate\.parseDate\(\s*"([^"]+)"\s*,\s*"([^"]+)"\s*\)')


def pattern_matches(pattern, value):
    """Vérifie grossièrement qu'une valeur respecte un motif de date Java."""
    rx = re.escape(pattern)
    for tok, rep in (("yyyy", r"\d{4}"), ("MM", r"\d{2}"), ("dd", r"\d{2}"),
                     ("HH", r"\d{2}"), ("mm", r"\d{2}"), ("ss", r"\d{2}")):
        rx = rx.replace(tok, rep)
    return re.fullmatch(rx, value) is not None


# ---------------------------------------------------------------- analyse d'un job
def analyze_job(item_path):
    base = os.path.basename(item_path)[:-5]
    props = read_properties(item_path[:-5] + ".properties")
    root = etree.parse(item_path).getroot()
    job_name = props.get("label") or re.sub(r"_\d+\.\d+$", "", base)

    comps, order = {}, []
    for n in root.findall("node"):
        simple, tables = params_of(n)
        uid = simple.get("UNIQUE_NAME")
        label = simple.get("LABEL") or ""
        if label in ("", "__UNIQUE_NAME__"):
            label = ""
        schemas = {}
        for m in n.findall("metadata"):
            cols = [{
                "name": c.get("name"),
                "type": TYPE_LABEL.get(c.get("type"), (c.get("type") or "").replace("id_", "")),
                "key": c.get("key") == "true",
                "nullable": c.get("nullable") == "true",
                "length": int(c.get("length") or -1),
            } for c in m.findall("column")]
            schemas[m.get("connector") or "FLOW"] = cols
        comps[uid] = {
            "id": uid, "type": n.get("componentName"), "label": label,
            "category": category(n.get("componentName")),
            "active": simple.get("ACTIVATE", "true") != "false",
            "x": int(n.get("posX") or 0), "y": int(n.get("posY") or 0),
            "schemas": schemas, "simple": simple, "tables": tables,
            "nodeData": n.find("nodeData"),
            "doc": COMPONENT_DOC.get(n.get("componentName"), ""),
        }
        order.append(uid)

    links = []
    for c in root.findall("connection"):
        links.append({"source": c.get("source"), "target": c.get("target"),
                      "connector": c.get("connectorName"), "row": c.get("label"),
                      "lineStyle": c.get("lineStyle"),
                      "kind": {"8": "lookup", "10": "merge"}.get(c.get("lineStyle"), "main")})

    incoming, outgoing = defaultdict(list), defaultdict(list)
    for l in links:
        incoming[l["target"]].append(l)
        outgoing[l["source"]].append(l)

    def out_cols(uid, connector="FLOW"):
        s = comps[uid]["schemas"]
        cols = s.get(connector) or s.get("FLOW") or (list(s.values())[0] if s else [])
        return [c["name"] for c in cols]

    def in_cols(link):
        return out_cols(link["source"], link["connector"] if link["connector"] in comps[link["source"]]["schemas"] else "FLOW")

    # ---------------------------------------------------------- lineage colonne
    # noeud = "composant.colonne" ; arête = (amont, aval, nature, détail)
    edges = []
    details = {}  # description lisible de chaque composant

    def add(src_comp, src_col, dst_comp, dst_col, kind, expr=""):
        edges.append({"from": f"{src_comp}.{src_col}", "to": f"{dst_comp}.{dst_col}",
                      "kind": kind, "expr": expr})

    for uid in order:
        c = comps[uid]
        t, simple, tables = c["type"], c["simple"], c["tables"]
        ins = incoming[uid]
        my_cols = set()
        for cols in c["schemas"].values():
            my_cols.update(col["name"] for col in cols)

        if t == "tMap" and c["nodeData"] is not None:
            nd = c["nodeData"]
            row_to_src = {l["row"]: l for l in ins}
            mappings = []
            for ot in nd.findall("outputTables"):
                for e in ot.findall("mapperTableEntries"):
                    expr = (e.get("expression") or "").strip()
                    refs = REF.findall(expr)
                    simple_copy = len(refs) == 1 and re.fullmatch(r"\w+\.\w+", expr)
                    for row, col in refs:
                        if row in row_to_src:
                            add(row_to_src[row]["source"], col, uid, e.get("name"),
                                "direct" if simple_copy else "transform", expr)
                    mappings.append({"output": ot.get("name"), "column": e.get("name"),
                                     "expression": expr})
            c["mappings"] = mappings
            lookups = [it.get("name") for it in nd.findall("inputTables")][1:]
            c["lookups"] = [{"name": it.get("name"), "mode": it.get("lookupMode"),
                             "matching": it.get("matchingMode"),
                             "innerJoin": it.get("innerJoin") == "true"}
                            for it in nd.findall("inputTables")[1:]]
            details[uid] = (f"{len(mappings)} colonne(s) mappée(s)"
                            + (f", {len(lookups)} lookup(s)" if lookups else ""))
            if not mappings and not ins:
                details[uid] = "tMap vide (aucune entrée ni sortie)"
            continue

        if t in ("tAggregateRow", "tAggregateSortedRow") and ins:
            src = ins[0]["source"]
            g = tables.get("GROUPBYS", [])
            ops = tables.get("OPERATIONS", [])
            for r in g:
                add(src, r["INPUT_COLUMN"], uid, r["OUTPUT_COLUMN"], "groupby", "GROUP BY")
            for r in ops:
                add(src, r["INPUT_COLUMN"], uid, r["OUTPUT_COLUMN"], "aggregate",
                    f'{r["FUNCTION"]}({r["INPUT_COLUMN"]})')
            details[uid] = ("Regroupe par " + ", ".join(r["INPUT_COLUMN"] for r in g) + " ; "
                            + ", ".join(f'{r["OUTPUT_COLUMN"]} = {r["FUNCTION"]}({r["INPUT_COLUMN"]})' for r in ops))
            continue

        if t == "tJoin" and ins:
            # lineStyle Talend : 0 = flux principal, 8 = lookup (référence)
            main_l = next((l for l in ins if l["kind"] == "main"), ins[0])
            look_l = next((l for l in ins if l["kind"] == "lookup"), None)
            lookup_cols = {r["OUTPUT_COLUMN"]: r["LOOKUP_COLUMN"] for r in tables.get("LOOKUP_COLS", [])}
            for col in my_cols:
                if col in lookup_cols and look_l:
                    add(look_l["source"], lookup_cols[col], uid, col, "join", "colonne du lookup")
                elif col in in_cols(main_l):
                    add(main_l["source"], col, uid, col, "direct")
            keys = tables.get("JOIN_KEY", [])
            details[uid] = ("Jointure sur " + ", ".join(f'{k["INPUT_COLUMN"]} = lookup.{k["LOOKUP_COLUMN"]}' for k in keys)
                            + (" (jointure interne)" if simple.get("USE_INNER_JOIN") == "true" else " (jointure externe gauche)"))
            c["joinKeys"] = keys
            continue

        if t == "tSplitRow" and ins:
            src = ins[0]["source"]
            seen = set()
            for r in tables.get("COL_MAPPING", []):
                for out, expr in r.items():
                    if (out, expr) in seen:
                        continue
                    seen.add((out, expr))
                    refs = REF.findall(expr)
                    for _, col in refs:
                        add(src, col, uid, out, "direct" if re.fullmatch(r"\w+\.\w+", expr.strip()) else "transform", expr)
            n_out = max(1, len(tables.get("COL_MAPPING", [])))
            details[uid] = f"Produit {n_out} ligne(s) de sortie par ligne d'entrée"
            continue

        # composants « passe-plat » : la colonne de sortie vient de la colonne de même nom
        replaced = {r["INPUT_COLUMN"]: f'remplace {r["SEARCH_PATTERN"]} par {r["REPLACE_STRING"]}'
                    for r in tables.get("SUBSTITUTIONS", [])} if t == "tReplace" else {}
        for l in ins:
            upstream = set(in_cols(l))
            for col in my_cols:
                if col in upstream:
                    if col in replaced:
                        add(l["source"], col, uid, col, "transform", replaced[col])
                    elif t == "tConvertType":
                        add(l["source"], col, uid, col, "transform", "conversion de type")
                    elif t in ("tNormalize", "tDenormalize") and col == (simple.get("NORMALIZE_COLUMN") or
                                                                         (tables.get("DENORMALIZE_COLUMNS") or [{}])[0].get("INPUT_COLUMN")):
                        add(l["source"], col, uid, col, "transform", t[1:])
                    else:
                        add(l["source"], col, uid, col, "direct")

        # description lisible
        if t == "tSortRow":
            details[uid] = "Trie par " + ", ".join(f'{r["COLNAME"]} ({r["ORDER"]})' for r in tables.get("CRITERIA", []))
        elif t == "tFilterRow":
            conds = tables.get("CONDITIONS", [])
            details[uid] = "Garde les lignes où " + f' {"ET" if simple.get("LOGICAL_OP") == "&&" else "OU"} '.join(
                f'{r["INPUT_COLUMN"]} {r["OPERATOR"]} {r["RVALUE"]}' for r in conds)
        elif t == "tUniqRow":
            keys = [r["SCHEMA_COLUMN"] for r in tables.get("UNIQUE_KEY", []) if r.get("KEY_ATTRIBUTE") == "true"]
            details[uid] = "Dédoublonne sur " + ", ".join(keys)
            c["uniqueKeys"] = keys
        elif t == "tReplace":
            details[uid] = "; ".join(f"{k} : {v}" for k, v in replaced.items())
        elif t == "tSampleRow":
            details[uid] = f'Garde les lignes {unq(simple.get("RANGE"))}'
        elif t == "tNormalize":
            details[uid] = f'Éclate {simple.get("NORMALIZE_COLUMN")} sur le séparateur {simple.get("ITEMSEPARATOR")}'
        elif t == "tDenormalize":
            d = (tables.get("DENORMALIZE_COLUMNS") or [{}])[0]
            details[uid] = f'Concatène {d.get("INPUT_COLUMN")} avec le séparateur {d.get("DELIMITER")}'
        elif t == "tFilterColumns":
            details[uid] = f"Garde {len(my_cols)} colonne(s)"
        elif t == "tConvertType":
            details[uid] = "Conversion automatique des types" if simple.get("AUTOCAST") == "true" else "Conversion manuelle"
        elif t == "tUnite":
            details[uid] = f"Fusionne {len(ins)} flux"
        elif t == "tReplicate":
            details[uid] = f"Duplique vers {len(outgoing[uid])} sortie(s)"
        elif t == "tLogRow":
            details[uid] = "Affiche le flux dans la console"
        elif t == "tFixedFlowInput":
            rows = tables.get("INTABLE", [])
            details[uid] = f"{len(rows)} ligne(s) saisies en dur"
            c["sample"] = [{k: unq(v) for k, v in r.items()} for r in rows]
        elif t == "tRunJob":
            details[uid] = f'Appelle le job {unq(simple.get("PROCESS") or simple.get("PROCESS:PROCESS_TYPE_PROCESS"))}'
        # sources / cibles base de données ou fichiers (pour les vrais projets)
        tbl = unq(simple.get("TABLE") or "")
        if tbl:
            c["dataset"] = tbl
        fn = unq(simple.get("FILENAME") or "")
        if fn:
            c["dataset"] = fn
        if simple.get("QUERY"):
            c["query"] = unq(simple.get("QUERY"))

    # ---------------------------------------------------------- constats
    findings = []

    def finding(level, cat, comp, title, detail):
        findings.append({"level": level, "category": cat, "component": comp,
                         "title": title, "detail": detail})

    for uid in order:
        c = comps[uid]
        t, simple, tables = c["type"], c["simple"], c["tables"]
        if not incoming[uid] and not outgoing[uid] and c["category"] == "transform":
            finding("warning", "Qualité", uid, "Composant isolé",
                    "Aucun lien entrant ni sortant : ce composant ne fait rien.")
        if t in BLOCKING and not (t == "tSortRow" and simple.get("EXTERNAL") == "true"):
            finding("info", "Performance", uid, "Composant bloquant en mémoire",
                    f"{t} {BLOCKING[t]}. Sur de gros volumes, préférez un tri / agrégat côté base"
                    + (" ou l'option de tri externe (sur disque)." if t == "tSortRow" else "."))
        if t == "tAggregateSortedRow":
            src = incoming[uid][0]["source"] if incoming[uid] else None
            rc = simple.get("ROW_COUNT")
            # remonte jusqu'à la source pour comparer au nombre de lignes réellement saisies
            n_src, cur = None, src
            while cur:
                if comps[cur]["type"] == "tFixedFlowInput":
                    n_src = len(comps[cur]["tables"].get("INTABLE", []))
                    break
                cur = incoming[cur][0]["source"] if incoming[cur] else None
            now = (f" Aujourd'hui la source fournit {n_src} ligne(s) : c'est cohérent, mais fragile."
                   if n_src is not None and str(n_src) == str(rc) else "")
            finding("warning", "Fiabilité", uid, "Nombre de lignes codé en dur",
                    f"tAggregateSortedRow attend exactement {rc} ligne(s) en entrée.{now} Si le volume change, "
                    "le résultat sera faux ou incomplet. Utilisez une variable ou un tAggregateRow.")
        if t == "tFilterRow":
            for r in tables.get("CONDITIONS", []):
                for pat, val in DATE_PARSE.findall(r.get("RVALUE") or ""):
                    if not pattern_matches(pat, val):
                        finding("error", "Fiabilité", uid, "Format de date incohérent",
                                f'TalendDate.parseDate("{pat}", "{val}") : la valeur ne respecte pas le motif. '
                                f'Le job risque fort d\'échouer à l\'exécution (erreur de parsing). Corrigez en "{val.replace("/", "-")}" '
                                f'ou en motif "{pat.replace("-", "/")}".')
        if t == "tConvertType" and "REJECT" in c["schemas"]:
            if not any(l["connector"] == "REJECT" for l in outgoing[uid]) and simple.get("DIEONERROR") != "true":
                finding("warning", "Fiabilité", uid, "Rejets perdus silencieusement",
                        "Les lignes impossibles à convertir partent dans le flux REJECT, qui n'est relié à rien, "
                        "et le job ne s'arrête pas en erreur. Ces lignes disparaissent sans trace.")
        if t == "tLogRow" and outgoing[uid]:
            finding("info", "Performance", uid, "tLogRow au milieu du flux",
                    "Afficher chaque ligne dans la console ralentit fortement le job sur de gros volumes. "
                    "À retirer ou désactiver en production.")
        if t == "tMap" and c.get("mappings"):
            if all(re.fullmatch(r"\w+\.\w+", m["expression"]) for m in c["mappings"]) and not c.get("lookups"):
                finding("info", "Qualité", uid, "tMap sans transformation",
                        "Toutes les colonnes sont recopiées telles quelles, sans lookup ni filtre : ce tMap peut être supprimé.")
    inactive = [u for u in order if not comps[u]["active"]]
    if inactive:
        finding("warning", "Qualité", inactive[0], f"{len(inactive)} composant(s) désactivé(s)",
                "Composants désactivés (ils ne s'exécutent pas) : " + ", ".join(inactive)
                + ". S'ils ne servent plus, supprimez-les pour clarifier le job.")
    sinks = [u for u in order if comps[u]["category"] == "sink"]
    if sinks and all(comps[u]["type"] == "tLogRow" for u in sinks):
        finding("info", "Qualité", None, "Aucune cible persistante",
                "Toutes les sorties sont des tLogRow (console) : le job n'écrit ni en base ni dans un fichier. "
                "Normal pour un job d'apprentissage ou de test.")
    if not (props.get("purpose") or props.get("description")):
        finding("info", "Documentation", None, "Job non documenté",
                "Les champs « Objectif » et « Description » du job sont vides dans Talend Studio.")

    # ---------------------------------------------------------- couverture
    node_cols = {}
    for uid in order:
        for conn, cols in comps[uid]["schemas"].items():
            for col in cols:
                node_cols.setdefault(f"{uid}.{col['name']}", col)
    parents = defaultdict(set)
    for e in edges:
        parents[e["to"]].add(e["from"])

    def reaches_source(node, seen=None):
        seen = seen or set()
        if node in seen:
            return False
        seen.add(node)
        comp = node.split(".")[0]
        if comps.get(comp, {}).get("category") == "source":
            return True
        return any(reaches_source(p, seen) for p in parents[node])

    GENERATED = {"errorCode", "errorMessage"}
    sink_cols, traced = [], 0
    for uid in sinks:
        if not comps[uid]["active"]:
            continue
        for col in out_cols(uid):
            node = f"{uid}.{col}"
            ok = reaches_source(node) or col in GENERATED
            sink_cols.append({"node": node, "traced": ok})
            traced += ok
    untraced = [s["node"] for s in sink_cols if not s["traced"]]
    for n in untraced:
        finding("warning", "Lineage", n.split(".")[0], "Colonne non tracée",
                f"Impossible de remonter l'origine de « {n} ».")

    # ---------------------------------------------------------- sortie
    for uid in order:
        c = comps[uid]
        c.pop("nodeData", None)
        c["detail"] = details.get(uid, "")
        c.pop("simple")
        c.pop("tables")

    meta_cols = sorted({(col["name"], col["type"]) for c in comps.values() for cols in c["schemas"].values() for col in cols})
    return {
        "name": job_name, "file": os.path.basename(item_path), "folder": props.get("folder", ""),
        "version": props.get("version"), "created": props.get("created_date"),
        "modified": props.get("modified_date"),
        "createdWith": props.get("created_product_version"), "modifiedWith": props.get("modified_product_version"),
        "product": props.get("modified_product_fullname") or props.get("created_product_fullname"),
        "purpose": props.get("purpose", ""), "description": props.get("description", ""),
        "components": [comps[u] for u in order], "links": links, "lineage": edges,
        "findings": findings,
        "coverage": {"total": len(sink_cols), "traced": traced, "untraced": untraced},
        "columns": [{"name": n, "type": t} for n, t in meta_cols],
    }


def main(folder, out):
    jobs = [analyze_job(p) for p in sorted(glob.glob(os.path.join(folder, "**", "*.item"), recursive=True))]
    comp_usage = defaultdict(lambda: {"count": 0, "jobs": set()})
    for j in jobs:
        for c in j["components"]:
            comp_usage[c["type"]]["count"] += 1
            comp_usage[c["type"]]["jobs"].add(j["name"])
    total_cov = sum(j["coverage"]["total"] for j in jobs)
    traced = sum(j["coverage"]["traced"] for j in jobs)
    catalog = {
        "generatedAt": datetime.now().strftime("%Y-%m-%d %H:%M"),
        "project": "KEYRUS", "scope": "process/Data_Processing",
        "jobs": jobs,
        "componentTypes": sorted([{"type": k, "count": v["count"], "jobs": sorted(v["jobs"]),
                                   "doc": COMPONENT_DOC.get(k, "")} for k, v in comp_usage.items()],
                                 key=lambda x: -x["count"]),
        "stats": {
            "jobs": len(jobs),
            "components": sum(len(j["components"]) for j in jobs),
            "links": sum(len(j["links"]) for j in jobs),
            "columnLinks": sum(len(j["lineage"]) for j in jobs),
            "tMaps": sum(1 for j in jobs for c in j["components"] if c["type"] == "tMap"),
            "findings": sum(len(j["findings"]) for j in jobs),
            "coverage": round(100 * traced / total_cov, 1) if total_cov else 100.0,
        },
    }
    with open(out, "w", encoding="utf-8") as f:
        json.dump(catalog, f, ensure_ascii=False, indent=1)
    print(json.dumps(catalog["stats"], ensure_ascii=False))


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
