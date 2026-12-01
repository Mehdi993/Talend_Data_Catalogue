"""Les métadonnées de la base du client (export au standard 1.0, extracteurs/), stockées dans la base du catalogue.

Une lecture de base importée = une photo datée d'une base. Les écrans utilisent la plus récente de chaque base logique.
La clé stable table:<base logique>.<schéma>.<table> rattachera les descriptions saisies et la fiche table.
"""

from django.db import models


class LectureBase(models.Model):
    fichier = models.CharField(max_length=500, help_text="Fichier metadata.json importé")
    base_logique = models.CharField(max_length=128, help_text="Nom stable de la base, le même dans chaque environnement")
    base_physique = models.CharField(max_length=128)
    moteur = models.CharField(max_length=40)
    version_moteur = models.CharField(max_length=128, blank=True)
    edition = models.CharField(max_length=128, blank=True)
    collation = models.CharField(max_length=128, blank=True)
    extrait_le = models.CharField(max_length=40, blank=True)
    version_standard = models.CharField(max_length=20, blank=True)
    version_extracteur = models.CharField(max_length=20, blank=True)
    droit_code = models.BooleanField(null=True, help_text="Droit VIEW DEFINITION lors de l'extraction")
    schemas = models.JSONField(default=list, help_text="Schémas demandés et visibles")
    # Configuration du projet, pas de l'extracteur : schémas exclus de l'analyse (leurs tables sont ignorées).
    schemas_ignores = models.JSONField(default=list)
    # Schémas techniques (framework de logs…) : analysés, mais masqués par défaut dans le lineage.
    schemas_techniques = models.JSONField(default=list)
    importe_le = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-extrait_le", "-id"]

    MOTEURS = {"SQL_SERVER": "SQL Server", "ORACLE": "Oracle", "POSTGRESQL": "PostgreSQL", "MYSQL": "MySQL"}

    @property
    def moteur_affiche(self):
        return self.MOTEURS.get(self.moteur, self.moteur)

    @classmethod
    def derniere(cls, base_logique=None):
        qs = cls.objects.all()
        return (qs.filter(base_logique=base_logique) if base_logique else qs).first()


class ObjetBase(models.Model):
    """Table, vue, procédure, fonction, trigger, synonyme ou séquence."""
    lecture = models.ForeignKey(LectureBase, on_delete=models.CASCADE, related_name="objets")
    cle = models.CharField(max_length=400, db_index=True)
    schema = models.CharField(max_length=128)
    nom = models.CharField(max_length=128)
    type = models.CharField(max_length=20)  # TABLE, VIEW, PROCEDURE, FUNCTION, TRIGGER, SYNONYM, SEQUENCE
    type_natif = models.CharField(max_length=60, blank=True)
    description = models.TextField(blank=True, help_text="Commentaire technique de la base (MS_Description…)")
    lignes = models.BigIntegerField(null=True, help_text="Volumétrie estimée, lue dans le catalogue système")
    cree_le = models.CharField(max_length=40, blank=True)
    modifie_le = models.CharField(max_length=40, blank=True)
    code = models.TextField(blank=True)
    statut_code = models.CharField(max_length=20, blank=True)
    nb_colonnes = models.IntegerField(default=0)
    nb_index = models.IntegerField(default=0)
    sans_index_cluster = models.BooleanField(default=False, help_text="Table en tas : aucun index cluster")
    # Colonnes, index, clés, contraintes, paramètres, dépendances : tels que dans l'export.
    details = models.JSONField(default=dict)

    class Meta:
        ordering = ["schema", "nom"]
