"""Usages des tables par les jobs : rapprochement des tables citées (jobs.contenu) avec la dernière lecture de la base.

Calculé à l'affichage (quelques millisecondes), donc toujours à jour après un import Git ou un import de base.
"""

from collections import Counter

from collecteurs.base import sensible_a_la_casse
from collecteurs.rapprochement_tables import indexer, job_hors_perimetre, relier_table

from .models import LectureBase


class Usages:
    def __init__(self, lecture=None):
        self.lecture = lecture or LectureBase.derniere()
        self.ignores = self.lecture.schemas_ignores if self.lecture else []
        objets = (self.lecture.objets.filter(type__in=("TABLE", "VIEW")).values("cle", "schema", "nom")
                  if self.lecture else [])
        casse = sensible_a_la_casse({"database_collation": self.lecture.collation}) if self.lecture else False
        self.index = indexer(objets, casse)

    def tables_du_job(self, job):
        """Les tables citées par le job, chacune complétée de son rapprochement (statut, cle, confiance)."""
        return [{**t, "lien": relier_table(t, self.index, self.ignores)} for t in (job.contenu or {}).get("tables", [])]

    def masque(self, job):
        return bool(self.lecture) and job_hors_perimetre([t["lien"]["statut"] for t in self.tables_du_job(job)])


def bilan_usages():
    from jobs.models import LectureGit
    lec = LectureGit.derniere()
    if not lec:
        return None
    u = Usages()
    statuts, masques = Counter(), 0
    for j in lec.jobs.all():
        tables = u.tables_du_job(j)
        vues = {}
        for t in tables:  # une table par job, même citée par plusieurs composants
            vues.setdefault((t["schema"], t["table"], t["nom"]), t["lien"]["statut"])
        statuts.update(vues.values())
        masques += job_hors_perimetre([t["lien"]["statut"] for t in tables])
    return {"total": sum(statuts.values()), "par_statut": dict(statuts.most_common()), "jobs_masques": masques}
