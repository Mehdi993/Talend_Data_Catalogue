"""Fiabilité du lineage d'un job (jobs/fiabilite.py) : complet, partiel ou non fiable, avec les raisons.
Contenus de jobs fictifs. Lancer : python -m unittest discover -s tests
"""
import unittest

from jobs.fiabilite import fiabilite_du_job, fiabilite_lineage


def table(nom, mode="écrite", composant="tDBOutput_1", **x):
    schema, _, t = nom.rpartition(".")
    return {"nom": nom, "mode": mode, "composant": composant, "schema": schema, "table": t, "confiance": "certain", **x}


def codes(f):
    return [r["code"] for r in f["raisons"]]


class TestFiabiliteLineage(unittest.TestCase):
    def test_complet(self):
        f = fiabilite_lineage({"tables": [table("ODS.A", "lue", "tDBInput_1"), table("DWH.B")]})
        self.assertEqual((f["niveau"], f["raisons"]), ("complet", []))

    def test_partiel_sql_concatene_et_non_analyse(self):
        f = fiabilite_lineage({"tables": [table("DWH.B")],
                               "constats": [{"regle": "S02", "composants": ["tDBInput_2"]}],
                               "requetes_non_analysees": [{"composant": "tDBRow_1"}]})
        self.assertEqual(f["niveau"], "partiel")
        self.assertEqual(codes(f), ["concatene", "sql_non_analyse"])
        self.assertEqual(f["raisons"][0]["detail"], "tDBInput_2")

    def test_table_calculee_et_schema_inconnu(self):
        calc = {**table("x"), "schema": "", "table": "", "confiance": "non résolu", "candidats": ["ODS.A", "ODS.B"]}
        schema = {**table("T"), "schema": "", "confiance": "non résolu", "composant": "tDBOutput_2"}
        f = fiabilite_lineage({"tables": [calc, schema]})
        self.assertEqual((f["niveau"], codes(f)), ("partiel", ["schema", "calculee"]))

    def test_non_fiable_aucune_table_ecrite_identifiee(self):
        inconnue = {**table("x"), "nom": 'context.schema + "." + context.table', "schema": "", "table": "",
                    "confiance": "non résolu"}
        f = fiabilite_lineage({"tables": [table("ODS.A", "lue", "tDBInput_1"), inconnue]})
        self.assertEqual((f["niveau"], codes(f)), ("non fiable", ["ecrites"]))

    def test_non_fiable_sql_execute_depuis_le_java(self):
        java = [{"composant": "tJava_1", "parties": [{"code": 'Statement s = conn.createStatement();\n'
                                                                 's.executeUpdate("DELETE FROM T");'}]},
                {"composant": "tJava_2", "parties": [{"code": '// s.executeUpdate("x");\nSystem.out.println(1);'}]}]
        f = fiabilite_lineage({"tables": [table("DWH.B")], "java": java})
        self.assertEqual((f["niveau"], codes(f)), ("non fiable", ["java"]))
        self.assertEqual(f["raisons"][0]["detail"], "tJava_1")   # le code commenté ne compte pas

    def test_nom_lu_dans_une_requete_reste_connu(self):
        t = {**table("ODS.T"), "schema": "", "table": "", "confiance": "non résolu", "source": "requête"}
        f = fiabilite_lineage({"tables": [t]})
        self.assertEqual((f["niveau"], codes(f)), ("partiel", ["schema"]))

    def test_sous_job_dynamique(self):
        f = fiabilite_lineage({"sous_jobs": [{"composant": "tRunJob_1", "dynamique": True}]})
        self.assertEqual((f["niveau"], codes(f)), ("partiel", ["sous_job"]))

    def test_calculee_a_l_import_puis_relue(self):
        from outils_django import preparer
        preparer()
        from jobs.importeur import separer
        java = [{"composant": "tJava_1", "parties": [{"code": "st.executeQuery(sql);"}]}]
        leger, detail = separer({"tables": [], "java": java})
        self.assertNotIn("java", leger)
        self.assertEqual(fiabilite_du_job(leger)["niveau"], "non fiable")   # le Java n'est plus là, le calcul reste


if __name__ == "__main__":
    unittest.main()
