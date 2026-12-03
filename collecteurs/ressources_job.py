"""Fichiers et API qu'un job Talend lit ou écrit (.item). Python déterministe, sans IA, rien n'est exécuté.

Pour le lineage : un fichier ou une API est une donnée, comme une table. Le chemin (ou l'URL) est une expression Java,
recomposée avec les valeurs du contexte de référence du job (PROD) ; ce qui n'est connu qu'à l'exécution (date en
globalMap, variable Java) devient « * ». Deux jobs qui ont le même motif parlent du même fichier.

- Fichiers lus : tFileInput… (FILENAME) ; le fichier courant d'un tFileList (globalMap « tFileList_1_CURRENT_FILEPATH »)
  est remplacé par le dossier et le masque du tFileList.
- Fichiers écrits : tFileOutput… (FILENAME).
- Fichier copié ou déplacé : tFileCopy (FILENAME → DESTINATION), lu et écrit par le même composant.
- API : tRESTClient, tREST, tHttpRequest (URL ou URI, sans les paramètres après « ? ») ; GET = lue, sinon écrite.
  Les appels d'authentification (oauth, token) ne sont pas des données : ignorés.
Confiance : « certain » (littéral), « résolu » (avec le contexte), « déduit » (une partie vient de l'exécution).
"""

import re

LECTURE_FICHIER = re.compile(r"^tFileInput\w*$|^tFileExcelInput\w*$|^tExcelInput\w*$")
ECRITURE_FICHIER = re.compile(r"^tFileOutput\w*$|^tFileExcelOutput\w*$|^tExcelOutput\w*$|^tAdvancedFileOutput\w*$")
API = re.compile(r"^tRESTClient$|^tREST$|^tHttpRequest$")
AUTHENTIFICATION = re.compile(r"oauth|/token\b|/login\b|sign-?in|/auth(/|$)", re.I)
FORMATS = (("Delimited", "CSV"), ("CSV", "CSV"), ("Excel", "Excel"), ("JSON", "JSON"), ("XML", "XML"),
           ("Positional", "positionnel"), ("Raw", "brut"), ("Properties", "properties"), ("LDIF", "LDIF"))
FICHIER_COURANT = re.compile(r'globalMap\.get\(\s*"(\w+?)_CURRENT_FILE(?:PATH)?"\s*\)')


def morceaux(expr):
    """Découpe une expression Java sur les « + » de premier niveau (hors chaînes et parenthèses)."""
    parts, cur, prof, chaine, i = [], [], 0, False, 0
    while i < len(expr):
        c = expr[i]
        if chaine:
            cur.append(c)
            if c == "\\" and i + 1 < len(expr):
                cur.append(expr[i + 1])
                i += 2
                continue
            if c == '"':
                chaine = False
        elif c == '"':
            chaine = True
            cur.append(c)
        elif c in "([":
            prof += 1
            cur.append(c)
        elif c in ")]":
            prof -= 1
            cur.append(c)
        elif c == "+" and prof == 0:
            parts.append("".join(cur).strip())
            cur = []
        else:
            cur.append(c)
        i += 1
    parts.append("".join(cur).strip())
    return [p for p in parts if p]


def motif_chemin(expr, valeurs, listes=None):
    """Expression d'un chemin ou d'une URL → (motif, confiance). Motif vide si rien n'est connu avant l'exécution."""
    expr = (expr or "").strip()
    parts = morceaux(expr)
    if len(parts) == 1:
        m = FICHIER_COURANT.search(parts[0])
        if m and listes and m.group(1) in listes:
            return listes[m.group(1)], "déduit"
    textes, confiance = [], "certain"
    for p in parts:
        if len(p) >= 2 and p[0] == p[-1] == '"':
            textes.append(p[1:-1].replace('\\"', '"').replace("\\\\", "\\"))
        elif re.fullmatch(r"context\.\w+", p) and p[8:] in valeurs:
            v = valeurs[p[8:]].strip()
            textes.append(v[1:-1] if len(v) >= 2 and v[0] == v[-1] == '"' else v)   # valeur saisie avec ses guillemets
            confiance = "résolu" if confiance == "certain" else confiance
        else:
            textes.append("*")
            confiance = "déduit"
    motif = "".join(textes).replace("\\", "/").strip()
    reseau = motif.startswith("//")                       # chemin réseau \\serveur\partage
    motif = re.sub(r"\*+", "*", motif)
    motif = re.sub(r"(?<!:)/{2,}", "/", motif)
    motif = ("/" + motif) if reseau else motif
    if not re.sub(r"[*/.\s]", "", motif):
        return "", "non résolu"
    return motif, confiance


def _colonnes(node):
    for m in node:
        if m.tag.rsplit("}", 1)[-1] == "metadata" and m.get("connector") == "FLOW":
            return [{"n": c.get("name"), "t": (c.get("type") or "").replace("id_", "")}
                    for c in m if c.tag.rsplit("}", 1)[-1] == "column"]
    return []


def _masques_tfilelist(node):
    for e in node:
        if e.tag.rsplit("}", 1)[-1] == "elementParameter" and e.get("name") == "FILES":
            return [x.get("value") for x in e if x.tag.rsplit("}", 1)[-1] == "elementValue" and x.get("elementRef") == "FILEMASK"]
    return []


def format_de(type_):
    return next((f for cle, f in FORMATS if cle in type_), "fichier")


class Ressources:
    """Collecte au fil des nœuds du .item, puis résolution des chemins (les tFileList peuvent venir après)."""

    def __init__(self, valeurs):
        self.valeurs, self.listes, self.bruts = valeurs, {}, []

    def noeud(self, node, type_, nom, p):
        if type_ == "tFileList":
            dossier, _ = motif_chemin(p.get("DIRECTORY", ""), self.valeurs)
            masques = [motif_chemin(m or '"*"', self.valeurs)[0] or "*" for m in _masques_tfilelist(node)] or ["*"]
            if dossier:
                self.listes[nom] = dossier.rstrip("/") + "/" + (masques[0] if len(masques) == 1 else "*")
        elif LECTURE_FICHIER.match(type_):
            self.bruts.append(("fichier", "lue", nom, p.get("FILENAME", ""), format_de(type_), _colonnes(node)))
        elif ECRITURE_FICHIER.match(type_):
            self.bruts.append(("fichier", "écrite", nom, p.get("FILENAME", ""), format_de(type_), _colonnes(node)))
        elif type_ == "tFileCopy":
            self.bruts.append(("fichier", "lue", nom, p.get("FILENAME", ""), "copie", []))
            self.bruts.append(("copie", "écrite", nom, (p.get("FILENAME", ""), p.get("DESTINATION", "")), "copie", []))
        elif API.match(type_):
            methode = (p.get("METHOD") or "GET").upper()
            url = p.get("URL") or p.get("URI") or ""
            self.bruts.append(("api", "lue" if methode == "GET" else "écrite", nom, url, methode, _colonnes(node)))

    def resultat(self):
        res = []
        for genre, mode, nom, expr, fmt, colonnes in self.bruts:
            if genre == "copie":
                source, _ = motif_chemin(expr[0], self.valeurs, self.listes)
                dossier, conf = motif_chemin(expr[1], self.valeurs, self.listes)
                motif = (dossier.rstrip("/") + "/" + source.rsplit("/", 1)[-1]) if dossier and source else ""
                genre = "fichier"
            else:
                motif, conf = motif_chemin(expr, self.valeurs, self.listes)
            if genre == "api":
                motif = motif.split("?", 1)[0]
                if AUTHENTIFICATION.search(motif):
                    continue
            if not motif:
                continue
            res.append({"type": genre, "mode": mode, "composant": nom, "motif": motif, "format": fmt,
                        "colonnes": colonnes, "confiance": conf, "expression": (expr if isinstance(expr, str) else " → ".join(expr))[:300]})
        return res


def cle_ressource(r):
    """Clé stable d'un fichier ou d'une API : « fichier:<motif> » ou « api:<motif> », sans tenir compte de la casse."""
    return f"{r['type']}:{r['motif'].lower()}"
