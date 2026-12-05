"""Tables au nom calculé à l'exécution : ce que l'on peut en dire en lisant le code du job, sans l'exécuter.

Cas courant des jobs « modèles » (schéma Dynamic) : un tFileList parcourt N fichiers, un tJava choisit la table
cible selon le nom du fichier et la pose dans le globalMap, le composant de sortie écrit dans
« (String)globalMap.get("tableName") ». On lit alors :
- l'expression, en clair : globalMap « tableName », context.table… ;
- les valeurs possibles, dans le Java qui fait globalMap.put("tableName", …) : liste exacte si la valeur est une
  constante (if / else if), sinon un motif (« CROSS_PIAZ_BI_* ») quand seul un préfixe est connu.
Python déterministe : on suit les littéraux, les variables Java affectées dans le même bloc et le contexte de
référence ; tout le reste devient « * ».
"""

import fnmatch
import re
from itertools import product

MAX_VALEURS = 40   # au-delà, on garde « * » plutôt qu'une liste illisible
PROFONDEUR = 3     # variable Java → expression → variable…

JETONS = re.compile(r'''
    (?P<lit>"(?:[^"\\]|\\.)*")
  | globalMap\.get\(\s*"(?P<gm>[^"]+)"\s*\)
  | context\.(?P<ctx>\w+)
  | (?P<ignore>\(\s*String\s*\)|[()+\s])
  | (?P<var>\b[A-Za-z_]\w*\b)(?![\w.(\[])
  | (?P<autre>.)
''', re.VERBOSE | re.DOTALL)


def _litteral(j):
    return j[1:-1].replace('\\"', '"')


def variables(expr):
    """Ce dont dépend le nom, en clair : ["globalMap « tableName »", "context.table"]."""
    vus = []
    for m in JETONS.finditer(expr or ""):
        x = f"globalMap « {m['gm']} »" if m["gm"] else f"context.{m['ctx']}" if m["ctx"] else None
        if x and x not in vus:
            vus.append(x)
    return vus


def _alternatives(expr, resoudre, profondeur):
    """Liste de listes : pour chaque morceau de l'expression, ses valeurs possibles (« * » si inconnu)."""
    morceaux = []
    for m in JETONS.finditer(expr or ""):
        if m["ignore"]:
            continue
        if m["lit"]:
            vals = [_litteral(m["lit"])]
        elif m["gm"] is not None or m["ctx"] is not None or m["var"]:
            vals = resoudre(m, profondeur) or ["*"]
        else:
            vals = ["*"]
        if vals == ["*"] and morceaux and morceaux[-1] == ["*"]:
            continue  # StringHandling.UPCASE(pars[2]) : une seule partie inconnue
        morceaux.append(vals)
    return morceaux


def _combiner(morceaux):
    if not morceaux:
        return []
    total = 1
    for m in morceaux:
        total *= len(m)
    if total > MAX_VALEURS:
        return ["*"]
    res = []
    for combi in product(*morceaux):
        v = re.sub(r"\*+", "*", "".join(combi))
        if v not in res:
            res.append(v)
    return res


def valeurs_possibles(expr, contexte, codes):
    """(valeurs, composants) : valeurs possibles de l'expression, et les blocs Java qui posent les clés globalMap
    utilisées. contexte : valeurs du contexte de référence ; codes : [(composant, code Java)]."""
    sources = []

    def resoudre(m, profondeur):
        if profondeur <= 0:
            return None
        if m["ctx"] is not None:
            return [contexte[m["ctx"]]] if m["ctx"] in contexte else None
        if m["gm"] is not None:
            vals = []
            motif = re.compile(r'globalMap\.put\(\s*"' + re.escape(m["gm"]) + r'"\s*,\s*(.+?)\)\s*;', re.DOTALL)
            for composant, code in codes:
                for p in motif.finditer(code):
                    if composant not in sources:
                        sources.append(composant)
                    vals += _valeurs_expr(p.group(1), code, profondeur - 1)
            return list(dict.fromkeys(vals)) or None
        return None  # variable Java hors d'un bloc de code

    def _valeurs_expr(e, code, profondeur):
        def dans_le_bloc(m, prof):
            if m["var"]:
                if m["var"] == "null" or prof <= 0:
                    return None
                vals = []
                for a in re.finditer(r'\b' + re.escape(m["var"]) + r'\s*=(?!=)\s*([^;]+);', code):
                    if a.group(1).strip() != "null":
                        vals += _combiner(_alternatives(a.group(1), dans_le_bloc, prof - 1))
                return list(dict.fromkeys(vals)) or None
            return resoudre(m, prof)
        return _combiner(_alternatives(e, dans_le_bloc, profondeur))

    valeurs = _combiner(_alternatives(expr, resoudre, PROFONDEUR))
    if valeurs in ([], ["*"]):
        return [], sources
    return valeurs, sources


COMMENTAIRE = re.compile(r'("(?:[^"\\]|\\.)*")|//[^\n]*|/\*.*?\*/', re.DOTALL)


def sans_commentaires(code):
    """Le code Java sans ses commentaires (une ancienne version de la ligne, gardée en commentaire, ne compte pas)."""
    return COMMENTAIRE.sub(lambda m: m.group(1) or "", code or "")


def codes_java(java):
    """[(composant, code sans commentaires)] des blocs Java du job (collecteurs/contenu_job.py, bloc_java)."""
    return [(b["composant"], sans_commentaires(p.get("code"))) for b in java for p in b.get("parties", [])]


def completer_motifs(tables):
    """Un motif (« ODS.CROSS_PIAZ_BI_* ») est remplacé par les tables du même job qui lui correspondent (souvent
    vidées par une étape précédente) ; le motif reste noté dans « motif »."""
    connues = sorted({f"{t['schema']}.{t['table']}" if t.get("schema") else t["table"]
                      for t in tables if t.get("table")})
    for t in tables:
        motifs = [c for c in t.get("candidats", []) if "*" in c]
        if not motifs:
            continue
        trouvees = [n for n in connues for m in motifs if fnmatch.fnmatchcase(n.upper(), m.upper())]
        if trouvees:
            t["motif"] = ", ".join(motifs)
            t["candidats"] = list(dict.fromkeys([c for c in t["candidats"] if "*" not in c] + trouvees))
    return tables


def deplier(tables):
    """Une table au nom calculé devient une entrée par table possible (nom exact connu), marquée « possible » :
    la fiche, la description et le lineage les traitent comme des tables écrites (ou lues), avec cette réserve.
    S'il reste un motif sans table trouvée (« SF_* »), l'entrée d'origine est gardée."""
    from .contenu_job import decouper_nom
    res = []
    for t in tables:
        exactes = [c for c in t.get("candidats", []) if "*" not in c]
        for c in exactes:
            schema, table = decouper_nom(c)
            res.append({**t, "nom": c, "schema": schema, "table": table, "confiance": "déduit", "possible": True,
                        "origine_schema": "valeur possible du nom calculé"})
        if len(exactes) < len(t.get("candidats", [])) or not exactes:
            res.append(t)
    return res
