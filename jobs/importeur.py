"""Import d'une lecture Git (jobs.json) et rapprochement artefact → job dans la base du catalogue.

Le rapprochement lui-même est dans collecteurs/rapprochement.py (Python déterministe, testé seul).
Il est refait à chaque import d'une lecture Git et à chaque import d'une collecte TMC.

Une seule lecture Git dans la base : l'import remplace la précédente en entier (un job supprimé dans Git disparaît
aussi). L'historique reste sur le disque, un dossier exports/git/<date> par collecte : le réimporter revient à
cet état (DECISIONS.md, 05/12/2026).
"""

import json
from pathlib import Path

from django.db import connection, transaction

from collecteurs.rapprochement import rapprocher

from .analyse import constats_deroule
from .fiabilite import fiabilite_lineage
from .models import Job, LectureGit

# Parties du contenu lues seulement par la fiche du job : rangées dans Job.detail pour que les listes (qui lisent le
# contenu de tous les jobs) restent rapides. R10 et B09, qui lisent le déroulé, sont calculées ici une fois.
DETAIL = ("deroule", "java", "routines_code")


def separer(contenu):
    """(contenu léger, détail) d'un contenu de job tel que l'écrit le collecteur."""
    c = dict(contenu or {})
    c["fiabilite_lineage"] = fiabilite_lineage(c)   # lit le Java : avant de le ranger dans le détail
    detail = {k: c.pop(k) for k in DETAIL if k in c}
    c["constats_deroule"] = constats_deroule(detail.get("deroule"))
    return c, detail


def _t(v):
    return "" if v is None else str(v)


@transaction.atomic
def importer_git(dossier):
    dossier = Path(dossier)
    fichier = dossier / "jobs.json"
    if not fichier.exists():
        raise FileNotFoundError(f"Fichier introuvable : {fichier}")
    m = json.loads(fichier.read_text(encoding="utf-8"))
    s = m.get("source") or {}
    anciennes = list(LectureGit.objects.values_list("id", flat=True))
    lec = LectureGit.objects.create(dossier=str(dossier), mode=_t(s.get("mode")), branche=_t(s.get("branche")),
                                    commit=_t(s.get("commit")), lu_le=_t(s.get("lu_le")),
                                    commits=m.get("commits") or {}, conventions=s.get("conventions"))
    Job.objects.bulk_create(
        Job(lecture=lec, cle=j["cle"], projet=_t(j.get("projet")), dossier=_t(j.get("dossier")), nom=_t(j.get("nom")),
            sous_projet=_t(j.get("sous_projet")), origine=j.get("origine") or {}, publication=j.get("publication") or {}, homonyme=bool(j.get("homonyme")),
            version=_t(j.get("version")), versions=j.get("versions") or [], chemin=_t(j.get("chemin")),
            dernier_commit=_t(j.get("dernier_commit")), dernier_commit_date=_t(j.get("dernier_commit_date")),
            dernier_commit_auteur=_t(j.get("dernier_commit_auteur")), id_talend=_t(j.get("id_talend")),
            objectif=_t(j.get("objectif")), description=_t(j.get("description")),
            **dict(zip(("contenu", "detail"), separer(j.get("contenu")))),
            images=j.get("images") or [])
        for j in m.get("jobs", []))
    # Les lectures précédentes (et leurs jobs, par cascade) sont remplacées par celle-ci.
    LectureGit.objects.filter(id__in=anciennes).delete()
    lec.remplacees = len(anciennes)
    # Résumé de la collecte pour la page Historique (jobs/historique.py).
    from donnees.usages import Usages
    from .historique import historiser
    historiser(m, dossier, Usages())
    return lec


def compacter():
    """Rend au disque la place des lignes supprimées (SQLite ne le fait pas seul). Hors transaction."""
    if connection.vendor == "sqlite":
        with connection.cursor() as c:
            c.execute("VACUUM")


def lecture_en_dict(lec):
    return {"jobs": [{"cle": j.cle, "projet": j.projet, "nom": j.nom, "version": j.version, "versions": j.versions}
                     for j in lec.jobs.all()],
            "commits": lec.commits}


@transaction.atomic
def relier(collecte, lec=None):
    """Remplit le lien job des artefacts d'une collecte, depuis la lecture Git la plus récente. Renvoie le bilan."""
    lec = lec or LectureGit.derniere()
    if not collecte or not lec:
        return None
    artefacts = list(collecte.artefacts.all())
    resultats, bilan = rapprocher(
        [{"id": a.ext_id, "nom": a.nom, "projet": a.projet, "commit": a.commit,
          "derniere_version": a.derniere_version} for a in artefacts], lecture_en_dict(lec))
    for a in artefacts:
        r = resultats[a.ext_id]
        a.job_cle, a.job_methode, a.job_version_git = r["job"], r["methode"], r["version_git"]
        a.job_modifie_dans_git, a.job_dans_branche, a.job_raison = r["modifie_dans_git"], r["dans_branche"], r["raison"]
    collecte.artefacts.bulk_update(artefacts, ["job_cle", "job_methode", "job_version_git",
                                               "job_modifie_dans_git", "job_dans_branche", "job_raison"])
    collecte.lecture_git = lec
    collecte.save(update_fields=["lecture_git"])
    return bilan
