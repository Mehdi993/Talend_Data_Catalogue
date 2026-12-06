"""Écrans Jobs : la liste des jobs et la fiche job (onglet Résumé).

« Quand il tourne » vient de l'orchestration (task → artefact → job, plans par les étapes) et des tRunJob
des autres jobs. C'est ce qui est prévu, jamais un suivi d'exécution.
"""

from collections import defaultdict
from urllib.parse import urlencode

import re

from django.http import FileResponse, Http404
from django.urls import reverse
from django.shortcuts import render

from donnees.models import LectureBase
from donnees.usages import Usages
from noyau.perimetre import perimetre_de

from collecteurs.regles_job import (CATEGORIES, IMPACTS, LEGENDE, NIVEAUX_CATEGORIE, POINTS, REGLES,
                                    SEUILS_PROJET, lettre_categorie_projet)
from collecteurs.regles_job import lettre as lettre_de

from .analyse import analyse_du_job, remarques_projet
from .deroule import preparer
from .contexte import contexte_a_l_execution, fiabilite_a_l_execution
from .description import decrire
from .fiabilite import LIBELLES as LIBELLES_FIABILITE, NIVEAUX as NIVEAUX_FIABILITE, fiabilite_du_job

from orchestration.models import EtapeTask, Task

STATUTS = (("tournent", "Qui tournent"), ("plan", "Lancé par un plan"), ("task", "Task planifiée"), ("sous_job", "Sous-job"),
           ("manuel", "Task manuelle"), ("jamais", "Jamais planifié"))


def _orchestration(p):
    """{clé job: [task, …]} et {id task: [noms de plans]}, dans le périmètre (environnement)."""
    par_job, plans = defaultdict(list), defaultdict(list)
    c = p.collecte
    if not c:
        return par_job, plans
    tasks = Task.objects.filter(collecte=c).exclude(artefact__job_cle="").select_related("artefact")
    if p.env:
        tasks = tasks.filter(environnement=p.env)
    for t in tasks:
        par_job[t.artefact.job_cle].append(t)
    for e in EtapeTask.objects.filter(etape__plan__collecte=c, task__isnull=False).select_related("etape__plan"):
        if e.etape.plan.nom not in plans[e.task_id]:
            plans[e.task_id].append(e.etape.plan.nom)
    return par_job, plans


def _parents(jobs):
    """{clé job: [jobs qui l'appellent par tRunJob]}"""
    parents = defaultdict(list)
    for j in jobs:
        for s in (j.contenu or {}).get("sous_jobs", []):
            if s.get("cle") and j not in parents[s["cle"]]:
                parents[s["cle"]].append(j)
    return parents


def _statuts(tous, par_job, plans, parents):
    """{clé: statut}. « Sous-job » seulement si un ancêtre (tRunJob, à toute profondeur) est lancé par une task :
    un sous-job appelé uniquement par des jobs jamais planifiés ne tourne pas non plus."""
    st = {}
    for j in tous:
        tasks = par_job.get(j.cle, [])
        st[j.cle] = ("plan" if any(plans.get(t.id) for t in tasks) else "task" if any(t.planifiee for t in tasks)
                     else "manuel" if tasks else "jamais")
    pile = [c for c, s in st.items() if s != "jamais"]
    lances = set(pile)
    enfants = defaultdict(list)
    for c, ps in parents.items():
        for pj in ps:
            enfants[pj.cle].append(c)
    while pile:
        for e in enfants.get(pile.pop(), []):
            if e not in lances:
                lances.add(e)
                pile.append(e)
                if st.get(e) == "jamais":
                    st[e] = "sous_job"
    return st


def _ecart_git(tasks):
    """L'écart avec Git le plus parlant parmi les artefacts qui exécutent ce job."""
    arts = {t.artefact for t in tasks}
    if any(a.job_dans_branche is False for a in arts):
        return "absent de la branche de PROD"
    if any(a.job_modifie_dans_git for a in arts):
        return "modifié dans Git depuis la publication"
    return ""


def _lignes(p):
    """Une ligne par job du périmètre : quand il tourne, écart avec Git, contenu, analyse et note."""
    tous = list(p.lecture_git.jobs.defer("detail"))
    par_job, plans = _orchestration(p)
    parents = _parents(tous)
    statuts = _statuts(tous, par_job, plans, parents)
    usages = Usages()
    lignes = []
    for j in tous:
        if p.projet and j.projet != p.projet:
            continue
        if usages.masque(j):  # ne touche que des schémas exclus de l'analyse pour ce projet
            continue
        tasks = par_job.get(j.cle, [])
        lignes.append({"job": j, "tasks": tasks, "statut": statuts[j.cle],
                       "plans": sorted({n for t in tasks for n in plans.get(t.id, [])}),
                       "parents": parents.get(j.cle, []), "ecart": _ecart_git(tasks), "c": j.contenu or {},
                       "fiabilite": fiabilite_a_l_execution(fiabilite_du_job(j.contenu),
                                                            contexte_a_l_execution(j.contenu, tasks)),
                       "analyse": analyse_du_job(j, {t.artefact for t in tasks}, usages)})
    return lignes


def liste(request):
    p = perimetre_de(request)
    ctx = {"rubrique": "jobs", "onglet": "liste", "lecture": p.lecture_git}
    if not p.lecture_git:
        return render(request, "jobs/liste.html", ctx)
    lignes = _lignes(p)
    jobs = lignes
    q, statut, lettre = request.GET.get("q", "").strip(), request.GET.get("statut", ""), request.GET.get("note", "")
    fiab = request.GET.get("lineage", "")
    regle = request.GET.get("regle", "")
    if q:
        lignes = [l for l in lignes if q.lower() in l["job"].cle.lower()]
    if regle:
        lignes = [l for l in lignes if any(x["regle"] == regle for x in l["analyse"]["constats"])]
    compte = defaultdict(int)
    for l in lignes:
        compte[l["statut"]] += 1
        compte["tournent"] += l["statut"] != "jamais"
    lignes_total = len(lignes)
    statut = statut if statut in dict(STATUTS) else ""
    if statut == "tournent":
        lignes = [l for l in lignes if l["statut"] != "jamais"]
    elif statut:
        lignes = [l for l in lignes if l["statut"] == statut]
    # Notes du périmètre affiché (après recherche et filtre « quand il tourne »), puis filtre par lettre.
    par_lettre = {x: sum(1 for l in lignes if l["analyse"]["lettre"] == x) for x in "ABCDE"}
    moyenne = round(sum(l["analyse"]["score"] for l in lignes) / len(lignes)) if lignes else None
    lettre = lettre if lettre in par_lettre else ""
    if lettre:
        lignes = [l for l in lignes if l["analyse"]["lettre"] == lettre]
    # Fiabilité du lineage (jobs/fiabilite.py) : compte sur la sélection, puis filtre.
    par_fiabilite = [(n, LIBELLES_FIABILITE[n], sum(1 for l in lignes if l["fiabilite"]["niveau"] == n))
                     for n in NIVEAUX_FIABILITE]
    fiab = fiab if fiab in NIVEAUX_FIABILITE else ""
    if fiab:
        lignes = [l for l in lignes if l["fiabilite"]["niveau"] == fiab]
    qs_filtre = urlencode([(k, v) for k, v in (("env", p.env), ("projet", p.projet), ("q", q), ("regle", regle)) if v])
    qs_notes = urlencode([(k, v) for k, v in (("env", p.env), ("projet", p.projet), ("q", q), ("regle", regle),
                                              ("statut", statut), ("lineage", fiab)) if v])
    qs_fiab = urlencode([(k, v) for k, v in (("env", p.env), ("projet", p.projet), ("q", q), ("regle", regle),
                                             ("statut", statut), ("note", lettre)) if v])
    ctx.update({"lignes": lignes, "q": q, "statut": statut, "total": len(jobs), "lignes_total": lignes_total,
                "regle": regle, "regle_titre": REGLES[regle][2] if regle in REGLES else "",
                "qs_filtre": qs_filtre, "qs_notes": qs_notes, "qs_fiab": qs_fiab, "fiab": fiab,
                "par_fiabilite": par_fiabilite, "lettre": lettre, "par_lettre": list(par_lettre.items()),
                "moyenne": moyenne, "lettre_moyenne": lettre_de(moyenne) if moyenne is not None else "",
                "filtres": [(k, lib, compte[k]) for k, lib in STATUTS]})
    return render(request, "jobs/liste.html", ctx)


def fiche(request, cle):
    p = perimetre_de(request)
    if not p.lecture_git:
        raise Http404("Aucune lecture Git importée")
    tous = list(p.lecture_git.jobs.defer("detail"))
    job = p.lecture_git.jobs.filter(cle=cle).first()   # le seul job lu avec son détail (déroulé, Java)
    if not job:
        raise Http404("Job introuvable")
    par_job, plans = _orchestration(p)
    tasks = sorted(par_job.get(cle, []), key=lambda t: (t.environnement, t.nom))
    par_cle = {j.cle: j for j in tous}
    c = {**(job.contenu or {}), **(job.detail or {})}
    ctx = {
        "rubrique": "jobs", "job": job, "c": c,
        "tasks": [{"t": t, "plans": plans.get(t.id, [])} for t in tasks],
        "parents": _parents(tous).get(cle, []),
        "sous_jobs": [{**s, "job": par_cle.get(s.get("cle"))} for s in c.get("sous_jobs", [])],
        "artefacts": sorted({t.artefact for t in tasks}, key=lambda a: (a.environnement, a.nom)),
        "tables": sorted(Usages().tables_du_job(job), key=lambda t: (t["mode"] != "écrite", t["nom"])),
        "base_lue": LectureBase.derniere() is not None,
        "procedures": Usages().procedures_du_job(job),
        # Routines du projet appelées, avec le code de chaque méthode (Job.detail).
        "routines": [{**r, "code": (c.get("routines_code") or {}).get(f"{r['routine']}.{r['methode']}", "")}
                     for r in c.get("routines", [])],
        # Fichiers et API : lus, appelés, puis écrits ; les copies vers l'archive à la fin.
        "ressources": sorted(Usages().ressources_du_job(job),
                             key=lambda r: (r["format"] == "copie", r["mode"] == "écrite", r["type"], r["motif"])),
        "types": list((c.get("types") or {}).items())[:12],
        # Branche d'où vient la version documentée (référence, ou branche complémentaire).
        "branche": (job.origine or {}).get("branche") or p.lecture_git.branche,
        "branche_reference": p.lecture_git.branche,
        # Anciens onglets « Fichiers et API » et « Flux » : ils mènent au Résumé (fichiers et API avec les tables,
        # image du job en tête, fenêtre de mapping d'un tMap depuis son bloc dans le déroulé).
        "onglet": "analyse" if request.GET.get("onglet") == "analyse" else "resume",
        "qs_onglet": urlencode([(k, v) for k, v in (("env", p.env), ("projet", p.projet)) if v]),
        "image_job": next((i for i in job.images if i["nom"] == "process"), None),
        "images_tmap": [i for i in job.images if i["nom"] != "process"],
        # tMap → image de sa fenêtre de mapping dans le Studio (lien dans le détail du bloc, noyau/static/noyau/deroule.js).
        "images_mapping": {i["nom"]: reverse("image_job", args=[i["fichier"]]) for i in job.images if i["nom"] != "process"},
    }
    ctx["analyse"] = analyse_du_job(job, ctx["artefacts"], Usages())
    # Dépendances de données : quand tournent les jobs liés (statut et plans), les jobs qui tournent d'abord.
    from donnees.views import dependances_de_donnees
    statuts = _statuts(tous, par_job, plans, _parents(tous))
    deps = dependances_de_donnees(job, tous)
    for cote in deps.values():
        for x in cote:
            x["statut"] = statuts.get(x["job"].cle, "jamais")
            x["plans"] = sorted({n for t in par_job.get(x["job"].cle, []) for n in plans.get(t.id, [])})
            for t in x["tables"]:
                t["url"] = reverse("fiche_table", args=[t["cle"]]) + p.qs
        cote.sort(key=lambda x: (x["statut"] == "jamais", x["job"].nom.lower()))
    ctx["dep_cotes"] = [
        ("Alimenté par", deps["amont"], "Aucun job n'écrit les tables qu'il lit (sources externes, ou tables absentes de l'export)."),
        ("Alimente", deps["aval"], "Aucun job ne lit les tables qu'il écrit (elles peuvent être lues par un outil de restitution).")]
    ctx["libelles_statut"] = dict(STATUTS)
    groupes = {}
    for x in ctx["analyse"]["constats"]:
        groupes.setdefault(x["categorie"], []).append(x)
    ctx["analyse_par_categorie"] = sorted(groupes.items(), key=lambda g: CATEGORIES.index(g[0]))
    ctx["legende"] = list(LEGENDE.items())
    ctx["niveaux"] = list(NIVEAUX_CATEGORIE.items())
    plans_envs = sorted({(nom, t.environnement) for t in tasks for nom in plans.get(t.id, [])})
    ctx["deroule"] = preparer(c.get("deroule"))
    ctx["tables_ordre"] = tables_par_ordre(ctx["tables"], c.get("deroule"), ctx["deroule"], ctx["ressources"])
    # En-tête en chiffres : la taille du job en un coup d'œil.
    # Contexte à l'exécution : valeurs du Studio remplacées par les tasks, tContextLoad, chargement implicite.
    ctx["contexte_exec"] = contexte_a_l_execution(job.contenu, tasks)
    ctx["fiabilite"] = fiabilite_a_l_execution(fiabilite_du_job(job.contenu), ctx["contexte_exec"])
    ctx["chiffres"] = {
        "lues": sum(1 for g in ctx["tables_ordre"] if "lue" in g["mode"]),
        "ecrites": sum(1 for g in ctx["tables_ordre"] if "écrite" in g["mode"]),
        "fichiers": len({r["motif"] for r in ctx["ressources"] if r.get("format") != "copie"}),
        "etapes": (ctx["deroule"] or {}).get("nb_etapes", 0),
        "composants": c.get("composants", 0), "desactives": c.get("desactives", 0),
        "plomberie": (ctx["deroule"] or {}).get("plomberie", 0),
        "constats": len(ctx["analyse"]["constats"]),
        "amont": len(deps["amont"]), "aval": len(deps["aval"]),
    }
    ctx["description"] = decrire(c, {
        "plans": plans_envs, "declencheurs": [t.declencheur for t in tasks if t.planifiee],
        "parents": [pj.nom for pj in ctx["parents"]], "manuel": bool(tasks)},
        documente=bool(job.objectif or job.description))
    ce = ctx["contexte_exec"]
    if ce["remplacees"]:
        ctx["description"]["attention"].append([
            f"{len(ce['remplacees'])} variable{'s' if len(ce['remplacees']) > 1 else ''} de contexte "
            f"remplacée{'s' if len(ce['remplacees']) > 1 else ''} par la task à l'exécution"
            + (f", dont des noms de tables ({', '.join(ce['tables_touchees'][:3])})" if ce["tables_touchees"] else "")
            + "."])
    for phrase in ce["chargements"]:
        ctx["description"]["attention"].append([phrase + "."])
    return render(request, "jobs/fiche.html", ctx)



OPERATIONS = {"truncate": "vidée (TRUNCATE)", "insert": "insertion", "update": "mise à jour", "delete": "suppression",
              "merge": "fusion (MERGE)", "upsert": "insertion ou mise à jour", "insert_or_update": "insertion ou mise à jour",
              "update_or_insert": "mise à jour ou insertion", "create": "création", "select_into": "création (SELECT INTO)",
              "drop": "suppression de la table"}


def tables_par_ordre(tables, brut, deroule, ressources=()):
    """Une ligne par table : ses opérations dans l'ordre du job (numéro d'étape), au lieu d'une ligne par composant.
    Ex. : ODS.T · 1. vidée (TRUNCATE) par tDBRow_1 → 2. insertion par tDBOutput_2."""
    etapes = (brut or {}).get("etapes", {})
    numeros = (deroule or {}).get("numeros", {})
    etape_de = {n: cle for cle, e in etapes.items() for n in e["composants"]}
    action_de = {t["composant"]: t["action"] for e in etapes.values() for t in e.get("ecrites", []) if t.get("action")}
    groupes = {}
    for rang, t in enumerate(tables):
        lien = t.get("lien") or {}
        nom = (f"{lien.get('schema') or t.get('schema')}." if (lien.get("schema") or t.get("schema")) else "") + \
            (t.get("table") or "") if t.get("table") else t["nom"]
        cle = lien.get("cle") or nom.lower()
        g = groupes.setdefault(cle, {"t": t, "nom": nom, "ops": [], "modes": set()})
        num = numeros.get(etape_de.get(t["composant"]))
        action = action_de.get(t["composant"]) if t["mode"] == "écrite" else ""
        libelle = "lue" if t["mode"] == "lue" else \
            (action if action and action not in OPERATIONS else OPERATIONS.get(action or (t.get("action") or "").lower(),
                                                                               (t.get("action") or "écrite").lower()))
        op = {"num": num, "libelle": libelle, "composant": t["composant"], "requete": t.get("source") == "requête",
              "possible": t.get("possible", False), "expression": ", ".join(t.get("expression") or ()),
              "valeurs_par": ", ".join(t.get("valeurs_par") or ())}
        if g["t"].get("possible") and not t.get("possible"):
            g["t"] = t   # la ligne garde le nom écrit en dur (TRUNCATE…) plutôt que la valeur possible
        if not any(o["libelle"] == op["libelle"] and o["composant"] == op["composant"] for o in g["ops"]):
            g["ops"].append({**op, "rang": rang})
        g["modes"].add(t["mode"])
    lignes = []
    for g in groupes.values():
        g["ops"].sort(key=lambda o: (o["num"] is None, o["num"] or 0, o["libelle"] == "lue", o["rang"]))
        g["mode"] = "lue et écrite" if len(g["modes"]) > 1 else next(iter(g["modes"]))
        g["calcule"] = not g["t"].get("table") and ("globalMap" in g["nom"] or "(" in g["nom"])
        lignes.append(g)
    # Fichiers et API : dans le même tableau que les tables, ce sont aussi des sources et des cibles du job.
    for r in ressources:
        copie = r.get("format") == "copie"
        g = next((x for x in lignes if x.get("ressource") and x["nom"] == r["motif"]), None)
        if not g:
            g = {"t": r, "nom": r["motif"], "ops": [], "modes": set(), "ressource": True, "copie": copie}
            lignes.append(g)
        g["copie"] = g["copie"] and copie
        if not copie and g["t"].get("format") == "copie":
            g["t"] = r   # la ligne montre le format et les colonnes du composant qui lit ou écrit vraiment
        if copie:
            libelle = "copié" if r["mode"] == "lue" else "reçoit la copie"
        else:
            libelle = ("appelée" if r["type"] == "api" else "lu") if r["mode"] == "lue" else "écrit"
        g["ops"].append({"num": numeros.get(etape_de.get(r["composant"])), "libelle": libelle,
                         "composant": r["composant"], "rang": len(g["ops"])})
        g["modes"].add(r["mode"])
        g["mode"] = "lu et écrit" if len(g["modes"]) > 1 else ("lu" if "lue" in g["modes"] else "écrit")
        g["ops"].sort(key=lambda o: (o["num"] is None, o["num"] or 0, o["rang"]))
    lignes.sort(key=lambda g: (min((o["num"] or 999) for o in g["ops"]), g["mode"] in ("lue", "lu"), g["nom"]))
    return lignes


FICHIER_IMAGE = re.compile(r"^[0-9a-f]{20}\.png$")


def image(request, fichier):
    """Image du Studio (job ou tMap), lue dans le dossier de la dernière lecture Git. Nom contrôlé : pas de chemin."""
    lec = perimetre_de(request).lecture_git
    if not lec or not FICHIER_IMAGE.match(fichier):
        raise Http404("Image introuvable")
    chemin = lec.dossier_images / fichier
    if not chemin.is_file():
        raise Http404("Image introuvable")
    return FileResponse(open(chemin, "rb"), content_type="image/png")


def analyse_projet(request):
    """Statistiques de l'analyse sur le périmètre : notes, catégories, règles, et une vue détaillée de la performance."""
    p = perimetre_de(request)
    ctx = {"rubrique": "jobs", "onglet": "analyse", "lecture": p.lecture_git}
    if not p.lecture_git:
        return render(request, "jobs/analyse_projet.html", ctx)
    tournent = request.GET.get("tournent") == "1"
    toutes = _lignes(p)
    lignes = [l for l in toutes if l["statut"] != "jamais"] if tournent else toutes
    n = len(lignes) or 1
    moyenne = round(sum(l["analyse"]["score"] for l in lignes) / n)
    repartition = [{"lettre": x, "nb": sum(1 for l in lignes if l["analyse"]["lettre"] == x),
                    "libelle": LEGENDE[x][1]} for x in "ABCDE"]
    for r in repartition:
        r["pct"] = round(100 * r["nb"] / n)
    categories = []
    for i, cat in enumerate(CATEGORIES):
        notes = [l["analyse"]["categories"][i] for l in lignes]
        graves = sum(1 for x in notes if x["graves"])
        pct = round(100 * graves / n)
        categories.append({"categorie": cat, "lettre": lettre_categorie_projet(pct), "pct_graves": pct,
                           "graves": graves, "touches": sum(1 for x in notes if x["nb"]),
                           "repartition": [{"lettre": x, "nb": sum(1 for y in notes if y["lettre"] == x)} for x in "ABCDE"]})
    compte, composants = defaultdict(int), defaultdict(int)
    for l in lignes:
        for x in l["analyse"]["constats"]:
            compte[x["regle"]] += 1
            composants[x["regle"]] += len(x["composants"])
    regles = sorted(({"regle": r, "categorie": REGLES[r][0], "gravite": REGLES[r][1], "titre": REGLES[r][2],
                      "correction": REGLES[r][3], "impact": IMPACTS.get(r, ""), "nb": nb,
                      "pct": round(100 * nb / n), "composants": composants[r]} for r, nb in compte.items()),
                    key=lambda x: (-x["nb"], x["regle"]))
    perf = [r for r in regles if r["categorie"] == "Performance"]
    perf.sort(key=lambda r: ({"erreur": 0, "alerte": 1, "info": 2}[r["gravite"]], -r["nb"]))

    def points_perf(l):
        return sum(POINTS[x["gravite"]] for x in l["analyse"]["constats"] if x["categorie"] == "Performance")
    a_traiter_perf = sorted((l for l in lignes if points_perf(l) and l["statut"] != "jamais"),
                            key=lambda l: (-points_perf(l), l["job"].nom))[:15]
    for l in a_traiter_perf:
        l["perf"] = [x for x in l["analyse"]["constats"] if x["categorie"] == "Performance"]
    prioritaires = sorted((l for l in lignes if l["statut"] != "jamais"),
                          key=lambda l: (l["analyse"]["score"], l["job"].nom))[:10]
    qs = urlencode([(k, v) for k, v in (("env", p.env), ("projet", p.projet)) if v])
    ctx.update({"nb": len(lignes), "total": len(toutes), "tournent": tournent, "moyenne": moyenne,
                "lettre": lettre_de(moyenne), "repartition": repartition, "categories": categories,
                "regles": regles, "perf": perf, "a_traiter_perf": a_traiter_perf, "prioritaires": prioritaires,
                "legende": list(LEGENDE.items()), "niveaux": list(NIVEAUX_CATEGORIE.items()),
                "seuils": SEUILS_PROJET, "qs": qs, "remarques": remarques_projet(Usages(), p.lecture_git, [l["job"] for l in lignes])})
    return render(request, "jobs/analyse_projet.html", ctx)


def historique(request):
    """Historique des collectes Git (jobs/historique.py) : une ligne par collecte, et ce qui a changé entre une
    collecte et la précédente. Lecture seule ; revenir à une collecte se fait en la réimportant (commande affichée)."""
    from .historique import cle_dossier, comparer
    from .models import HistoriqueGit
    collectes = list(HistoriqueGit.objects.all())
    lec = perimetre_de(request).lecture_git
    choisie = next((h for h in collectes if str(h.id) == request.GET.get("collecte")), collectes[0] if collectes else None)
    precedente = collectes[collectes.index(choisie) + 1] if choisie and collectes.index(choisie) + 1 < len(collectes) else None
    for h in collectes:
        h.affichee = bool(lec) and h.dossier == cle_dossier(lec.dossier)
        h.barre = [{"lettre": x, "nb": h.repartition.get(x, 0)} for x in "ABCDE"]
        h.date = h.lu_le[:16].replace("T", " ")
    comparaison = comparer(precedente, choisie) if precedente else None
    for r in (comparaison or {}).get("regles", []):
        r["titre"] = REGLES[r["regle"]][2] if r["regle"] in REGLES else ""
    return render(request, "jobs/historique.html", {
        "rubrique": "accueil", "collectes": collectes, "choisie": choisie, "precedente": precedente,
        "comparaison": comparaison})
