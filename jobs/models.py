"""Les jobs Talend lus dans Git (collecte_git.py), stockés dans la base du catalogue.

Une lecture Git importée = une photo datée de la branche de PROD. Les écrans utilisent la plus récente.
La clé stable job:<projet>:<dossier>/<nom> rattachera les descriptions saisies et la fiche job.
"""

from django.db import models


class LectureGit(models.Model):
    dossier = models.CharField(max_length=255, help_text="Dossier exports/git/<date> importé")
    mode = models.CharField(max_length=10)  # « git » (clone) ou « dossier » (sans historique)
    branche = models.CharField(max_length=200, blank=True)
    commit = models.CharField(max_length=100, blank=True)
    lu_le = models.CharField(max_length=40)
    importe_le = models.DateTimeField(auto_now_add=True)
    # Pour chaque commit cité par TMC : présent dans le clone ? quels jobs contenait-il ? (voir collecteurs/git.py)
    commits = models.JSONField(default=dict)

    class Meta:
        ordering = ["-lu_le", "-id"]

    @classmethod
    def derniere(cls):
        return cls.objects.first()


class Job(models.Model):
    lecture = models.ForeignKey(LectureGit, on_delete=models.CASCADE, related_name="jobs")
    cle = models.CharField(max_length=255, db_index=True)
    projet = models.CharField(max_length=200)
    dossier = models.CharField(max_length=255, blank=True)
    nom = models.CharField(max_length=255)
    version = models.CharField(max_length=50, blank=True)
    versions = models.JSONField(default=list)
    chemin = models.CharField(max_length=500, blank=True)
    dernier_commit = models.CharField(max_length=100, blank=True)
    dernier_commit_date = models.CharField(max_length=40, blank=True)
    dernier_commit_auteur = models.CharField(max_length=200, blank=True)

    class Meta:
        ordering = ["projet", "dossier", "nom"]

    @property
    def nom_court(self):
        return f"{self.dossier}/{self.nom}" if self.dossier else self.nom
