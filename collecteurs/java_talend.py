"""Annotation du code Java écrit à la main dans un job Talend (tJava, tJavaRow, tJavaFlex).

Talend génère tout le reste du Java : on n'analyse que le code saisi par le développeur, là où se cachent les
règles métier, les variables partagées et les risques. Python déterministe, par motifs, sans IA ni exécution.

Annotations, ligne par ligne :
- context     : variable de contexte lue ou écrite ;
- globalMap   : variable partagée entre composants lue (get) ou écrite (put) ;
- affectation : output_row.X ← input_row.Y… (tJavaRow), un lineage colonne déduit du code ;
- routine     : appel d'une routine du projet ou d'une routine système Talend ;
- en_dur      : valeur écrite en dur (chemin, URL, adresse e-mail, adresse IP, date) ;
- sql         : requête SQL écrite dans le Java ;
- personnel   : indice de donnée personnelle dans un nom de colonne ou de variable ;
- risque      : secret affiché ou écrit en dur, exception avalée, arrêt brutal (System.exit) ;
- trace       : affichage dans la console (System.out, System.err).
Les commentaires sont ignorés (le code commenté est seulement compté).
"""

import re

ROUTINES_SYSTEME = {"TalendDate", "TalendString", "StringHandling", "Numeric", "Mathematical", "Relational",
                    "DataOperation", "TalendDataGenerator", "TalendTimestamp", "SQLike"}
PERSONNEL = {"email", "mail", "courriel", "telephone", "tel", "phone", "mobile", "portable", "nom", "prenom",
             "firstname", "lastname", "surname", "adresse", "address", "iban", "bic", "naissance", "birthdate",
             "birthday", "nir", "ssn", "secu", "civilite", "salaire", "salary"}
SECRET = {"password", "passwd", "pwd", "motdepasse", "mdp", "secret", "token", "apikey"}

CHAINE = re.compile(r'"((?:[^"\\]|\\.)*)"')
IDENT = re.compile(r"[A-Za-z_]\w*(?:\.\w+)*")
CONTEXT_ECRIT = re.compile(r"\bcontext\.(\w+)\s*(?:[+\-*/]?=)(?!=)")
CONTEXT = re.compile(r"\bcontext\.(\w+)")
GM_PUT = re.compile(r"\bglobalMap\.put\(\s*(\"[^\"]*\"|[^,]+)")
GM_GET = re.compile(r"\bglobalMap\.get\(\s*(\"[^\"]*\"|[^)]+)\)")
AFFECTATION = re.compile(r"\boutput_row\.(\w+)\s*=(?!=)(.*)")
ENTREE = re.compile(r"\binput_row\.(\w+)")
APPEL = re.compile(r"\b([A-Z]\w*)\.(\w+)\s*\(")
TRACE = re.compile(r"\bSystem\.(out|err)\.print")
CATCH_VIDE = re.compile(r"catch\s*\([^)]*\)\s*\{\s*\}")
EXIT = re.compile(r"\bSystem\.exit\s*\(")
SQL = re.compile(r"^\s*(select|insert|update|delete|merge|truncate|exec|execute|with)\b", re.I)
EN_DUR = [
    ("URL", re.compile(r"^(https?|ftp|sftp)://", re.I)),
    ("adresse e-mail", re.compile(r"^[\w.+-]+@[\w-]+\.[\w.]+$")),
    ("chemin", re.compile(r"^([A-Za-z]:[\\/]|\\\\\\\\|/(home|data|opt|var|tmp|mnt|srv|app)\b)")),
    ("adresse IP", re.compile(r"^\d{1,3}(\.\d{1,3}){3}(:\d+)?$")),
    ("date", re.compile(r"^\d{4}-\d{2}-\d{2}")),
]


def _mots(identifiant):
    """EMAIL_CLIENT, emailClient → {email, client}"""
    morceaux = re.sub(r"([a-z])([A-Z])", r"\1_\2", identifiant).lower()
    return set(re.split(r"[^a-z0-9]+", morceaux)) - {""}


def sans_commentaires(code):
    """Lignes du code, commentaires remplacés par des espaces (les chaînes sont respectées)."""
    lignes, dans_bloc = [], False
    for ligne in code.splitlines():
        sortie, i, chaine = [], 0, False
        while i < len(ligne):
            c, d = ligne[i], ligne[i:i + 2]
            if dans_bloc:
                if d == "*/":
                    dans_bloc, i = False, i + 2
                    continue
                i += 1
                continue
            if chaine:
                sortie.append(c)
                if c == "\\" and i + 1 < len(ligne):
                    sortie.append(ligne[i + 1])
                    i += 2
                    continue
                chaine = c != '"'
            elif d == "//":
                break
            elif d == "/*":
                dans_bloc, i = True, i + 2
                continue
            else:
                sortie.append(c)
                chaine = c == '"'
            i += 1
        lignes.append("".join(sortie))
    return lignes


def annoter(code, routines=()):
    """Annotations du code : [{ligne (1…), type, detail}], et un résumé."""
    routines = set(routines)
    notes = []
    r = {"context_lus": set(), "context_ecrits": set(), "globalmap_lus": set(), "globalmap_ecrits": set(),
         "routines": set(), "affectations": [], "lignes": 0, "lignes_commentees": 0}
    brut = code.splitlines()
    utiles = sans_commentaires(code)
    for n, (ligne, texte) in enumerate(zip(utiles, brut), 1):
        if not ligne.strip():
            if texte.strip():
                r["lignes_commentees"] += 1
            continue
        r["lignes"] += 1

        def note(type_, detail):
            notes.append({"ligne": n, "type": type_, "detail": detail})

        ecrits = set(CONTEXT_ECRIT.findall(ligne))
        for v in sorted(ecrits):
            note("context", f"écrit context.{v}")
        for v in sorted(set(CONTEXT.findall(ligne)) - ecrits):
            note("context", f"lit context.{v}")
        r["context_ecrits"] |= ecrits
        r["context_lus"] |= set(CONTEXT.findall(ligne)) - ecrits
        for cle in GM_PUT.findall(ligne):
            cle = cle.strip()
            note("globalMap", f"écrit {cle}" if cle.startswith('"') else "écrit une clé calculée")
            r["globalmap_ecrits"].add(cle.strip('"'))
        for cle in GM_GET.findall(ligne):
            cle = cle.strip()
            note("globalMap", f"lit {cle}" if cle.startswith('"') else "lit une clé calculée")
            r["globalmap_lus"].add(cle.strip('"'))
        m = AFFECTATION.search(ligne)
        if m:
            sources = sorted(set(ENTREE.findall(m.group(2))))
            note("affectation", f"{m.group(1)} ← " + (", ".join(sources) if sources else "valeur calculée"))
            r["affectations"].append({"sortie": m.group(1), "entrees": sources})
        for classe, methode in APPEL.findall(ligne):
            if classe in routines or classe in ROUTINES_SYSTEME:
                genre = "routine du projet" if classe in routines else "routine système"
                note("routine", f"{genre} {classe}.{methode}")
                r["routines"].add(f"{classe}.{methode}")
        for valeur in CHAINE.findall(ligne):
            if SQL.match(valeur):
                note("sql", "requête SQL dans le Java")
                continue
            for genre, motif in EN_DUR:
                if motif.search(valeur):
                    note("en_dur", f"{genre} en dur : {valeur[:60]}")
                    break
        mots = set().union(*(_mots(i) for i in IDENT.findall(CHAINE.sub('""', ligne)))) if ligne else set()
        perso = sorted(mots & PERSONNEL)
        if perso:
            note("personnel", "indice de donnée personnelle : " + ", ".join(perso))
        secrets = mots & SECRET
        if secrets and TRACE.search(ligne):
            note("risque", "secret affiché dans la console")
        elif secrets and re.search(r"=\s*\"[^\"]+\"", ligne):
            note("risque", "secret écrit en dur")
        elif TRACE.search(ligne):
            note("trace", "affichage dans la console")
        if CATCH_VIDE.search(ligne):
            note("risque", "exception avalée (catch vide)")
        if EXIT.search(ligne):
            note("risque", "arrêt brutal de la JVM (System.exit)")
    resume = {k: sorted(v) if isinstance(v, set) else v for k, v in r.items()}
    return notes, resume
