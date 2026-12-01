"""Écrans Données : le catalogue des tables et vues de la base, et la fiche table.

Les tables viennent de l'export de la base (standard 1.0) ; les jobs qui les lisent ou les écrivent, du rapprochement
avec les tables citées dans les jobs (donnees/usages.py). Ce qui est prévu, jamais un suivi d'exécution.
"""

from collections import defaultdict
from urllib.parse import urlencode

from django.http import Http404
from django.shortcuts import render

from noyau.perimetre import perimetre_de

from .models import LectureBase
from .usages import Usages

TYPES = {"TABLE": "table", "VIEW": "vue"}
SIGNAUX = [("vues", "Vues"), ("routines", "Procédures et fonctions"), ("utilisees", "Utilisées par un job"), ("sans_job", "Aucun job"), ("vides", "Tables vides"),
           ("sans_index", "Sans index"), ("gros_sans_cluster", "Plus d'un million de lignes sans index cluster"),
           ("absentes", "Citées par un job, absentes de la base")]
GROS_VOLUME = 1_000_000


def gros_sans_cluster(o):
    return o.type == "TABLE" and o.sans_index_cluster and (o.lignes or 0) > GROS_VOLUME


def usages_du_perimetre(p):
    """Jobs du périmètre (jobs masqués exclus) par table ou procédure reliée ; tables citées que la base ne contient
    pas ; procédures appelées que la base ne contient pas."""
    from jobs.views import _lignes  # import local : jobs dépend de donnees
    u = Usages()
    par_cle, absentes, procs_absentes = defaultdict(dict), defaultdict(dict), defaultdict(dict)
    if not p.lecture_git:
        return par_cle, absentes, procs_absentes
    for l in _lignes(p):
        for a in u.procedures_du_job(l["job"]):
            cible = par_cle[a["lien"]["cle"]] if a["lien"]["cle"] else procs_absentes[a["nom"]]
            usage = cible.setdefault(l["job"].cle, {"l": l, "modes": {"appelée"}, "actions": set(), "composants": []})
            usage["composants"].append(a["composant"] or "requête SQL")
        for t in u.tables_du_job(l["job"]):
            s = t["lien"]["statut"]
            if s == "reliée":
                cible = par_cle[t["lien"]["cle"]]
            elif s in ("absente de la base", "ambiguë", "non résolue"):
                cible = absentes[(t["lien"]["schema"] or t["schema"], t["table"] or t["nom"], s)]
            else:
                continue
            usage = cible.setdefault(l["job"].cle, {"l": l, "modes": set(), "actions": set(), "composants": []})
            usage["modes"].add(t["mode"])
            if t.get("action"):
                usage["actions"].add(t["action"].lower())
            usage["composants"].append(t["composant"])
    return par_cle, absentes, procs_absentes


def catalogue(request):
    p = perimetre_de(request)
    lec = LectureBase.derniere()
    ctx = {"rubrique": "donnees", "lecture": lec}
    if not lec:
        return render(request, "donnees/liste.html", ctx)
    par_cle, absentes, procs_absentes = usages_du_perimetre(p)
    routines = [{"o": o, "jobs": sorted(par_cle.get(o.cle, {}).values(), key=lambda u: u["l"]["job"].nom.lower())}
                for o in lec.objets.filter(type__in=("PROCEDURE", "FUNCTION")).only("cle", "schema", "nom", "type")]
    objets = list(lec.objets.filter(type__in=TYPES).only("cle", "schema", "nom", "type", "lignes", "nb_colonnes",
                                                          "description", "nb_index", "sans_index_cluster"))
    lignes = []
    for o in objets:
        usages = par_cle.get(o.cle, {}).values()
        lignes.append({"o": o, "type": TYPES[o.type], "jobs": len(usages),
                       "ecrit": sum(1 for u in usages if "écrite" in u["modes"]),
                       "lu": sum(1 for u in usages if "lue" in u["modes"])})
    q, schema, signal = request.GET.get("q", "").strip(), request.GET.get("schema", ""), request.GET.get("signal", "")

    def garde_absente(s, n):
        return (not schema or s.upper() == schema.upper()) and q.lower() in n.lower()
    if q:
        lignes = [l for l in lignes if q.lower() in l["o"].nom.lower()]
    par_schema = defaultdict(int)
    for l in lignes:
        par_schema[l["o"].schema] += 1
    if schema:
        lignes = [l for l in lignes if l["o"].schema == schema]
    compte = {"routines": sum(1 for r in routines if (not schema or r["o"].schema == schema)
                              and q.lower() in r["o"].nom.lower()), "vues": sum(1 for l in lignes if l["o"].type == "VIEW"), "utilisees": sum(1 for l in lignes if l["jobs"]), "sans_job": sum(1 for l in lignes if not l["jobs"]),
              "vides": sum(1 for l in lignes if l["o"].lignes == 0),
              "sans_index": sum(1 for l in lignes if l["o"].type == "TABLE" and not l["o"].nb_index),
              "gros_sans_cluster": sum(1 for l in lignes if gros_sans_cluster(l["o"])),
              "absentes": len({(s, n) for s, n, _ in absentes if garde_absente(s, n)})}
    total = len(lignes)
    signal = signal if signal in dict(SIGNAUX) else ""
    if signal == "vues":
        lignes = [l for l in lignes if l["o"].type == "VIEW"]
    elif signal == "utilisees":
        lignes = [l for l in lignes if l["jobs"]]
    elif signal == "sans_job":
        lignes = [l for l in lignes if not l["jobs"]]
    elif signal == "vides":
        lignes = [l for l in lignes if l["o"].lignes == 0]
    elif signal == "sans_index":
        lignes = [l for l in lignes if l["o"].type == "TABLE" and not l["o"].nb_index]
    elif signal == "gros_sans_cluster":
        lignes = [l for l in lignes if gros_sans_cluster(l["o"])]
    lignes_routines, routines_absentes = [], []
    if signal == "routines":
        lignes_routines = [r for r in routines if (not schema or r["o"].schema == schema) and q.lower() in r["o"].nom.lower()]
        routines_absentes = [{"nom": n, "jobs": sorted(js.values(), key=lambda u: u["l"]["job"].nom.lower())}
                             for n, js in sorted(procs_absentes.items()) if q.lower() in n.lower()]
    lignes_absentes = []
    if signal == "absentes":
        groupes = defaultdict(lambda: {"jobs": {}, "statuts": set()})
        for (s, n, statut), jobs in absentes.items():
            if garde_absente(s, n):
                groupes[(s, n)]["jobs"].update(jobs)
                groupes[(s, n)]["statuts"].add(statut)
        lignes_absentes = [{"schema": s, "nom": n, "statuts": sorted(g["statuts"]),
                            "jobs": sorted(g["jobs"].values(), key=lambda u: u["l"]["job"].nom)}
                           for (s, n), g in sorted(groupes.items())]
    base_qs = [(k, v) for k, v in (("env", p.env), ("projet", p.projet)) if v]
    ctx.update({
        "lignes": lignes, "lignes_absentes": lignes_absentes, "lignes_routines": lignes_routines,
        "routines_absentes": routines_absentes, "q": q, "schema": schema, "signal": signal,
        "total": total, "schemas": sorted(par_schema.items()), "total_schemas": sum(par_schema.values()),
        "signaux": [(k, lib, compte[k]) for k, lib in SIGNAUX],
        "qs_schema": urlencode(base_qs + [(k, v) for k, v in (("q", q), ("signal", signal)) if v]),
        "qs_signal": urlencode(base_qs + [(k, v) for k, v in (("q", q), ("schema", schema)) if v]),
        "chiffres": {"tables": sum(1 for o in objets if o.type == "TABLE"),
                     "vues": sum(1 for o in objets if o.type == "VIEW"),
                     "colonnes": sum(o.nb_colonnes for o in objets),
                     "utilisees": sum(1 for o in objets if par_cle.get(o.cle)),
                     "sans_index": sum(1 for o in objets if o.type == "TABLE" and not o.nb_index),
                     "gros_sans_cluster": sum(1 for o in objets if gros_sans_cluster(o)),
                     "absentes": len({(s, n) for s, n, _ in absentes})},
    })
    return render(request, "donnees/liste.html", ctx)


def type_affiche(c):
    """nvarchar(50), decimal(18,2), varchar(max)…"""
    t = c.get("native_data_type") or ""
    if c.get("is_max_length"):
        return f"{t}(max)"
    if c.get("declared_string_length"):
        return f"{t}({c['declared_string_length']})"
    if t in ("decimal", "numeric") and c.get("precision"):
        return f"{t}({c['precision']},{c.get('scale') or 0})"
    return t


def nom_sql(nom, moteur):
    """Nom protégé selon le moteur : [NOM] pour SQL Server, `NOM` pour MySQL, "NOM" sinon."""
    if moteur == "SQL_SERVER":
        return "[" + nom.replace("]", "]]") + "]"
    if moteur == "MYSQL":
        return "`" + nom.replace("`", "``") + "`"
    return '"' + nom.replace('"', '""') + '"'


def requete_lecture(o, colonnes, moteur):
    """SELECT de toutes les colonnes, une par ligne, prêt à copier dans un tDBInput ou un éditeur SQL."""
    noms = [nom_sql(c["column_name"], moteur) for c in colonnes if c.get("column_name")] or ["*"]
    return "SELECT\n    " + ",\n    ".join(noms) + f"\nFROM {nom_sql(o.schema, moteur)}.{nom_sql(o.nom, moteur)};"


NATURES = {"TABLE": "table", "VIEW": "vue", "PROCEDURE": "procédure", "FUNCTION": "fonction", "TRIGGER": "trigger",
           "SYNONYM": "synonyme", "SEQUENCE": "séquence"}


def dependances(lec, liste, champ_schema, champ_objet, champ_type=None):
    """Dépendances de la base, une par objet (sans le détail par colonne), reliées à leur fiche si l'objet est lu."""
    objets = {(o["schema"].upper(), o["nom"].upper()): o for o in lec.objets.values("cle", "schema", "nom", "type")}
    vus = {}
    for x in liste:
        schema, nom = x.get(champ_schema) or "", x.get(champ_objet) or ""
        o = objets.get((schema.upper(), nom.upper()))
        vus.setdefault((schema.upper(), nom.upper()), {
            "nom": f"{schema}.{nom}" if schema else nom,
            "cle": o["cle"] if o and o["type"] in TYPES else "",
            "type": NATURES.get(o["type"], "") if o else (x.get(champ_type) or "").lower().replace("_", " ")})
    return sorted(vus.values(), key=lambda v: v["nom"].lower())


def fiche(request, cle):
    p = perimetre_de(request)
    lec = LectureBase.derniere()
    if not lec:
        raise Http404("Aucune base importée")
    o = lec.objets.filter(cle=cle).first()
    if not o:
        raise Http404("Table introuvable dans la dernière lecture de la base")
    par_cle, _, _ = usages_du_perimetre(p)
    usages = sorted(par_cle.get(cle, {}).values(), key=lambda u: u["l"]["job"].nom.lower())
    d = o.details
    if o.type not in TYPES:
        # Procédure, fonction, trigger… : paramètres, code, objets lus ou modifiés, jobs qui l'appellent.
        return render(request, "donnees/fiche_code.html", {
            "rubrique": "donnees", "o": o, "lecture": lec, "nature": NATURES.get(o.type, o.type.lower()),
            "parametres": [{**x, "type_affiche": type_affiche(x)} for x in d.get("parameters") or []],
            "appels": usages, "code": o.code.replace("\r\n", "\n").strip(),
            "dependances": dependances(lec, d.get("dependencies") or [], "referenced_schema", "referenced_object"),
            "utilise_par": dependances(lec, d.get("referenced_by") or [], "referencing_schema", "referencing_object",
                                       "referencing_object_type")})
    colonnes = [{**c, "type_affiche": type_affiche(c)} for c in d.get("columns") or []]
    index = [{**i, "colonnes": ", ".join(x["column_name"] for x in i.get("index_columns") or []
                                         if x.get("column_role") in ("KEY", None) and x.get("column_name"))}
             for i in d.get("indexes") or [] if i.get("index_name")]
    ctx = {"rubrique": "donnees", "o": o, "type": TYPES.get(o.type, o.type.lower()), "lecture": lec,
           "colonnes": colonnes, "index": index,
           "ecrivent": [u for u in usages if "écrite" in u["modes"]],
           "lisent": [u for u in usages if "écrite" not in u["modes"]],
           "cle_primaire": [c["column_name"] for c in colonnes if c.get("is_primary_key")],
           "dependances": dependances(lec, d.get("dependencies") or [], "referenced_schema", "referenced_object"),
           "utilise_par": dependances(lec, d.get("referenced_by") or [], "referencing_schema", "referencing_object",
                                      "referencing_object_type"),
           "code": o.code.replace("\r\n", "\n").strip(),
           "cles_etrangeres": d.get("foreign_keys") or [],
           "gros_sans_cluster": gros_sans_cluster(o), "gros_volume": GROS_VOLUME,
           "requete": requete_lecture(o, colonnes, lec.moteur)}
    return render(request, "donnees/fiche.html", ctx)
