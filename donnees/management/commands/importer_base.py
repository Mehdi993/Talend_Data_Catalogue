from django.core.management.base import BaseCommand, CommandError

from collecteurs.base import bilan
from donnees.importeur import importer_base

NOMS = {"TABLE": "tables", "VIEW": "vues", "PROCEDURE": "procédures", "FUNCTION": "fonctions",
        "TRIGGER": "triggers", "SYNONYM": "synonymes", "SEQUENCE": "séquences"}


class Command(BaseCommand):
    help = "Charge un export de métadonnées de base (metadata.json, standard 1.0) dans le catalogue."

    def add_arguments(self, parser):
        parser.add_argument("fichier", help="Fichier metadata.json produit par un extracteur (extracteurs/)")
        parser.add_argument("--base-logique", help="Nom stable de la base, le même dans chaque environnement "
                                                   "(par défaut : le nom physique lu dans l'export)")
        parser.add_argument("--ignorer-schemas", default="",
                            help="Schémas exclus de l'analyse pour ce projet, séparés par des virgules (ex. SAS,ADM) : "
                                 "leurs tables sont ignorées et les jobs qui ne touchent qu'elles sont masqués")

        parser.add_argument("--schemas-techniques", default="",
                            help="Schémas techniques, séparés par des virgules (ex. AUDIT pour un framework de logs) : "
                                 "analysés, mais masqués par défaut dans le lineage")

    def handle(self, *args, **options):
        try:
            ignores = [s.strip() for s in options["ignorer_schemas"].split(",") if s.strip()]
            techniques = [s.strip() for s in options["schemas_techniques"].split(",") if s.strip()]
            lec, d = importer_base(options["fichier"], options["base_logique"], ignores, techniques)
        except (FileNotFoundError, ValueError) as e:
            raise CommandError(str(e))
        b = bilan(d, lec.base_logique)
        types = ", ".join(f"{n} {NOMS.get(t, t)}" for t, n in sorted(b["par_type"].items(), key=lambda x: -x[1]))
        self.stdout.write(f"Base {lec.base_physique} ({lec.moteur} {lec.edition}), extraite le {lec.extrait_le}, "
                          f"importée sous le nom logique {lec.base_logique}.")
        self.stdout.write(f"Schémas : {', '.join(b['schemas'])}. Objets : {types}. Colonnes : {b['colonnes']}.")
        if b["schemas_invisibles"]:
            self.stdout.write(self.style.WARNING(f"Schémas demandés mais invisibles : {', '.join(b['schemas_invisibles'])}."))
        if lec.droit_code is False or b["code_indisponible"]:
            self.stdout.write(self.style.WARNING(
                f"Code illisible pour {b['code_indisponible']} objets (droit VIEW DEFINITION manquant ?)."))
        self.stdout.write(f"Tables vides : {b['tables_vides']}. Tables sans index : {b['tables_sans_index']}. Tables et vues sans description dans la base : "
                          f"{b['sans_description']}.")
        if lec.schemas_ignores:
            self.stdout.write(f"Schémas exclus de l'analyse pour ce projet : {', '.join(lec.schemas_ignores)}.")
        if lec.schemas_techniques:
            self.stdout.write(f"Schémas techniques, masqués par défaut dans le lineage : {', '.join(lec.schemas_techniques)}.")
        self.stdout.write(self.style.SUCCESS(f"{lec.objets.count()} objets importés."))
        from donnees.usages import bilan_usages
        b = bilan_usages()
        if b:
            self.stdout.write(f"Tables citées par les jobs de la dernière lecture Git : {b['total']} ; " +
                              ", ".join(f"{n} {s}" for s, n in b["par_statut"].items()) +
                              f". Jobs masqués (seulement des schémas exclus) : {b['jobs_masques']}.")
