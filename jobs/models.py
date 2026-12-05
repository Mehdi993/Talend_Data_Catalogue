"""Les jobs Talend lus dans Git (collecte_git.py), stockés dans la base du catalogue.

Une lecture Git importée = une photo datée de la branche de PROD. Les écrans utilisent la plus récente.
La clé stable job:<projet>:<nom> rattache les descriptions saisies et la fiche job (le dossier n'y entre
que pour départager deux homonymes). Chaque job garde son origine : dépôt, branche, commit, motif.
"""

from pathlib import Path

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
    # Section [conventions] de la configuration du client ; None = non déclarée (convention déduite, règle B07).
    conventions = models.JSONField(null=True, default=None)

    class Meta:
        ordering = ["-lu_le", "-id"]

    @classmethod
    def derniere(cls):
        return cls.objects.first()

    @property
    def dossier_images(self):
        from django.conf import settings
        d = Path(self.dossier)
        return (d if d.is_absolute() else Path(settings.BASE_DIR) / d) / "images"


class Job(models.Model):
    lecture = models.ForeignKey(LectureGit, on_delete=models.CASCADE, related_name="jobs")
    cle = models.CharField(max_length=255, db_index=True)
    projet = models.CharField(max_length=200)
    dossier = models.CharField(max_length=255, blank=True)
    sous_projet = models.CharField(max_length=255, blank=True, help_text="Premiers dossiers sous process/ (réglage du client)")
    # {depot, branche, commit, motif} ; motif : référence, complément (autre branche) ou dossier (sans Git).
    origine = models.JSONField(default=dict)
    # Version qui tourne (collecteurs/publication.py) : artefact retenu, autres versions publiées, et, si elle diffère
    # de la branche de référence, la référence et les écarts. Vide pour un job non publié (ou publié sans commit).
    publication = models.JSONField(default=dict)
    homonyme = models.BooleanField(default=False, help_text="Même nom qu'un autre job du projet, dans un autre dossier")
    nom = models.CharField(max_length=255)
    version = models.CharField(max_length=50, blank=True)
    versions = models.JSONField(default=list)
    chemin = models.CharField(max_length=500, blank=True)
    dernier_commit = models.CharField(max_length=100, blank=True)
    dernier_commit_date = models.CharField(max_length=40, blank=True)
    dernier_commit_auteur = models.CharField(max_length=200, blank=True)
    id_talend = models.CharField(max_length=100, blank=True, help_text="Identifiant Talend (cité par les tRunJob)")
    objectif = models.TextField(blank=True, help_text="« Purpose » du .properties")
    description = models.TextField(blank=True)
    # Ce que le job appelle et touche (collecteurs/contenu_job.py) : composants, joblets, sous-jobs, procédures, tables.
    # Sans le déroulé ni le code Java (voir detail) : les listes lisent contenu pour tous les jobs.
    contenu = models.JSONField(default=dict)
    # Le lourd, lu seulement par la fiche du job : déroulé (80 % du volume) et code Java (jobs/importeur.py, separer).
    detail = models.JSONField(default=dict)
    # Images du .screenshot (job et tMap actifs) : [{nom, fichier, largeur, hauteur}], fichiers dans <lecture>/images/.
    images = models.JSONField(default=list)

    class Meta:
        ordering = ["projet", "dossier", "nom"]

    @property
    def nom_court(self):
        return f"{self.dossier}/{self.nom}" if self.dossier else self.nom


class HistoriqueGit(models.Model):
    """Résumé d'une collecte Git (jobs/historique.py) : la base ne garde qu'une lecture, l'historique garde ceci."""
    dossier = models.CharField(max_length=255, unique=True, help_text="Dossier exports/git/<date> de la collecte")
    lu_le = models.CharField(max_length=40)
    branche = models.CharField(max_length=200, blank=True)
    commit = models.CharField(max_length=100, blank=True)
    version_outil = models.CharField(max_length=40, blank=True, help_text="Commit de l'outil qui a fait la collecte")
    nb_jobs = models.IntegerField(default=0)
    moyenne = models.IntegerField(null=True)
    repartition = models.JSONField(default=dict)  # {lettre: nombre de jobs}
    jobs = models.JSONField(default=dict)         # {clé: [nom, version, commit, note, [règles]]}
    cree_le = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-lu_le", "-id"]

    @property
    def lettre(self):
        from collecteurs.regles_job import lettre
        return lettre(self.moyenne) if self.moyenne is not None else ""
