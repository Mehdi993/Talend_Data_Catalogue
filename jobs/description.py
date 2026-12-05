"""Description d'un job générée automatiquement, sans IA : des phrases types remplies avec ce que l'analyse a trouvé.

Déterministe : même job, même texte, chez n'importe quel client. Elle dit ce que fait le job (entrées, sorties,
appels, quand il tourne, points d'attention), pas pourquoi il existe : le sens métier vient des descriptions saisies.

Chaque phrase est une liste de morceaux : du texte, ou {"code": nom} pour un nom technique (affiché en chasse fixe).
"""

import re

from collecteurs.nom_calcule import deplier

ACTIONS = {"TRUNCATE": "vidage", "INSERT": "insertion", "UPDATE": "mise à jour", "DELETE": "suppression", "UPSERT": "insertion ou mise à jour",
           "INSERT_OR_UPDATE": "insertion ou mise à jour", "UPDATE_OR_INSERT": "mise à jour ou insertion",
           "INSERT_IGNORE": "insertion", "REPLACE": "remplacement"}
FORMATS = {"Delimited": "CSV", "Excel": "Excel", "JSON": "JSON", "XML": "XML", "MSXML": "XML",
           "Positional": "à positions fixes", "Raw": "bruts", "FullRow": "texte", "Properties": "properties",
           "Parquet": "Parquet", "ARFF": "ARFF", "LDIF": "LDIF", "MSDelimited": "CSV", "MSPositional": "à positions fixes"}
ACTIVITES = [  # (motif sur le type de composant actif, phrase)
    (re.compile(r"^t(RESTClient|REST|HttpRequest|SOAP|WebService\w*)$"), "appelle des API web"),
    (re.compile(r"^t?Salesforce(Input|GetUpdated|GetDeleted)$"), "lit des données dans Salesforce"),
    (re.compile(r"^t?Salesforce(Output\w*|BulkExec)$"), "écrit dans Salesforce"),
    (re.compile(r"^t(S?FTP|FTPS)\w*$"), "échange des fichiers par FTP ou SFTP"),
    (re.compile(r"^tFile(Copy|Delete|Archive|Unarchive|Touch|List|Exist)$"),
     "gère des fichiers (liste, copie, suppression ou archivage)"),
    (re.compile(r"^tSendMail$"), "envoie des e-mails"),
]


def enumerer(noms, maximum=3):
    """[`A`, `B`, `C`, `D`, `E`] → `A`, `B`, `C` et 2 autres"""
    noms = list(dict.fromkeys(n for n in noms if n))
    parts, montres = [], noms[:maximum]
    for i, n in enumerate(montres):
        if i:
            parts.append(" et " if i == len(montres) - 1 and len(noms) <= maximum else ", ")
        parts.append({"code": n})
    if len(noms) > maximum:
        parts.append(f" et {len(noms) - maximum} autre{'s' if len(noms) - maximum > 1 else ''}")
    return parts


def _formats(actifs, prefixe):
    vus = []
    for t in actifs:
        m = re.match(rf"^t{prefixe}(\w+)$", t)
        if m and FORMATS.get(m.group(1), m.group(1)) not in vus:
            vus.append(FORMATS.get(m.group(1), m.group(1)))
    return vus


def _pluriel(n, mot):
    return f"{n} {mot}{'s' if n > 1 else ''}"


def _valeurs(n):
    return f"{n} valeur possible lue" if n == 1 else f"{n} valeurs possibles lues"


def decrire(c, orchestration=None, documente=True):
    """c : contenu du job (collecteurs/contenu_job.py). orchestration : {plans: [(plan, env)], declencheurs: […],
    parents: […], manuel: bool}. Renvoie {"fait": [phrases], "quand": [phrases], "attention": [phrases]}."""
    o = orchestration or {}
    actifs = c.get("actifs") or c.get("types") or {}
    fait = []

    lues = [t["nom"] for t in c.get("tables", []) if t["mode"] == "lue"]
    fichiers_lus = _formats(actifs, "FileInput")
    entree = []
    if lues:
        entree.append(["la table " if len(lues) == 1 else "les tables ", *enumerer(lues)])
    if fichiers_lus:
        entree.append([f"des fichiers {', '.join(fichiers_lus)}"])
    if entree:
        fait.append(["Il lit ", *[x for i, e in enumerate(entree) for x in ([" et "] if i else []) + e], "."])
    if c.get("requetes") and not lues and not any(t.get("source") == "requête" for t in c.get("tables", [])):
        fait.append([f"Il exécute {_pluriel(c['requetes'], 'requête')} SQL saisie{'s' if c['requetes'] > 1 else ''} "
                     "dans le job (tables à détailler)."])

    ecrites = [t for t in deplier(c.get("tables", [])) if t["mode"] == "écrite"]
    # « (String)globalMap.get("x") » n'est pas un nom de table : une seule mention, sans répéter l'expression.
    ecrites = [{**t, "nom": "table au nom calculé"} if not t.get("table") and ("globalMap" in t["nom"] or "(" in t["nom"])
               else t for t in ecrites]
    fichiers_ecrits = _formats(actifs, "FileOutput")
    sortie = []
    if ecrites:
        actions = sorted({ACTIONS.get((t.get("action") or "").upper(), "") for t in ecrites} - {""})
        sortie.append(["la table " if len(ecrites) == 1 else "les tables ", *enumerer(t["nom"] for t in ecrites),
                       f" ({', '.join(actions)})" if actions else ""])
    if fichiers_ecrits:
        sortie.append([f"des fichiers {', '.join(fichiers_ecrits)}"])
    if sortie:
        fait.append(["Il écrit dans ", *[x for i, e in enumerate(sortie) for x in ([" et dans " if i else ""]) + e], "."])

    if c.get("procedures"):
        noms = [p["nom"] for p in c["procedures"]]
        fait.append(["Il appelle " + ("la procédure stockée " if len(set(noms)) == 1 else "les procédures stockées "),
                     *enumerer(noms), "."])
    if c.get("sous_jobs"):
        fait.append(["Il lance " + ("le sous-job " if len(c["sous_jobs"]) == 1 else "les sous-jobs "),
                     *enumerer(s["nom"] for s in c["sous_jobs"]), "."])
    erreurs = c.get("joblets_erreur") or []
    autres = [j for j in c.get("joblets", []) if j not in erreurs]
    if autres:
        fait.append(["Il utilise " + ("la joblet " if len(autres) == 1 else "les joblets "), *enumerer(autres), "."])
    if erreurs:
        fait.append(["Ses erreurs sont prises en charge par " + ("la joblet " if len(erreurs) == 1 else "les joblets "),
                     *enumerer(erreurs), " (tLogCatcher)."])
    activites = [phrase for motif, phrase in ACTIVITES if any(motif.match(t) for t in actifs)]
    if activites:
        fait.append(["Il " + ", ".join(activites[:-1]) + (" et " if len(activites) > 1 else "") + activites[-1] + "."])
    tmaps, java = actifs.get("tMap", 0), sum(actifs.get(t, 0) for t in ("tJava", "tJavaRow", "tJavaFlex"))
    if tmaps or java:
        morceaux = [x for x in (f"{tmaps} tMap" if tmaps else "",
                                _pluriel(java, "bloc") + " de code Java" if java else "") if x]
        fait.append(["Il contient " + " et ".join(morceaux) + "."])
    if not fait:
        fait.append(["Aucune lecture ni écriture de données repérée : job utilitaire ou d'orchestration."])

    quand = []
    if o.get("plans"):
        envs = sorted({e for _, e in o["plans"]})
        quand.append(["Il est lancé par " + ("le plan " if len(o["plans"]) == 1 else "les plans "),
                      *enumerer(p for p, _ in o["plans"]), f" ({', '.join(envs)})."])
    if o.get("declencheurs"):
        quand.append([f"Une task le planifie aussi seule : {o['declencheurs'][0][:1].lower() + o['declencheurs'][0][1:]}."])
    if o.get("parents"):
        quand.append(["Il est appelé comme sous-job par ", *enumerer(o["parents"]), "."])
    if not quand:
        quand.append(["Il est lancé seulement à la main (task sans planification)." if o.get("manuel")
                      else "Il n'est lancé par aucune task ni aucun autre job : jamais planifié."])

    attention = []
    if not documente:
        attention.append(["Il n'est pas documenté dans le Studio."])
    if c.get("desactives"):
        attention.append([f"{_pluriel(c['desactives'], 'composant')} désactivé{'s' if c['desactives'] > 1 else ''} "
                          "(du code gardé mais qui ne s'exécute pas)."])
    notes = [n for b in c.get("java", []) for p in b["parties"] for n in p["notes"]]
    secrets = sum(1 for n in notes if n["detail"] == "secret affiché dans la console")
    if secrets:
        attention.append([f"Il affiche un secret (jeton ou mot de passe) dans la console à {_pluriel(secrets, 'endroit')}."])
    en_dur = [n["detail"].split(" en dur")[0] for n in notes if n["type"] == "en_dur"]
    if en_dur:
        genres = sorted(set(en_dur))
        attention.append([f"Valeurs écrites en dur dans le Java : {', '.join(genres)} ({len(en_dur)})."])
    autres = sorted({n["detail"] for n in notes if n["type"] == "risque" and n["detail"] != "secret affiché dans la console"})
    if autres:
        attention.append(["Risques dans le Java : " + ", ".join(autres) + "."])
    if any(s.get("dynamique") for s in c.get("sous_jobs", [])):
        attention.append(["Il lance un sous-job dont le nom est calculé à l'exécution (appel dynamique)."])
    if c.get("schema_dynamique"):
        entrees = [n for n in c["schema_dynamique"] if "Input" in n] or c["schema_dynamique"]
        attention.append(["Schéma Dynamic (", *enumerer(entrees), ") : les colonnes ne sont connues qu'à "
                          "l'exécution ; le lineage s'arrête aux tables, sans le détail des colonnes."])
    calcules = [t for t in c.get("tables", []) if t.get("expression")]
    if calcules:
        attention.append(["Table choisie à l'exécution selon ",
                          *enumerer(sorted({v for t in calcules for v in t["expression"]})),
                          f" : {_valeurs(len({x for t in calcules for x in t.get('candidats', [])}))} dans le code." if any(t.get("candidats") for t in calcules) else
                          " : valeurs non lisibles dans le code."])
    return {"fait": fait, "quand": quand, "attention": attention}
