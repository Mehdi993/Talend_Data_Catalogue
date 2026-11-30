"""Constats complets et note d'un job : les règles lues dans le code (collecteurs/regles_job.py, calculées par le
collecteur Git) plus celles qui ont besoin d'autres sources : D01 (documentation du Studio) et R08 (version
déployée dans TMC contre Git). Mêmes définitions, même barème : la note est identique dans la liste et la fiche.
"""

from collecteurs.regles_job import constat, note, notes_par_categorie, trier


def constats_du_job(job, artefacts=()):
    c = list((job.contenu or {}).get("constats", []))
    if not (job.objectif or job.description):
        c.append(constat("D01"))
    ecarts = [a for a in artefacts if a.job_dans_branche is False or a.job_modifie_dans_git]
    if ecarts:
        c.append(constat("R08", [], "artefact " + ", ".join(sorted({f"{a.nom} ({a.environnement})" for a in ecarts}))))
    return trier(c)


def analyse_du_job(job, artefacts=()):
    c = constats_du_job(job, artefacts)
    return {"constats": c, **note(c), "categories": notes_par_categorie(c),
            "nb": {g: sum(1 for x in c if x["gravite"] == g) for g in ("erreur", "alerte", "info")}}
