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
    """Journée type : une frise de 24 heures, une ligne par plan, un jalon à chaque heure de lancement."""
    from datetime import datetime
    from zoneinfo import ZoneInfo

    from django.conf import settings

    p = perimetre_de(request)
    ctx = {"rubrique": "orchestration", "onglet": "horaires"}
    c = p.collecte
    if not c:
        return render(request, "orchestration/horaires.html", ctx)
    plans = c.plans.prefetch_related("etapes__lignes")
    if p.env:
        plans = plans.filter(environnement=p.env)
    if p.projet:
        plans = plans.filter(etapes__lignes__task__projet=p.projet).distinct()

    heures = [{"heure": h, "lancements": []} for h in range(24)]
    voies, sans_heure, fuseaux = [], [], set()
    for plan in plans:
        if not plan.horaires:
            sans_heure.append(plan)
            continue
        jalons = []
        for x in plan.horaires:
            hh, mm = int(x["heure"][:2]), int(x["heure"][3:5])
            l = {"plan": plan, "heure": x["heure"], "minutes": hh * 60 + mm,
                 "pourcent": round(100 * (hh * 60 + mm) / 1440, 3),
                 "jours": x.get("frequence") or _jours_lisibles(x["jours"]),
                 "quotidien": len(x.get("jours") or []) == 7, "jours_num": x.get("jours") or []}
            jalons.append(l)
            heures[hh]["lancements"].append(l)
            fuseaux.add(x.get("fuseau") or "")
        jalons.sort(key=lambda j: j["minutes"])
        voies.append({"plan": plan, "jalons": jalons, "premiere": jalons[0]["minutes"],
                      "heures": sorted({j["minutes"] // 60 for j in jalons})})
    voies.sort(key=lambda v: (v["premiere"], v["plan"].nom))
    for h in heures:
        h["lancements"].sort(key=lambda x: (x["heure"], x["plan"].nom))
        h["nb"] = len(h["lancements"])
    maxi = max((h["nb"] for h in heures), default=0)
    for h in heures:
        h["pourcent"] = round(100 * h["nb"] / maxi) if maxi else 0

    fuseaux.discard("")
    fuseau = sorted(fuseaux)[0] if fuseaux else settings.TIME_ZONE
    maintenant = datetime.now(ZoneInfo(fuseau))
    m_now = maintenant.hour * 60 + maintenant.minute
    # Prochain lancement prévu : aujourd'hui après maintenant, sinon le premier de demain.
    tous = sorted((j for v in voies for j in v["jalons"] if not v["plan"].en_pause), key=lambda j: j["minutes"])
    aujourd_hui, demain = maintenant.weekday(), (maintenant.weekday() + 1) % 7
    prochain = next((j for j in tous if j["minutes"] > m_now and (not j["jours_num"] or aujourd_hui in j["jours_num"])), None)
    prochain_demain = prochain is None
    if prochain_demain:
        prochain = next((j for j in tous if not j["jours_num"] or demain in j["jours_num"]), None)
    actives = [h["heure"] for h in heures if h["nb"]]

    ctx.update({
        "heures": heures, "voies": voies, "maxi": maxi, "fuseau": fuseau, "sans_heure": sans_heure,
        "nb_avec_heure": len(voies), "nb_lancements": sum(h["nb"] for h in heures),
        "plus_chargee": max(heures, key=lambda h: h["nb"]) if maxi else None,
        "plage": (actives[0], actives[-1]) if actives else None,
        "prochain": prochain, "prochain_demain": prochain_demain,
        "maintenant": maintenant.strftime("%H:%M"), "maintenant_pourcent": round(100 * m_now / 1440, 3),
        "axe": [{"h": h, "pourcent": round(100 * h / 24, 3), "fort": h % 6 == 0} for h in range(25)],
        "prochaines_lues": c.plans.exclude(horaires=[]).exists(),
    })
    return render(request, "orchestration/horaires.html", ctx)
