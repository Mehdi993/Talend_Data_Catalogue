from pathlib import Path

from django.core.management.base import BaseCommand

from donnees.usages import Usages
from jobs.historique import cle_dossier, historiser_dossier
from jobs.models import HistoriqueGit


class Command(BaseCommand):
    help = ("Ajoute à l'historique les collectes Git déjà sur le disque (exports/git/<date>), sans les importer : "
            "la lecture affichée dans l'application ne change pas.")

    def add_arguments(self, parser):
        parser.add_argument("dossiers", nargs="*", help="Dossiers de collecte ; par défaut tous ceux de exports/git")
        parser.add_argument("--refaire", action="store_true", help="Recalculer aussi les collectes déjà dans l'historique")

    def handle(self, *args, **options):
        dossiers = [Path(d) for d in options["dossiers"]] or sorted(Path("exports/git").glob("*/"))
        connus = set(HistoriqueGit.objects.values_list("dossier", flat=True))
        a_faire = [d for d in dossiers if (d / "jobs.json").exists() and (options["refaire"] or cle_dossier(d) not in connus)]
        usages = Usages()
        for i, d in enumerate(a_faire, 1):
            h = historiser_dossier(d, usages)
            self.stdout.write(f"  [{i}/{len(a_faire)}] {d} : {h.nb_jobs} jobs, note moyenne {h.moyenne}")
        self.stdout.write(self.style.SUCCESS(f"{len(a_faire)} collecte(s) ajoutée(s) à l'historique."))
