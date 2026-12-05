"""Historique des collectes Git : un résumé par collecte, et ce qui a changé d'une collecte à l'autre.

La base ne garde qu'une lecture Git (jobs/importeur.py) ; chaque collecte reste sur le disque (exports/git/<date>).
Le résumé (HistoriqueGit) est petit : par job, sa version, son dernier commit, sa note et ses règles. Il est écrit à
chaque import, et la commande historiser_git le calcule pour les collectes déjà sur le disque. Lecture seule : la
restauration d'une ancienne collecte depuis l'écran est prévue en version 2 (ROADMAP.md).
"""

import json
from pathlib import Path
from types import SimpleNamespace

from collecteurs.regles_job import lettre

from .analyse import analyse_du_job
from .models import HistoriqueGit

LETTRES = "ABCDE"


def resumer(m, usages=None):
    """Résumé d'une lecture Git (le contenu de jobs.json) : chiffres et, par job, [nom, version, commit, note,
    règles]. Les règles calculées à l'affichage (D01, P02, D03…) sont comprises, comme dans l'application."""
    jobs, scores = {}, []
    for j in m.get("jobs", []):
        ns = SimpleNamespace(contenu=j.get("contenu") or {}, objectif=j.get("objectif") or "",
                             description=j.get("description") or "", publication=j.get("publication") or {})
        a = analyse_du_job(ns, (), usages)
        scores.append(a["score"])
        jobs[j["cle"]] = [j.get("nom") or "", j.get("version") or "", j.get("dernier_commit") or "", a["score"],
                          sorted({c["regle"] for c in a["constats"]})]
    moyenne = round(sum(scores) / len(scores)) if scores else None
    return {"nb_jobs": len(jobs), "moyenne": moyenne,
            "repartition": {x: sum(1 for s in scores if lettre(s) == x) for x in LETTRES}, "jobs": jobs}


def cle_dossier(dossier):
    """Le même dossier, qu'il soit donné en chemin absolu ou relatif : relatif au projet s'il y est."""
    from django.conf import settings
    d = Path(dossier).resolve()
    try:
        return str(d.relative_to(Path(settings.BASE_DIR).resolve()))
    except ValueError:
        return str(d)


def historiser(m, dossier, usages=None):
    """Enregistre (ou remplace) le résumé d'une collecte, identifiée par son dossier."""
    s = m.get("source") or {}
    r = resumer(m, usages)
    h, _ = HistoriqueGit.objects.update_or_create(dossier=cle_dossier(dossier), defaults={
        "lu_le": s.get("lu_le") or "", "branche": s.get("branche") or "", "commit": s.get("commit") or "",
        "version_outil": s.get("version_outil") or "", **r})
    return h


def historiser_dossier(dossier, usages=None):
    m = json.loads((Path(dossier) / "jobs.json").read_text(encoding="utf-8"))
    return historiser(m, dossier, usages)


def comparer(avant, apres, maximum=15):
    """Ce qui a changé entre deux résumés : jobs ajoutés, supprimés, modifiés (autre commit ou autre version),
    note moyenne, et par règle les jobs où elle apparaît ou disparaît."""
    a, b = avant.jobs, apres.jobs
    ajoutes = sorted(b[k][0] for k in b.keys() - a.keys())
    supprimes = sorted(a[k][0] for k in a.keys() - b.keys())
    communs = a.keys() & b.keys()
    modifies = sorted(b[k][0] for k in communs if (a[k][1], a[k][2]) != (b[k][1], b[k][2]))
    regles = {}
    for k in communs:
        for r in set(b[k][4]) - set(a[k][4]):
            regles.setdefault(r, {"apparus": [], "resolus": []})["apparus"].append(b[k][0])
        for r in set(a[k][4]) - set(b[k][4]):
            regles.setdefault(r, {"apparus": [], "resolus": []})["resolus"].append(b[k][0])
    mieux = sum(1 for k in communs if b[k][3] > a[k][3])
    moins = sum(1 for k in communs if b[k][3] < a[k][3])

    def liste(noms):
        return {"nb": len(noms), "noms": noms[:maximum], "reste": max(0, len(noms) - maximum)}
    return {"ajoutes": liste(ajoutes), "supprimes": liste(supprimes), "modifies": liste(modifies),
            "mieux": mieux, "moins": moins,
            "ecart": (apres.moyenne - avant.moyenne) if avant.moyenne is not None and apres.moyenne is not None else None,
            "meme_outil": bool(avant.version_outil) and avant.version_outil == apres.version_outil,
            "regles": sorted(({"regle": r, "apparus": liste(sorted(v["apparus"])), "resolus": liste(sorted(v["resolus"]))}
                              for r, v in regles.items()),
                             key=lambda x: (-(x["apparus"]["nb"] + x["resolus"]["nb"]), x["regle"]))}
