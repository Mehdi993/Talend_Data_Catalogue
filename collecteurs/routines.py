"""Routines du projet Talend (code/routines/*.item) : méthodes appelées par un job et leur code.

Lecture statique, sans IA et sans exécution. Une routine est une classe Java du dossier code/routines ; le job
l'appelle sous la forme Routine.methode(…), surtout dans les expressions des tMap, aussi dans le Java et les
paramètres des composants. Talend compile la version la plus récente de chaque routine : c'est celle qu'on lit.
Les routines système de Talend (TalendDate, StringHandling…) ne sont pas dans le dépôt du client : ignorées.
"""

import re

FICHIER = re.compile(r"^[^/]+/code/routines/(?:.+/)?(?P<nom>[^/]+)_(?P<version>\d+(?:\.\d+)+)\.item$")
EN_TETE = re.compile(r"\bstatic\s+[\w<>\[\],.?\s]+?\s(?P<nom>\w+)\s*\([^)]*\)\s*(?:throws\s+[\w.,\s]+)?\{")


def derniere_version(chemins):
    """{routine: chemin du .item de sa version la plus récente}."""
    res = {}
    for c in chemins:
        m = FICHIER.match(c)
        if m:
            v = tuple(int(x) for x in m["version"].split("."))
            if m["nom"] not in res or v > res[m["nom"]][0]:
                res[m["nom"]] = (v, c)
    return {nom: c for nom, (_, c) in res.items()}


def masque(code):
    """Le code avec commentaires, chaînes et caractères remplacés par des espaces (même longueur, mêmes lignes) :
    les accolades et les en-têtes de méthodes s'y cherchent sans se tromper."""
    sortie, i, n = list(code), 0, len(code)
    while i < n:
        deux = code[i:i + 2]
        if deux == "//":
            fin = code.find("\n", i)
            fin = n if fin < 0 else fin
        elif deux == "/*":
            fin = code.find("*/", i + 2)
            fin = n if fin < 0 else fin + 2
        elif code[i] in "\"'":
            fin, q = i + 1, code[i]
            while fin < n and code[fin] != q and code[fin] != "\n":
                fin += 2 if code[fin] == "\\" else 1
            fin = min(fin + 1, n)
        else:
            i += 1
            continue
        for k in range(i, fin):
            if sortie[k] != "\n":
                sortie[k] = " "
        i = fin
    return "".join(sortie)


def methodes(code):
    """{méthode: code}, méthodes statiques de la routine avec le commentaire qui les précède. Plusieurs méthodes
    du même nom (surcharges) sont mises bout à bout."""
    m_code = masque(code or "")
    res = {}
    for m in EN_TETE.finditer(m_code):
        profondeur, fin = 0, None
        for k in range(m.end() - 1, len(m_code)):
            if m_code[k] == "{":
                profondeur += 1
            elif m_code[k] == "}":
                profondeur -= 1
                if profondeur == 0:
                    fin = k + 1
                    break
        if fin is None:
            continue
        # Début : la ligne de l'en-tête (modificateurs compris), plus le commentaire juste au-dessus.
        debut = m_code.rfind("\n", 0, m.start()) + 1
        avant = m_code[:debut].rstrip()
        precedent = max(avant.rfind(";"), avant.rfind("}"), avant.rfind("{"))
        commentaire = code[precedent + 1:debut]
        if commentaire.strip() and not m_code[precedent + 1:debut].strip():
            debut = precedent + 1 + (len(commentaire) - len(commentaire.lstrip("\n")))
        texte = code[debut:fin].strip("\n")
        res[m["nom"]] = (res[m["nom"]] + "\n\n" + texte) if m["nom"] in res else texte
    return res


def appels(composants_textes, routines):
    """composants_textes : [(composant, [textes Java de ses paramètres et expressions])], composants actifs.
    Renvoie [{routine, methode, composants}] pour les routines du projet ; un appel en commentaire ou dans une
    chaîne ne compte pas."""
    if not routines:
        return []
    motif = re.compile(r"\b(" + "|".join(sorted(map(re.escape, routines), key=len, reverse=True)) + r")\.(\w+)\s*\(")
    trouve = {}
    for composant, textes in composants_textes:
        for t in textes:
            if "(" not in (t or ""):
                continue
            for r, m in motif.findall(masque(t)):
                trouve.setdefault((r, m), set()).add(composant)
    return [{"routine": r, "methode": m, "composants": sorted(c)} for (r, m), c in sorted(trouve.items())]

