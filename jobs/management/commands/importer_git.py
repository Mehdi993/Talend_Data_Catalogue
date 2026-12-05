from django.core.management.base import BaseCommand, CommandError

from jobs.importeur import compacter, importer_git, relier
from orchestration.models import Collecte


class Command(BaseCommand):
    help = "Charge une lecture Git (jobs.json) et relie les artefacts de la dernière collecte TMC à leurs jobs."

    def add_arguments(self, parser):
        parser.add_argument("dossier", help="Dossier de la lecture Git, par exemple exports/git/20261130-1947")

    def handle(self, *args, **options):
        try:
            lec = importer_git(options["dossier"])
        except (FileNotFoundError, ValueError) as e:
            raise CommandError(str(e))
        self.stdout.write(f"Lecture Git du {lec.lu_le} importée : {lec.jobs.count()} jobs "
                          f"(branche {lec.branche or '?'}, mode {lec.mode}).")
        if lec.remplacees:
            compacter()
            self.stdout.write(f"{lec.remplacees} lecture(s) précédente(s) remplacée(s) ; base compactée. "
                              f"L'historique reste dans exports/git/.")
        bilan = relier(Collecte.derniere(), lec)
        if bilan:
            self.stdout.write(self.style.SUCCESS(
                f"{bilan['relies']} artefacts sur {bilan['artefacts']} reliés à un job ({bilan['taux']} %)."))
        else:
            self.stdout.write("Aucune collecte TMC importée : rien à relier pour l'instant.")
