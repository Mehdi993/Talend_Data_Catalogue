from collections import defaultdict

from django.shortcuts import render

from .perimetre import perimetre_de

MAX_PAR_GROUPE = 30


def accueil(request):
    """Vue d'ensemble : chiffres clés et signaux à regarder en priorité (« que dois-je regarder ? »)."""
    p = perimetre_de(request)
    ctx = {"rubrique": "accueil", "chiffres": None}
    c = p.collecte
    if c:
        filtre = {"environnement": p.env} if p.env else {}
        arts = c.artefacts.filter(**filtre)
        if p.projet:
            arts = arts.filter(projet=p.projet)
        n_arts = arts.count()
        ctx["chiffres"] = {"plans": c.plans.filter(**filtre).count(), "tasks": c.tasks.filter(**filtre).count(),
                           "artefacts": n_arts, "constats": c.constats.filter(**filtre).count(),
                           "relies": arts.exclude(job_cle="").count()}
        ctx["chiffres"]["taux"] = round(100 * ctx["chiffres"]["relies"] / n_arts) if n_arts else 0
        ctx["orch03"] = c.constats.filter(regle="ORCH-03", **filtre).count()
    if p.lecture_git:
        from jobs.views import _lignes  # import local : jobs dépend de noyau
        lignes = _lignes(p)
        tournent = [l for l in lignes if l["statut"] != "jamais"]
        moyenne = round(sum(l["analyse"]["score"] for l in tournent) / len(tournent)) if tournent else None

        def avec(regle, parmi):
            return sum(1 for l in parmi if any(x["regle"] == regle for x in l["analyse"]["constats"]))
        from collecteurs.regles_job import lettre
        ctx["jobs"] = {"total": len(lignes), "tournent": len(tournent), "jamais": len(lignes) - len(tournent),
                       "moyenne": moyenne, "lettre": lettre(moyenne) if moyenne is not None else "",
                       "S01": avec("S01", lignes), "R08": avec("R08", lignes), "P10": avec("P10", tournent),
                       "D01": avec("D01", tournent)}
    return render(request, "noyau/accueil.html", ctx)


def recherche(request):
    """Recherche dans tout le catalogue : jobs, tables, procédures stockées, plans, tasks, artefacts."""
    p = perimetre_de(request)
    q = request.GET.get("q", "").strip()
    ctx = {"rubrique": "", "recherche_q": q, "groupes": [], "total": 0}
    if len(q) < 2:
        return render(request, "noyau/recherche.html", ctx)
    t = q.lower()
    groupes = []
    if p.lecture_git:
        from jobs.views import _lignes  # import local : jobs dépend de noyau
        lignes = {l["job"].cle: l for l in _lignes(p)}
        jobs = [l["job"] for l in lignes.values()]
        trouves = [j for j in jobs if t in j.cle.lower() or t in (j.objectif + " " + j.description).lower()]
        # Les jobs qui tournent d'abord : c'est ce qu'on cherche le plus souvent.
        trouves.sort(key=lambda j: (lignes[j.cle]["statut"] == "jamais", j.nom.lower()))
        groupes.append({"nom": "Jobs", "cle": "jobs", "nb": len(trouves), "elements": [
            {"type": "job", "titre": j.nom, "sous_titre": j.dossier or "(racine)", "cle": j.cle,
             "lettre": lignes[j.cle]["analyse"]["lettre"], "tourne": lignes[j.cle]["statut"] != "jamais",
             "plans": lignes[j.cle]["plans"][:2]} for j in trouves[:MAX_PAR_GROUPE]]})
        # Tables : celles citées par les jobs (nom résolu, reliées à la base si possible), puis celles de la base.
        from donnees.models import LectureBase
        from donnees.usages import Usages
        usages, tables, procedures = Usages(), {}, defaultdict(list)
        for j in jobs:
            for x in usages.tables_du_job(j):
                schema = x["lien"]["schema"] or x.get("schema") or ""
                titre = f"{schema}.{x.get('table') or x['nom']}" if schema else (x.get("table") or x["nom"])
                if t not in titre.lower():
                    continue
                e = tables.setdefault(x["lien"]["cle"] or titre.upper(),
                                      {"titre": titre, "cle": x["lien"]["cle"], "écrite": [], "lue": [],
                                       "statut": x["lien"]["statut"] if usages.lecture else ""})
                if j not in e[x["mode"]]:
                    e[x["mode"]].append(j)
        base = LectureBase.derniere()
        if base:
            for o in base.objets.filter(type__in=("TABLE", "VIEW"), nom__icontains=q):
                tables.setdefault(o.cle, {"titre": f"{o.schema}.{o.nom}", "cle": o.cle, "écrite": [], "lue": [],
                                         "statut": "reliée"})
        for j in jobs:
            for x in usages.procedures_du_job(j):
                if t in x["nom"].lower() and j not in procedures[(x["nom"], x["lien"]["cle"])]:
                    procedures[(x["nom"], x["lien"]["cle"])].append(j)
        if base:  # procédures et fonctions de la base qu'aucun job n'appelle
            connues = {cle for _, cle in procedures}
            for o in base.objets.filter(type__in=("PROCEDURE", "FUNCTION"), nom__icontains=q):
                if o.cle not in connues:
                    procedures[(f"{o.schema}.{o.nom}", o.cle)] = []
        tables = sorted(tables.values(), key=lambda v: (not (v["écrite"] or v["lue"]), v["titre"].lower()))
        groupes.append({"nom": "Tables", "cle": "tables", "nb": len(tables), "elements": [
            {"type": "table", "titre": v["titre"], "cle": v["cle"], "statut": v["statut"], "ecrite": v["écrite"][:5], "lue": v["lue"][:5],
             "nb_jobs": len(set(v["écrite"]) | set(v["lue"]))} for v in tables[:MAX_PAR_GROUPE]]})
        groupes.append({"nom": "Procédures stockées", "cle": "procedures", "nb": len(procedures), "elements": [
            {"type": "procedure", "titre": nom, "cle": cle, "jobs": js[:5], "nb_jobs": len(js)}
            for (nom, cle), js in sorted(procedures.items())[:MAX_PAR_GROUPE]]})
    c = p.collecte
    if c:
        def perimetre_orch(qs):
            return qs.filter(environnement=p.env) if p.env else qs
        plans = perimetre_orch(c.plans.filter(nom__icontains=q))
        tasks = perimetre_orch(c.tasks.filter(nom__icontains=q))
        arts = perimetre_orch(c.artefacts.filter(nom__icontains=q))
        if p.projet:
            tasks, arts = tasks.filter(projet=p.projet), arts.filter(projet=p.projet)
        groupes.append({"nom": "Plans", "cle": "plans", "nb": plans.count(), "elements": [
            {"type": "plan", "titre": x.nom, "ancre": f"plan-{x.id}",
             "sous_titre": f"{x.environnement} · {x.declencheur or 'sans déclencheur'}"}
            for x in plans[:MAX_PAR_GROUPE]]})
        groupes.append({"nom": "Tasks", "cle": "tasks", "nb": tasks.count(), "elements": [
            {"type": "task", "titre": x.nom, "sous_titre": f"{x.environnement} · {x.declencheur or 'manuelle'}",
             "job_cle": x.artefact.job_cle if x.artefact else ""} for x in tasks.select_related("artefact")[:MAX_PAR_GROUPE]]})
        groupes.append({"nom": "Artefacts", "cle": "artefacts", "nb": arts.count(), "elements": [
            {"type": "artefact", "titre": x.nom, "sous_titre": f"{x.environnement} · version {x.derniere_version}",
             "job_cle": x.job_cle} for x in arts[:MAX_PAR_GROUPE]]})
    groupes = [g for g in groupes if g["nb"]]
    ctx.update({"groupes": groupes, "total": sum(g["nb"] for g in groupes), "max": MAX_PAR_GROUPE})
    return render(request, "noyau/recherche.html", ctx)


def a_venir(request, titre, rubrique):
    return render(request, "noyau/a_venir.html", {"rubrique": rubrique, "titre": titre})
