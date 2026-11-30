from django.core.management.base import BaseCommand, CommandError

from orchestration.importeur import importer


class Command(BaseCommand):
    help = "Charge un dossier de collecte (orchestration.json et audit.json) dans la base du catalogue."

    def add_arguments(self, parser):
        parser.add_argument("dossier", help="Dossier de la collecte, par exemple exports/tmc/20261130-1843")

    def handle(self, *args, **options):
        try:
            c = importer(options["dossier"])
        except (FileNotFoundError, ValueError) as e:
            raise CommandError(str(e))
        self.stdout.write(self.style.SUCCESS(
            f"Collecte {c.plateforme} du {c.lu_le} importée : {c.artefacts.count()} artefacts, "
            f"{c.tasks.count()} tasks, {c.plans.count()} plans, {c.constats.count()} constats d'audit."))
