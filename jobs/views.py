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

from .analyse import analyse_du_job
from .description import decrire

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
    tous = list(p.lecture_git.jobs.all())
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
                       "analyse": analyse_du_job(j, {t.artefact for t in tasks})})
    return lignes


def liste(request):
    p = perimetre_de(request)
    ctx = {"rubrique": "jobs", "onglet": "liste", "lecture": p.lecture_git}
    if not p.lecture_git:
        return render(request, "jobs/liste.html", ctx)
    lignes = _lignes(p)
    jobs = lignes
    q, statut, lettre = request.GET.get("q", "").strip(), request.GET.get("statut", ""), request.GET.get("note", "")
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
    qs_filtre = urlencode([(k, v) for k, v in (("env", p.env), ("projet", p.projet), ("q", q), ("regle", regle)) if v])
    qs_notes = urlencode([(k, v) for k, v in (("env", p.env), ("projet", p.projet), ("q", q), ("regle", regle),
                                              ("statut", statut)) if v])
    ctx.update({"lignes": lignes, "q": q, "statut": statut, "total": len(jobs), "lignes_total": lignes_total,
                "regle": regle, "regle_titre": REGLES[regle][2] if regle in REGLES else "",
                "qs_filtre": qs_filtre, "qs_notes": qs_notes, "lettre": lettre, "par_lettre": list(par_lettre.items()),
                "moyenne": moyenne, "lettre_moyenne": lettre_de(moyenne) if moyenne is not None else "",
                "filtres": [(k, lib, compte[k]) for k, lib in STATUTS]})
    return render(request, "jobs/liste.html", ctx)


def fiche(request, cle):
    p = perimetre_de(request)
    if not p.lecture_git:
        raise Http404("Aucune lecture Git importée")
    tous = list(p.lecture_git.jobs.all())
    job = next((j for j in tous if j.cle == cle), None)
    if not job:
        raise Http404("Job introuvable")
    par_job, plans = _orchestration(p)
    tasks = sorted(par_job.get(cle, []), key=lambda t: (t.environnement, t.nom))
    par_cle = {j.cle: j for j in tous}
    c = job.contenu or {}
    ctx = {
        "rubrique": "jobs", "job": job, "c": c,
        "tasks": [{"t": t, "plans": plans.get(t.id, [])} for t in tasks],
        "parents": _parents(tous).get(cle, []),
        "sous_jobs": [{**s, "job": par_cle.get(s.get("cle"))} for s in c.get("sous_jobs", [])],
        "artefacts": sorted({t.artefact for t in tasks}, key=lambda a: (a.environnement, a.nom)),
        "tables": sorted(Usages().tables_du_job(job), key=lambda t: (t["mode"] != "écrite", t["nom"])),
        "base_lue": LectureBase.derniere() is not None,
        "procedures": Usages().procedures_du_job(job),
        # Fichiers et API : lus, appelés, puis écrits ; les copies vers l'archive à la fin.
        "ressources": sorted(Usages().ressources_du_job(job),
                             key=lambda r: (r["format"] == "copie", r["mode"] == "écrite", r["type"], r["motif"])),
        "types": list((c.get("types") or {}).items())[:12],
        "branche": p.lecture_git.branche,
        "onglet": request.GET.get("onglet") if request.GET.get("onglet") in ("flux", "analyse", "fichiers") else "resume",
        "qs_onglet": urlencode([(k, v) for k, v in (("env", p.env), ("projet", p.projet)) if v]),
        "image_job": next((i for i in job.images if i["nom"] == "process"), None),
        "images_tmap": [i for i in job.images if i["nom"] != "process"],
    }
    ctx["analyse"] = analyse_du_job(job, ctx["artefacts"])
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
    ctx["description"] = decrire(c, {
        "plans": plans_envs, "declencheurs": [t.declencheur for t in tasks if t.planifiee],
        "parents": [pj.nom for pj in ctx["parents"]], "manuel": bool(tasks)},
        documente=bool(job.objectif or job.description))
    return render(request, "jobs/fiche.html", ctx)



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
                "seuils": SEUILS_PROJET, "qs": qs})
    return render(request, "jobs/analyse_projet.html", ctx)
