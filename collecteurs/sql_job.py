"""Tables lues et écrites par les requêtes SQL saisies dans les jobs Talend. Python déterministe, sans IA.

1. Le paramètre QUERY d'un composant est une expression Java : « "SELECT … FROM " + context.schema + ".T" ».
   On la recompose : littéraux (avec leurs échappements Java), variables de contexte remplacées par leur valeur
   dans le contexte de référence du job, tout le reste (globalMap, variables, appels) par un marqueur.
2. Le SQL obtenu est analysé avec sqlglot (dialecte T-SQL par défaut) : tables écrites (INSERT, UPDATE, DELETE, MERGE,
   TRUNCATE, SELECT INTO, CREATE), tables lues (tout le reste), sans les tables temporaires, les CTE ni les alias.
Rien n'est exécuté : le SQL est seulement lu.
"""

import logging
import re

import sqlglot
from sqlglot import exp

MARQUEUR = "TALEND_VARIABLE"
ECHAPPEMENTS = {"n": "\n", "t": "\t", "r": "\r", '"': '"', "'": "'", "\\": "\\", "b": "", "f": ""}
CONTEXTE = re.compile(r"context\.(\w+)")
# sqlglot écrit un avertissement quand il ne reconnaît pas une instruction : on le signale nous-mêmes (« erreur »).
logging.getLogger("sqlglot").setLevel(logging.ERROR)


def _expression_autre(expr, i):
    """Avance jusqu'au prochain « + » de premier niveau (hors parenthèses et chaînes)."""
    profondeur = 0
    while i < len(expr):
        c = expr[i]
        if c == '"':
            i = _fin_chaine(expr, i)[1]
            continue
        if c in "([{":
            profondeur += 1
        elif c in ")]}":
            profondeur -= 1
        elif c == "+" and profondeur <= 0:
            break
        i += 1
    return i


def _fin_chaine(expr, i):
    """Lit un littéral Java à partir du guillemet en position i. Renvoie (texte, position après)."""
    texte, i = [], i + 1
    while i < len(expr):
        c = expr[i]
        if c == "\\" and i + 1 < len(expr):
            texte.append(ECHAPPEMENTS.get(expr[i + 1], expr[i + 1]))
            i += 2
            continue
        if c == '"':
            return "".join(texte), i + 1
        texte.append(c)
        i += 1
    return "".join(texte), i


def recomposer(expr, valeurs):
    """Expression Java → (SQL, nombre de morceaux non résolus). Ex. "FROM " + context.S + ".T" → FROM ODS.T."""
    sql, inconnus, i = [], 0, 0
    expr = expr or ""
    while i < len(expr):
        c = expr[i]
        if c.isspace() or c == "+":
            i += 1
        elif c == '"':
            texte, i = _fin_chaine(expr, i)
            sql.append(texte)
        else:
            m = CONTEXTE.match(expr, i)
            fin = _expression_autre(expr, i)
            if m and m.end() == len(expr[:fin].rstrip()) and m.group(1) in valeurs:
                sql.append(valeurs[m.group(1)])
            else:
                sql.append(MARQUEUR)
                inconnus += 1
            i = fin
    return "".join(sql), inconnus


def _nom(t):
    return t.name, t.db or ""


def _temporaire(t):
    return t.this.args.get("temporary") or "#" in t.sql(dialect="tsql") or (t.catalog or "").lower() == "tempdb"


def tables_de_requete(sql, dialecte="tsql"):
    """SQL → {"ecrites": [(schéma, table, action)], "lues": [(schéma, table)], "erreur": str, "procedures": [...]}."""
    try:
        instructions = [i for i in sqlglot.parse(sql, read=dialecte) if i is not None]
    except Exception as e:  # sqlglot lève plusieurs types d'erreurs ; la requête est alors signalée, pas devinée
        return {"ecrites": [], "lues": [], "procedures": [], "erreur": str(e).splitlines()[0][:200]}
    if any(isinstance(i, exp.Command) and i.key != "execute" for i in instructions):
        # Instruction que sqlglot n'a pas su lire et a gardée en texte brut : on ne devine pas ses tables.
        brut = next(i for i in instructions if isinstance(i, exp.Command))
        return {"ecrites": [], "lues": [], "procedures": [],
                "erreur": f"syntaxe non reconnue : {brut.sql(dialect=dialecte)[:120]}"}
    ecrites, lues, procedures, flux = [], [], [], []
    for ins in instructions:
        n_ecrites, n_lues = len(ecrites), len(lues)
        ctes = {c.alias_or_name.upper() for c in ins.find_all(exp.CTE)}
        alias = {}
        for t in ins.find_all(exp.Table):
            if t.alias:
                alias[t.alias.upper()] = t
        cibles = []  # (Table, action)
        if isinstance(ins, exp.Execute) or ins.key == "execute":
            procedures += [".".join(x for x in (t.db, t.name) if x) for t in ins.find_all(exp.Table)]
            continue
        if isinstance(ins, (exp.Insert, exp.Delete, exp.Merge, exp.Update)):
            cible = ins.this.this if isinstance(ins.this, exp.Schema) else ins.this
            if isinstance(cible, exp.Table):
                if not cible.db and cible.name.upper() in alias and alias[cible.name.upper()] is not cible:
                    cible = alias[cible.name.upper()]  # UPDATE t SET … FROM DWH.T t
                cibles.append((cible, ins.key.upper()))
        elif isinstance(ins, exp.TruncateTable):
            cibles += [(t, "TRUNCATE") for t in ins.expressions if isinstance(t, exp.Table)]
        elif isinstance(ins, exp.Create) and isinstance(ins.this, (exp.Schema, exp.Table)):
            t = ins.this.this if isinstance(ins.this, exp.Schema) else ins.this
            cibles.append((t, "CREATE"))
        elif isinstance(ins, exp.Drop) and isinstance(ins.this, exp.Table):
            cibles.append((ins.this, "DROP"))
        into = ins.args.get("into") if isinstance(ins, exp.Select) else None
        if into is not None and isinstance(into.this, exp.Table):
            cibles.append((into.this, "SELECT INTO"))
        ids_cibles = {id(t) for t, _ in cibles}
        for t, action in cibles:
            if t.name and not _temporaire(t):
                ecrites.append((*reversed(_nom(t)), action))
        for t in ins.find_all(exp.Table):
            if id(t) in ids_cibles or not t.name or _temporaire(t):
                continue
            n = t.name.upper()
            if not t.db and (n in ctes or (n in alias and alias[n] is not t)):
                continue  # référence à une CTE ou à un alias
            if isinstance(t.parent, exp.Into):
                continue
            lues.append(tuple(reversed(_nom(t))))
        # Flux de l'instruction : ses tables lues alimentent ses tables écrites (INSERT … SELECT, MERGE, UPDATE … FROM).
        for s, n, _ in ecrites[n_ecrites:]:
            sources = [x for x in lues[n_lues:] if x != (s, n)]
            if sources:
                flux.append(((s, n), sources))
    unique = lambda xs: list(dict.fromkeys(xs))
    return {"ecrites": unique(ecrites), "lues": [x for x in unique(lues) if x not in {(s, n) for s, n, _ in ecrites}],
            "procedures": unique(procedures), "erreur": "", "flux": flux}


def tables_du_composant(expr_requete, valeurs, composant, dialecte="tsql"):
    """Expression QUERY d'un composant → entrées de « tables » (même forme que contenu_job) et bilan de l'analyse."""
    sql, inconnus = recomposer(expr_requete, valeurs)
    if not sql.strip():
        return [], None
    r = tables_de_requete(sql, dialecte)
    tables = []
    sources_de = {}
    for cible, sources in r.get("flux", []):
        sources_de.setdefault(cible, []).extend(s for s in sources if s not in sources_de.get(cible, []))
    for mode, liste in (("écrite", r["ecrites"]), ("lue", r["lues"])):
        for x in liste:
            schema, table = x[0], x[1]
            variable = MARQUEUR in (schema + table).upper()
            if mode == "écrite":
                # Tables lues par la même instruction (schéma et nom tels que lus dans la requête).
                tables.append({"lues_instruction": [list(s) for s in sources_de.get((schema, table), [])]})
            else:
                tables.append({})
            tables[-1].update({"nom": f"{schema}.{table}" if schema else table, "mode": mode, "composant": composant,
                           "action": x[2] if mode == "écrite" else "", "schema": "" if variable else schema,
                           "table": "" if variable else table, "origine_schema": "requête SQL",
                           "confiance": "non résolu" if variable else "déduit", "source": "requête"})
    bilan = {"composant": composant, "analysee": not r["erreur"], "erreur": r["erreur"], "inconnus": inconnus,
             "procedures": r["procedures"]}
    return tables, bilan
