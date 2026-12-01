"""Écrans Données : le catalogue des tables et vues de la base, et la fiche table.

Les tables viennent de l'export de la base (standard 1.0) ; les jobs qui les lisent ou les écrivent, du rapprochement
avec les tables citées dans les jobs (donnees/usages.py). Ce qui est prévu, jamais un suivi d'exécution.
"""

from collections import defaultdict
from urllib.parse import urlencode

from django.http import Http404
from django.shortcuts import render
from django.urls import reverse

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


# ---------------------------------------------------------------- Lineage des tables

PROFONDEURS = (("1", "1 niveau"), ("2", "2 niveaux"), ("3", "3 niveaux"), ("0", "Tout"))
LIBELLES_SENS = (("amont", "Amont", "d'où ça vient"), ("aval", "Aval", "où ça va"), ("les_deux", "Les deux", ""))
COLONNES_VISIBLES = 8


def _quand(l):
    """« Quand il tourne », en texte court, pour le graphe."""
    from jobs.views import STATUTS
    if l["statut"] == "plan" and l["plans"]:
        return "plan " + ", ".join(l["plans"][:2]) + (f" + {len(l['plans']) - 2}" if len(l["plans"]) > 2 else "")
    if l["statut"] == "sous_job" and l["parents"]:
        return "sous-job de " + ", ".join(pj.nom for pj in l["parents"][:2])
    return dict(STATUTS).get(l["statut"], l["statut"]).lower()


from .lineage import nom_table  # noqa: E402


def _qui_tournent(par_cle, tous):
    """Sans « tous » : seulement les jobs qui tournent (plan, task, sous-job, task manuelle). Les copies et
    anciennes versions jamais planifiées encombrent le lineage sans rien alimenter."""
    if tous:
        return par_cle
    res = {}
    for cle, jobs in par_cle.items():
        gardes = {cj: u for cj, u in jobs.items() if u["l"]["statut"] != "jamais"}
        if gardes:
            res[cle] = gardes
    return res


def graphe_du_perimetre(p, lec, tous=True):
    """Graphe du lineage des tables du périmètre : jobs (masqués exclus) et dépendances des vues."""
    from .lineage import construire
    par_cle = _qui_tournent(usages_du_perimetre(p)[0], tous)
    qs = p.qs
    usages = {cle: {cj: {"modes": u["modes"], "job": {
        "cle": cj, "nom": u["l"]["job"].nom, "statut": u["l"]["statut"], "quand": _quand(u["l"]),
        "url": reverse("fiche_job", args=[cj]) + qs}} for cj, u in jobs.items()} for cle, jobs in par_cle.items()}
    u = Usages()
    flux = {}
    for jobs in par_cle.values():
        for cj, x in jobs.items():
            if cj not in flux:
                flux[cj] = u.flux_du_job(x["l"]["job"])
    return construire(usages, _vues(lec), {cj: f for cj, f in flux.items() if f is not None})


def _bloc(o, couche, g, qs):
    colonnes = sorted((o.details or {}).get("columns") or [],
                      key=lambda c: (not c.get("is_primary_key"), c.get("ordinal_position") or 0))
    return {"cle": o.cle, "schema": o.schema, "nom": o.nom, "type": TYPES.get(o.type, o.type.lower()),
            "couche": couche, "lignes": o.lignes, "url": reverse("fiche_table", args=[o.cle]) + qs,
            "colonnes": [{"n": c.get("column_name"), "t": type_affiche(c), "pk": bool(c.get("is_primary_key"))}
                         for c in colonnes],
            "boucles": sorted(g.boucles.get(o.cle, {}).values(), key=lambda j: j["nom"].lower()),
            "sans_source": sorted(g.sans_source.get(o.cle, {}).values(), key=lambda j: j["nom"].lower())}


def _reglages(request):
    sens = request.GET.get("sens", "les_deux")
    profondeur = request.GET.get("profondeur", "2")
    return (sens if sens in ("amont", "aval", "les_deux") else "les_deux",
            profondeur if profondeur in dict(PROFONDEURS) else "2", request.GET.get("techniques") == "1")


def _urls(p, champ, cle, sens, profondeur, techniques, tous):
    """Liens des puces Sens, Profondeur, Tables techniques, Jobs et « Centrer ici », en gardant le périmètre."""
    base = {k: v for k, v in (("env", p.env), ("projet", p.projet)) if v}

    def u(**x):
        r = {**base, champ: cle, "sens": sens, "profondeur": profondeur, **({"techniques": "1"} if techniques else {}),
             **({"tous": "1"} if tous else {})}
        r.update(x)
        return "?" + urlencode({k: v for k, v in r.items() if v is not None})
    return {"url_sens": {s: u(sens=s) for s, *_ in LIBELLES_SENS},
            "url_profondeur": {pr: u(profondeur=pr) for pr, _ in PROFONDEURS},
            "url_techniques": u(techniques=None if techniques else "1"),
            "url_tous": u(tous=None if tous else "1"),
            "url_recentrer": u(**{champ: None}) + f"&{champ}="}


def _url_liste(p, q, tous):
    """Lien de la puce « Jobs » sur la liste (sans point de départ choisi)."""
    r = {k: v for k, v in (("env", p.env), ("projet", p.projet), ("q", q)) if v}
    if not tous:
        r["tous"] = "1"
    return "?" + urlencode(r)


def _masques(lec):
    return {x["cle"] for x in lec.objets.filter(type__in=TYPES).values("cle", "schema")
            if x["schema"].upper() in lec.schemas_techniques}


def _vues(lec):
    """[(clé vue, [clés des tables et vues qu'elle lit])], d'après les dépendances de la base."""
    objets = {(o["schema"].upper(), o["nom"].upper()): o["cle"]
              for o in lec.objets.filter(type__in=TYPES).values("cle", "schema", "nom")}
    vues = []
    for v in lec.objets.filter(type="VIEW").only("cle", "details"):
        lues = {objets.get(((x.get("referenced_schema") or "").upper(), (x.get("referenced_object") or "").upper()))
                for x in (v.details or {}).get("dependencies") or []}
        vues.append((v.cle, sorted(c for c in lues if c)))
    return vues


def lineage(request):
    from .lineage import parcourir
    p = perimetre_de(request)
    lec = LectureBase.derniere()
    ctx = {"rubrique": "lineage", "vision": "tables", "lecture": lec, "profondeurs": PROFONDEURS,
           "libelles_sens": LIBELLES_SENS}
    if not lec or not p.lecture_git:
        return render(request, "donnees/lineage.html", ctx)
    tous = request.GET.get("tous") == "1"
    g = graphe_du_perimetre(p, lec, tous)
    cle, q = request.GET.get("table", ""), request.GET.get("q", "").strip()
    sens, profondeur, techniques = _reglages(request)
    ctx.update({"sens": sens, "profondeur": profondeur, "techniques": techniques, "q": q, "tous": tous,
                "url_tous": _url_liste(p, q, tous),
                "schemas_techniques": lec.schemas_techniques})
    o = lec.objets.filter(cle=cle, type__in=TYPES).first() if cle else None
    if not o:
        # Pas de table choisie : recherche, sinon les tables les plus reliées.
        noeuds = lec.objets.filter(type__in=TYPES).only("cle", "schema", "nom", "type")
        lignes = [{"o": x, "amont": len(g.pred.get(x.cle, ())), "aval": len(g.succ.get(x.cle, ()))}
                  for x in noeuds if g.contient(x.cle)]
        nb_tables = len(lignes)
        if q:
            lignes = [l for l in lignes if q.lower() in f"{l['o'].schema}.{l['o'].nom}".lower()]
        lignes.sort(key=lambda l: (-(l["amont"] + l["aval"]), l["o"].schema, l["o"].nom))
        ctx.update({"lignes": lignes[:30], "nb_lignes": len(lignes),
                    "nb_tables": nb_tables, "nb_liens": len(g.liens)})
        return render(request, "donnees/lineage.html", ctx)
    masques = set() if techniques else _masques(lec)
    r = parcourir(g, o.cle, sens, int(profondeur), masques)
    objets = {x.cle: x for x in lec.objets.filter(cle__in=list(r["couches"]))}
    qs = p.qs
    donnees = {"vision": "tables", "depart": o.cle, "liens": r["liens"], "colonnes_visibles": COLONNES_VISIBLES,
               "blocs": [_bloc(objets[c], n, g, qs) for c, n in r["couches"].items() if c in objets]}
    ctx.update({"o": o, "titre_depart": f"{o.schema}.{o.nom}", "url_depart": reverse("fiche_table", args=[o.cle]) + qs,
                "donnees": donnees,
                "nb_masques": len(parcourir(g, o.cle, sens, int(profondeur))["couches"]) - len(r["couches"]),
                **_urls(p, "table", o.cle, sens, profondeur, techniques, tous)})
    return render(request, "donnees/lineage.html", ctx)


def _paire(a, b, l, qs_lineage):
    return {"de": nom_table(a), "vers": nom_table(b), "vue": l["nature"] == "vue",
            "url": reverse("lineage") + qs_lineage + urlencode({"table": b}),
            "jobs": [j["nom"] for j in sorted(l["jobs"].values(), key=lambda j: j["nom"].lower())]}


def lineage_ensemble(request):
    """Vue d'ensemble : les flux entre schémas, sans choisir de table (une vue de gouvernance)."""
    from .lineage import carte_schemas
    p = perimetre_de(request)
    lec = LectureBase.derniere()
    ctx = {"rubrique": "lineage", "vision": "ensemble", "lecture": lec}
    if not lec or not p.lecture_git:
        return render(request, "donnees/lineage.html", ctx)
    tous, techniques = request.GET.get("tous") == "1", request.GET.get("techniques") == "1"
    g = graphe_du_perimetre(p, lec, tous)
    techniques_schemas = set(lec.schemas_techniques)
    objets = list(lec.objets.filter(type__in=TYPES).values("cle", "schema"))
    schema_de = {o["cle"]: o["schema"] for o in objets if techniques or o["schema"].upper() not in techniques_schemas}
    total = defaultdict(int)
    for o in objets:
        total[o["schema"]] += 1
    c = carte_schemas(g, schema_de)
    base = {k: v for k, v in (("env", p.env), ("projet", p.projet)) if v}
    qs_lineage = "?" + urlencode({**base, **({"tous": "1"} if tous else {})}) + ("&" if base or tous else "")
    qs = p.qs
    PAIRES_MAX = 300
    blocs = []
    for s, x in sorted(c["schemas"].items(), key=lambda i: (i[1]["rang"], i[0])):
        interne = c["liens"].get((s, s))
        lignes = [{"n": "tables et vues reliées", "t": str(len(x["tables"]))},
                  {"n": "dans la base", "t": str(total.get(s, 0))},
                  {"n": "alimentées sans table source", "t": str(len(x["entrees"]))}]
        if interne:
            lignes.append({"n": "flux internes", "t": f"{len(interne['paires'])} liens"})
        blocs.append({"cle": "schema:" + s, "schema": "Schéma", "nom": s, "type": "schéma", "couche": x["rang"],
                      "colonnes": lignes, "boucles": [], "sans_source": [],
                      "url": reverse("donnees") + "?" + urlencode({**base, "schema": s}),
                      "nb_jobs_internes": len(interne["jobs"]) if interne else 0,
                      "internes": [_paire(a, b, l, qs_lineage) for a, b, l in sorted(interne["paires"], key=lambda z: z[:2])][:PAIRES_MAX] if interne else [],
                      "entrees": [{"n": nom_table(t), "url": reverse("lineage") + qs_lineage + urlencode({"table": t})}
                                  for t in sorted(x["entrees"])][:PAIRES_MAX]})
    liens = []
    for (sa, sb), e in sorted(c["liens"].items()):
        if sa == sb:
            continue
        liens.append({"de": "schema:" + sa, "vers": "schema:" + sb, "nature": "vue" if e["vues"] == len(e["paires"]) else "job",
                      "jobs": [], "tables": [], "libelle": f"{len(e['paires'])} lien{'s' if len(e['paires']) > 1 else ''} · {len(e['jobs'])} job{'s' if len(e['jobs']) > 1 else ''}",
                      "nb_paires": len(e["paires"]), "nb_jobs": len(e["jobs"]), "nb_vues": e["vues"],
                      "paires": [_paire(a, b, l, qs_lineage) for a, b, l in sorted(e["paires"], key=lambda z: z[:2])][:PAIRES_MAX]})
    def u(**x):
        r = {**base, **({"tous": "1"} if tous else {}), **({"techniques": "1"} if techniques else {})}
        r.update(x)
        return "?" + urlencode({k: v for k, v in r.items() if v is not None})
    ctx.update({"tous": tous, "techniques": techniques, "schemas_techniques": lec.schemas_techniques,
                "url_tous": u(tous=None if tous else "1"), "url_techniques": u(techniques=None if techniques else "1"),
                "donnees": {"vision": "schemas", "depart": "", "blocs": blocs, "liens": liens, "colonnes_visibles": 10},
                "nb_schemas": len(blocs), "nb_flux": len(liens)})
    return render(request, "donnees/lineage.html", ctx)


def dependances_de_donnees(job, jobs):
    """Fiche job, « Dépendances de données » : les jobs qui écrivent les tables qu'il lit (alimenté par) et ceux qui
    lisent les tables qu'il écrit (alimente), avec les tables en commun. Une vue est transparente ; les tables des
    schémas techniques (framework de logs) ne relient pas les jobs. Ce que l'orchestration ne montre pas : deux jobs
    de plans différents peuvent dépendre l'un de l'autre par une table."""
    from .lineage import construire_jobs
    lec = LectureBase.derniere()
    if not lec:
        return {"amont": [], "aval": []}
    u = Usages(lec)
    usages = defaultdict(dict)
    for j in jobs:
        for t in u.tables_du_job(j):
            if t["lien"]["statut"] != "reliée":
                continue
            x = usages[t["lien"]["cle"]].setdefault(j.cle, {"modes": set(), "job": {"cle": j.cle, "nom": j.nom}})
            x["modes"].add(t["mode"])
    g = construire_jobs(usages, _vues(lec), _masques(lec))
    par_cle = {j.cle: j for j in jobs}

    def lignes(cote):
        res = []
        for (a, b), l in g.liens.items():
            autre = a if cote == "amont" else b
            if (b if cote == "amont" else a) == job.cle and autre in par_cle:
                res.append({"job": par_cle[autre], "tables": sorted(l["tables"].values(), key=lambda t: t["nom"])})
        return sorted(res, key=lambda x: x["job"].nom.lower())
    return {"amont": lignes("amont"), "aval": lignes("aval")}
