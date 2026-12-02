from collections import Counter

from django.db.models import Prefetch
from django.shortcuts import render

from noyau.perimetre import perimetre_de

from .models import Constat, Etape, EtapeTask


def planifie(request):
    """« Ce qui est planifié » : plans, étapes, tasks, puis tasks planifiées hors plan."""
    p = perimetre_de(request)
    ctx = {"rubrique": "orchestration", "onglet": "planifie"}
    c = p.collecte
    if not c:
        return render(request, "orchestration/planifie.html", ctx)

    plans = c.plans.prefetch_related(Prefetch("etapes", queryset=Etape.objects.prefetch_related(
        Prefetch("lignes", queryset=EtapeTask.objects.select_related("task__artefact")))))
    tasks = c.tasks.select_related("artefact")
    if p.env:
        plans, tasks = plans.filter(environnement=p.env), tasks.filter(environnement=p.env)
    if p.projet:
        plans = plans.filter(etapes__lignes__task__projet=p.projet).distinct()
        tasks = tasks.filter(projet=p.projet)

    git = None
    if c.lecture_git:
        arts = c.artefacts.all()
        if p.env:
            arts = arts.filter(environnement=p.env)
        if p.projet:
            arts = arts.filter(projet=p.projet)
        relies = arts.exclude(job_cle="")
        n, r = arts.count(), relies.count()
        git = {"branche": c.lecture_git.branche, "mode": c.lecture_git.mode, "lu_le": c.lecture_git.lu_le,
               "artefacts": n, "relies": r, "taux": round(100 * r / n) if n else 0,
               "modifies": relies.filter(job_modifie_dans_git=True, branche=c.lecture_git.branche).count(),
               "autre_branche": relies.filter(job_modifie_dans_git=True).exclude(branche=c.lecture_git.branche).count(),
               "hors_branche": relies.filter(job_dans_branche=False).count()}

    dans_un_plan = set(EtapeTask.objects.filter(etape__plan__collecte=c, task__isnull=False)
                       .values_list("task_id", flat=True))
    hors_plan = [t for t in tasks if t.id not in dans_un_plan]
    ctx.update({
        "plans": plans,
        "git": git,
        "hors_plan_planifiees": [t for t in hors_plan if t.planifiee],
        "nb_hors_plan_manuelles": sum(1 for t in hors_plan if not t.planifiee),
        "nb_tasks_dans_plan": sum(1 for t in tasks if t.id in dans_un_plan),
        "nb_tasks": len(tasks),
    })
    return render(request, "orchestration/planifie.html", ctx)


def audit(request):
    """Les constats de l'audit, filtrables par gravité et par règle, regroupés par règle."""
    p = perimetre_de(request)
    ctx = {"rubrique": "orchestration", "onglet": "audit"}
    c = p.collecte
    if not c:
        return render(request, "orchestration/audit.html", ctx)

    base = c.constats.all()
    if p.env:
        base = base.filter(environnement=p.env)
    if p.projet:
        # Un constat porte sur un artefact, une task ou un plan : on garde ceux du projet choisi.
        cles = set(c.tasks.filter(projet=p.projet).values_list("cle", flat=True))
        cles |= set(c.artefacts.filter(projet=p.projet).values_list("cle", flat=True))
        cles |= set(c.plans.filter(etapes__lignes__task__projet=p.projet).values_list("cle", flat=True))
        base = base.filter(objet_cle__in=cles)

    gravite, regle = request.GET.get("gravite", ""), request.GET.get("regle", "")
    gravite = gravite if gravite in Constat.GRAVITES else ""
    # Chaque compteur tient compte de l'autre filtre (règle pour les gravités, gravité pour les règles).
    par_gravite = Counter((base.filter(regle=regle) if regle else base).values_list("gravite", flat=True))
    par_regle = Counter((base.filter(gravite=gravite) if gravite else base).values_list("regle", flat=True))

    choisis = base
    if gravite:
        choisis = choisis.filter(gravite=gravite)
    if regle:
        choisis = choisis.filter(regle=regle)

    groupes = {}
    for x in choisis:
        g = groupes.setdefault(x.regle, {"regle": x.regle, "gravite": x.gravite, "constat": x.constat,
                                         "recommandation": x.recommandation, "lignes": []})
        g["lignes"].append(x)
    ordre = {g: i for i, g in enumerate(Constat.GRAVITES)}
    groupes = sorted(groupes.values(), key=lambda g: (ordre.get(g["gravite"], 9), g["regle"]))

    ctx.update({
        "groupes": groupes, "gravite": gravite, "regle": regle, "total": choisis.count(),
        "filtres_gravite": [(g, par_gravite.get(g, 0)) for g in Constat.GRAVITES],
        "filtres_regle": sorted(par_regle.items()),
    })
    return render(request, "orchestration/audit.html", ctx)


JOURS = ["lun.", "mar.", "mer.", "jeu.", "ven.", "sam.", "dim."]


def _jours_lisibles(jours):
    if len(jours) == 7:
        return "tous les jours"
    if jours == [0, 1, 2, 3, 4]:
        return "du lundi au vendredi"
    if jours == [5, 6]:
        return "le week-end"
    return ", ".join(JOURS[j] for j in jours)


def horaires(request):
    """Journée type : une frise de 24 heures, une ligne par plan ou task planifié, un jalon à chaque lancement.

    Les plans et les tasks qui ont leur propre planification y figurent tous les deux : une task peut être
    planifiée seule, hors de tout plan (ou, à tort, à la fois seule et dans un plan : risque de double lancement).
    """
    from django.conf import settings
    from django.urls import reverse

    p = perimetre_de(request)
    ctx = {"rubrique": "orchestration", "onglet": "horaires"}
    c = p.collecte
    if not c:
        return render(request, "orchestration/horaires.html", ctx)
    plans = c.plans.prefetch_related("etapes__lignes")
    tasks = c.tasks.select_related("artefact").exclude(horaires=[])
    if p.env:
        plans, tasks = plans.filter(environnement=p.env), tasks.filter(environnement=p.env)
    if p.projet:
        plans = plans.filter(etapes__lignes__task__projet=p.projet).distinct()
        tasks = tasks.filter(projet=p.projet)
    dans_un_plan = set(EtapeTask.objects.filter(etape__plan__collecte=c, task__isnull=False)
                       .values_list("task_id", flat=True))
    qs = p.qs

    objets, sans_heure = [], []
    for plan in plans:
        if not plan.horaires:
            sans_heure.append(plan)
            continue
        nb_e = len(plan.etapes.all())
        objets.append({"type": "plan", "nom": plan.nom, "env": plan.environnement, "workspace": plan.workspace,
                       "en_pause": plan.en_pause, "horaires": plan.horaires,
                       "lien": reverse("orchestration") + qs + f"#plan-{plan.id}",
                       "detail": f"{nb_e} étape{'s' if nb_e > 1 else ''} · {plan.nb_tasks} task{'s' if plan.nb_tasks > 1 else ''}",
                       "alerte": ""})
    for t in tasks:
        a = t.artefact
        objets.append({"type": "task", "nom": t.nom, "env": t.environnement, "workspace": t.workspace,
                       "en_pause": t.en_pause, "horaires": t.horaires,
                       "lien": (reverse("fiche_job", args=[a.job_cle]) + qs) if a and a.job_cle else "",
                       "detail": f"{(a.nom if a else t.artefact_nom) or '?'} · {t.version or '?'}",
                       "alerte": "aussi lancée par un plan" if t.id in dans_un_plan else ""})

    heures = [{"heure": h, "lancements": []} for h in range(24)]
    voies, fuseaux = [], set()
    for o in objets:
        jalons = []
        for x in o["horaires"]:
            hh, mm = int(x["heure"][:2]), int(x["heure"][3:5])
            j = {"voie": o, "heure": x["heure"], "minutes": hh * 60 + mm,
                 "pourcent": round(100 * (hh * 60 + mm) / 1440, 3),
                 "jours": x.get("frequence") or _jours_lisibles(x["jours"]),
                 "quotidien": len(x.get("jours") or []) == 7}
            jalons.append(j)
            heures[hh]["lancements"].append(j)
            fuseaux.add(x.get("fuseau") or "")
        if not jalons:
            continue
        jalons.sort(key=lambda j: j["minutes"])
        voies.append(dict(o, jalons=jalons, premiere=jalons[0]["minutes"],
                          heures=sorted({j["minutes"] // 60 for j in jalons})))
    voies.sort(key=lambda v: (v["premiere"], v["type"] != "plan", v["nom"]))
    for h in heures:
        h["lancements"].sort(key=lambda x: (x["heure"], x["voie"]["nom"]))
        h["nb"] = len(h["lancements"])
    maxi = max((h["nb"] for h in heures), default=0)
    for h in heures:
        h["pourcent"] = round(100 * h["nb"] / maxi) if maxi else 0

    fuseaux.discard("")
    fuseau = sorted(fuseaux)[0] if fuseaux else settings.TIME_ZONE
    actives = [h["heure"] for h in heures if h["nb"]]
    nb_plans = sum(1 for v in voies if v["type"] == "plan")

    ctx.update({
        "heures": heures, "voies": voies, "maxi": maxi, "fuseau": fuseau, "sans_heure": sans_heure,
        "nb_avec_heure": len(voies), "nb_plans_heure": nb_plans, "nb_tasks_heure": len(voies) - nb_plans,
        "nb_doubles": sum(1 for v in voies if v["alerte"]),
        "nb_lancements": sum(h["nb"] for h in heures),
        "plus_chargee": max(heures, key=lambda h: h["nb"]) if maxi else None,
        "plage": (actives[0], actives[-1]) if actives else None,
        "axe": [{"h": h, "pourcent": round(100 * h / 24, 3), "fort": h % 6 == 0} for h in range(25)],
        "prochaines_lues": c.plans.exclude(horaires=[]).exists() or c.tasks.exclude(horaires=[]).exists(),
    })
    return render(request, "orchestration/horaires.html", ctx)
