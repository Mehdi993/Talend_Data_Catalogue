"""Tests de la lecture et de l'import d'un export de métadonnées de base (standard 1.0), sur des données fictives.

Lancer : python -m unittest discover -s tests
"""
import json
import tempfile
from pathlib import Path

from outils_django import preparer

preparer()

from django.core.management import call_command  # noqa: E402
from django.test import TestCase  # noqa: E402

from collecteurs.base import bilan, cle, lire, objets  # noqa: E402
from donnees.importeur import importer_base  # noqa: E402
from donnees.models import LectureBase, ObjetBase  # noqa: E402


def colonne(i, nom, type_logique="STRING", pk=False):
    return {"ordinal_position": i, "column_name": nom, "native_data_type": "nvarchar", "logical_data_type": type_logique,
            "is_nullable": not pk, "is_primary_key": pk, "is_foreign_key": False, "description": None}


def export_fictif(collation="French_CI_AS"):
    """Base fictive VENTES_REC : schéma ODS (1 table vide), DWH (1 table, 1 vue), AUDIT (1 procédure illisible)."""
    return {
        "metadata_version": "1.0", "extractor_version": "2.0", "database_engine": "SQL_SERVER",
        "database_version": "16.0", "database_edition": "Developer", "database_name": "VENTES_REC",
        "extraction_date_utc": "2026-12-01T10:00:00Z", "database_collation": collation,
        "has_database_view_definition": False,
        "requested_schemas": [{"schema_name": s, "is_visible": s != "DTM"} for s in ("AUDIT", "DTM", "DWH", "ODS")],
        "schemas": [
            {"schema_name": "ODS", "objects": [
                {"object_id": 1, "object_name": "Client_Brut", "object_type": "TABLE", "native_object_type": "USER_TABLE",
                 "estimated_row_count": 0, "source_code_status": "NOT_APPLICABLE", "description": None,
                 "columns": [colonne(1, "ID", "INTEGER", pk=True), colonne(2, "NOM")], "foreign_keys": None}]},
            {"schema_name": "DWH", "objects": [
                {"object_id": 2, "object_name": "DIM_CLIENT", "object_type": "TABLE", "estimated_row_count": 2500,
                 "description": "Clients actifs", "source_code_status": "NOT_APPLICABLE",
                 "columns": [colonne(1, "ID_CLIENT", "INTEGER", pk=True)],
                 "indexes": [{"index_name": "PK_DIM_CLIENT", "index_type": "CLUSTERED", "is_primary_key": True}]},
                {"object_id": 3, "object_name": "V_CLIENT", "object_type": "VIEW", "source_code_status": "AVAILABLE",
                 "sql_definition": "CREATE VIEW DWH.V_CLIENT AS SELECT * FROM DWH.DIM_CLIENT",
                 "columns": [colonne(1, "ID_CLIENT", "INTEGER")],
                 "dependencies": [{"referenced_schema": "DWH", "referenced_object": "DIM_CLIENT"}]}]},
            {"schema_name": "AUDIT", "objects": [
                {"object_id": 4, "object_name": "LOG_DEBUT", "object_type": "PROCEDURE",
                 "source_code_status": "UNAVAILABLE", "sql_definition": None}]},
        ],
    }


def ecrire(d):
    f = Path(tempfile.mkdtemp()) / "metadata.json"
    f.write_text(json.dumps(d), encoding="utf-8")
    return f


class LectureExport(TestCase):
    def test_cle_stable_independante_de_l_environnement(self):
        self.assertEqual(cle("TABLE", "VENTES", "ods", "Client_Brut"), "table:VENTES.ODS.CLIENT_BRUT")
        self.assertEqual(cle("VIEW", "VENTES", "DWH", "V_X"), "table:VENTES.DWH.V_X")
        self.assertEqual(cle("PROCEDURE", "VENTES", "AUDIT", "P", casse=True), "procedure:VENTES.AUDIT.P")

    def test_objets_et_bilan(self):
        d = export_fictif()
        liste = {o["nom"]: o for o in objets(d, "VENTES")}
        self.assertEqual(liste["Client_Brut"]["cle"], "table:VENTES.ODS.CLIENT_BRUT")
        self.assertEqual(liste["Client_Brut"]["nb_colonnes"], 2)
        self.assertNotIn("foreign_keys", liste["Client_Brut"]["details"])  # valeurs vides écartées
        self.assertEqual(liste["V_CLIENT"]["details"]["dependencies"][0]["referenced_object"], "DIM_CLIENT")
        self.assertNotIn("sql_definition", liste["V_CLIENT"]["details"])  # le code est rangé à part
        self.assertEqual((liste["DIM_CLIENT"]["nb_index"], liste["DIM_CLIENT"]["sans_index_cluster"]), (1, False))
        self.assertEqual((liste["Client_Brut"]["nb_index"], liste["Client_Brut"]["sans_index_cluster"]), (0, True))
        b = bilan(d, "VENTES")
        self.assertEqual(b["par_type"], {"TABLE": 2, "VIEW": 1, "PROCEDURE": 1})
        self.assertEqual((b["colonnes"], b["tables_vides"], b["sans_description"], b["code_indisponible"]), (4, 1, 2, 1))
        self.assertEqual(b["schemas_invisibles"], ["DTM"])

    def test_collation_sensible_a_la_casse(self):
        liste = {o["nom"]: o for o in objets(export_fictif("Latin1_General_CS_AS"), "VENTES")}
        self.assertEqual(liste["Client_Brut"]["cle"], "table:VENTES.ODS.Client_Brut")

    def test_fichier_non_conforme(self):
        for contenu, message in (("{pas du json", "JSON valide"), ('{"metadata_version": "2.0"}', "non prise en charge"),
                                 ('{"metadata_version": "1.0", "database_engine": "X", "database_name": "B"}',
                                  "schemas")):
            f = Path(tempfile.mkdtemp()) / "metadata.json"
            f.write_text(contenu, encoding="utf-8")
            with self.assertRaisesRegex(ValueError, message):
                lire(f)


class ImportBase(TestCase):
    def test_import_et_reimport(self):
        f = ecrire(export_fictif())
        lec, _ = importer_base(f, "VENTES")
        self.assertEqual((lec.base_logique, lec.base_physique, lec.droit_code), ("VENTES", "VENTES_REC", False))
        self.assertEqual(lec.objets.count(), 4)
        dim = ObjetBase.objects.get(cle="table:VENTES.DWH.DIM_CLIENT")
        self.assertEqual((dim.lignes, dim.description, dim.nb_colonnes), (2500, "Clients actifs", 1))
        importer_base(f, "VENTES")  # même export : remplacé, pas dupliqué
        self.assertEqual(LectureBase.objects.count(), 1)
        self.assertEqual(LectureBase.derniere("VENTES").objets.count(), 4)

    def test_commande(self):
        import io
        sortie = io.StringIO()
        call_command("importer_base", str(ecrire(export_fictif())), "--base-logique", "VENTES", stdout=sortie)
        self.assertIn("4 objets importés", sortie.getvalue())
        self.assertIn("Schémas demandés mais invisibles : DTM", sortie.getvalue())

    def test_fiche_d_une_vue(self):
        importer_base(ecrire(export_fictif()), "VENTES")
        r = self.client.get("/donnees/table:VENTES.DWH.V_CLIENT/")
        self.assertContains(r, "Code SQL de la vue")
        self.assertContains(r, "CREATE VIEW DWH.V_CLIENT")
        self.assertContains(r, 'href="/donnees/table:VENTES.DWH.DIM_CLIENT/"')  # table lue par la vue, cliquable
        self.assertEqual([l["o"].nom for l in self.client.get("/donnees/?signal=vues").context["lignes"]], ["V_CLIENT"])

    def test_table_mene_aux_vues_qui_l_utilisent(self):
        d = export_fictif()
        d["schemas"][1]["objects"][0]["referenced_by"] = [
            {"referencing_schema": "DWH", "referencing_object": "V_CLIENT", "referencing_object_type": "VIEW"}]
        importer_base(ecrire(d), "VENTES")
        r = self.client.get("/donnees/table:VENTES.DWH.DIM_CLIENT/")
        self.assertContains(r, "<h2>Qui l'utilise</h2>", html=False)
        self.assertContains(r, 'href="/donnees/table:VENTES.DWH.V_CLIENT/"')
