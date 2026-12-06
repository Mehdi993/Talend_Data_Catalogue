"""Le modèle commun d'orchestration, stocké dans la base du catalogue.

Une collecte importée = une photo datée de l'orchestration (TMC aujourd'hui, TAC demain).
Les écrans montrent la plus récente ; les anciennes servent plus tard à « Depuis la dernière lecture ».
Les clés stables (orch:<plateforme>:<environnement>:<type>:<id>) permettront de rattacher les
descriptions saisies, qui ne seront jamais écrasées par une collecte.
"""

from django.db import models

from collecteurs.rapprochement import METHODES, version_job

MOTEURS = {"REMOTE_ENGINE": "Remote Engine", "CLOUD": "Cloud Engine", "REMOTE_ENGINE_CLUSTER": "Cluster de Remote Engines"}


class Collecte(models.Model):
    dossier = models.CharField(max_length=255, help_text="Dossier exports/<plateforme>/<date> importé")
    plateforme = models.CharField(max_length=10)  # TMC ou TAC
    region = models.CharField(max_length=20, blank=True)
    lu_le = models.CharField(max_length=40, help_text="Date de lecture dans TMC ou TAC (ISO 8601)")
    importe_le = models.DateTimeField(auto_now_add=True)
    # Lecture Git utilisée pour relier les artefacts aux jobs (phase C).
    lecture_git = models.ForeignKey("jobs.LectureGit", null=True, blank=True, on_delete=models.SET_NULL,
                                    related_name="collectes")

    class Meta:
        ordering = ["-lu_le", "-id"]

    def __str__(self):
        return f"{self.plateforme} lu le {self.lu_le}"

    @classmethod
    def derniere(cls):
        return cls.objects.first()


class Environnement(models.Model):
    collecte = models.ForeignKey(Collecte, on_delete=models.CASCADE, related_name="environnements")
    ext_id = models.CharField(max_length=100)
    nom = models.CharField(max_length=200)
    defaut = models.BooleanField(default=False)

    class Meta:
        ordering = ["nom"]


class Artefact(models.Model):
    collecte = models.ForeignKey(Collecte, on_delete=models.CASCADE, related_name="artefacts")
    cle = models.CharField(max_length=255, db_index=True)
    ext_id = models.CharField(max_length=100)
    nom = models.CharField(max_length=255)
    type = models.CharField(max_length=50, blank=True)
    environnement = models.CharField(max_length=200, blank=True)
    workspace = models.CharField(max_length=200, blank=True)
    versions = models.JSONField(default=list)
    derniere_version = models.CharField(max_length=50, blank=True)
    publie_le = models.CharField(max_length=40, blank=True)
    publie_par = models.CharField(max_length=200, blank=True)
    projet = models.CharField(max_length=200, blank=True)
    branche = models.CharField(max_length=200, blank=True)
    commit = models.CharField(max_length=100, blank=True)
    commit_auteur = models.CharField(max_length=200, blank=True)
    commit_date = models.CharField(max_length=40, blank=True)
    # Lien vers le job dans Git, clé job:<projet>:<dossier>/<nom> (collecteurs/rapprochement.py).
    job_cle = models.CharField(max_length=255, blank=True)
    job_methode = models.CharField(max_length=20, blank=True)  # commit, nom_version, nom
    job_version_git = models.CharField(max_length=50, blank=True, help_text="Version du job dans la branche de PROD")
    job_modifie_dans_git = models.BooleanField(null=True, help_text="Job modifié dans la branche de PROD depuis le commit publié")
    job_dans_branche = models.BooleanField(null=True, help_text="Faux : job publié depuis une autre branche, absent de la PROD")
    job_raison = models.CharField(max_length=255, blank=True, help_text="Pourquoi l'artefact n'est pas relié")

    class Meta:
        ordering = ["nom"]

    @property
    def job_nom_court(self):
        """job:VENTES_DWH:ODS/J_X → ODS/J_X"""
        return self.job_cle.split(":", 2)[-1] if self.job_cle else ""

    @property
    def job_methode_lisible(self):
        return METHODES.get(self.job_methode, "")


class Task(models.Model):
    collecte = models.ForeignKey(Collecte, on_delete=models.CASCADE, related_name="tasks")
    cle = models.CharField(max_length=255, db_index=True)
    ext_id = models.CharField(max_length=100)
    nom = models.CharField(max_length=255)
    environnement = models.CharField(max_length=200, blank=True)
    workspace = models.CharField(max_length=200, blank=True)
    artefact = models.ForeignKey(Artefact, null=True, blank=True, on_delete=models.SET_NULL, related_name="tasks")
    artefact_nom = models.CharField(max_length=255, blank=True)
    version = models.CharField(max_length=50, blank=True)
    derniere_version = models.CharField(max_length=50, blank=True)
    en_retard = models.BooleanField(default=False, help_text="Version plus ancienne que la dernière publiée dans TMC (pas Git)")
    projet = models.CharField(max_length=200, blank=True)
    moteur = models.CharField(max_length=50, blank=True)
    declencheur = models.CharField(max_length=255, blank=True)
    declencheur_type = models.CharField(max_length=30, blank=True)
    en_pause = models.BooleanField(default=False)
    # Heures de lancement de la planification propre de la task (même forme que Plan.horaires).
    horaires = models.JSONField(default=list, blank=True)
    # Valeurs données par la task aux variables de contexte du job : {nom: valeur}, secrets masqués (« *** »).
    parametres = models.JSONField(default=dict, blank=True)

    class Meta:
        ordering = ["nom"]

    @property
    def planifiee(self):
        """Vrai si la task a sa propre planification (ni manuelle, ni absente)."""
        return self.declencheur_type not in ("", "MANUAL")

    @property
    def version_git_differente(self):
        """Version du job dans la branche de PROD si elle diffère de la version déployée par la task."""
        a = self.artefact
        if a and a.job_version_git and version_job(self.version) != a.job_version_git:
            return a.job_version_git
        return ""

    @property
    def moteur_lisible(self):
        return MOTEURS.get(self.moteur, self.moteur)


class Plan(models.Model):
    collecte = models.ForeignKey(Collecte, on_delete=models.CASCADE, related_name="plans")
    cle = models.CharField(max_length=255, db_index=True)
    ext_id = models.CharField(max_length=100)
    nom = models.CharField(max_length=255)
    environnement = models.CharField(max_length=200, blank=True)
    workspace = models.CharField(max_length=200, blank=True)
    description = models.TextField(blank=True)
    declencheur = models.CharField(max_length=255, blank=True)
    declencheur_type = models.CharField(max_length=30, blank=True)
    en_pause = models.BooleanField(default=False)
    # Heures de lancement prévues, déduites des prochaines exécutions lues dans TMC :
    # [{"heure": "08:00", "jours": [0, 1, 2, 3, 4]}] (0 = lundi). Vide si TMC ne les donne pas.
    horaires = models.JSONField(default=list, blank=True)

    class Meta:
        ordering = ["nom"]

    @property
    def nb_tasks(self):
        return sum(len(e.lignes.all()) for e in self.etapes.all())


class Etape(models.Model):
    plan = models.ForeignKey(Plan, on_delete=models.CASCADE, related_name="etapes")
    ordre = models.PositiveIntegerField()
    nom = models.CharField(max_length=255)
    mode = models.CharField(max_length=20)  # « parallèle » ou « seule »
    condition = models.CharField(max_length=255, blank=True)
    en_cas_echec = models.JSONField(default=list)

    class Meta:
        ordering = ["plan", "ordre"]


class EtapeTask(models.Model):
    """Une task lancée par une étape de plan. Les noms sont gardés si la task n'a pas été lue."""
    etape = models.ForeignKey(Etape, on_delete=models.CASCADE, related_name="lignes")
    ordre = models.PositiveIntegerField()
    task = models.ForeignKey(Task, null=True, blank=True, on_delete=models.SET_NULL, related_name="etapes")
    task_nom = models.CharField(max_length=255, blank=True)
    artefact_nom = models.CharField(max_length=255, blank=True)
    version = models.CharField(max_length=50, blank=True)

    class Meta:
        ordering = ["etape", "ordre"]


class Constat(models.Model):
    """Constat de l'audit de l'orchestration (règles ORCH-01 à ORCH-11, audit_tmc.py)."""
    GRAVITES = ("erreur", "alerte", "info")

    collecte = models.ForeignKey(Collecte, on_delete=models.CASCADE, related_name="constats")
    regle = models.CharField(max_length=20)
    gravite = models.CharField(max_length=10)
    constat = models.CharField(max_length=255)
    recommandation = models.TextField(blank=True)
    type = models.CharField(max_length=20)  # artefact, task, plan
    nom = models.CharField(max_length=255, blank=True)
    ext_id = models.CharField(max_length=100, blank=True)
    objet_cle = models.CharField(max_length=255, blank=True)
    environnement = models.CharField(max_length=200, blank=True)
    workspace = models.CharField(max_length=200, blank=True)
    detail = models.TextField(blank=True)

    class Meta:
        ordering = ["regle", "environnement", "nom"]
