"""Tests de D3 : tables lues et écrites par les requêtes SQL saisies dans les jobs (collecteurs/sql_job.py).

Requêtes fictives, résultat attendu écrit à la main. Lancer : python -m unittest discover -s tests
"""
import unittest

from collecteurs.sql_job import MARQUEUR, recomposer, tables_de_requete, tables_du_composant

VALEURS = {"Schema_ODS": "ODS", "Schema_DWH": "DWH"}


class Recomposition(unittest.TestCase):
    def test_litteraux_et_contexte(self):
        expr = '"SELECT * FROM " + context.Schema_ODS + ".CLIENT\\nWHERE A = \\"x\\""'
        self.assertEqual(recomposer(expr, VALEURS), ('SELECT * FROM ODS.CLIENT\nWHERE A = "x"', 0))

    def test_morceaux_inconnus(self):
        expr = '"DELETE FROM DWH.T WHERE D > \'" + TalendDate.formatDate("yyyy-MM-dd", (Date)globalMap.get("d")) + "\'"'
        sql, inconnus = recomposer(expr, VALEURS)
        self.assertEqual((sql, inconnus), (f"DELETE FROM DWH.T WHERE D > '{MARQUEUR}'", 1))
        self.assertEqual(recomposer("context.Absent", VALEURS), (MARQUEUR, 1))


class Analyse(unittest.TestCase):
    def test_lecture_avec_jointure_sous_requete_et_crochets(self):
        r = tables_de_requete("SELECT a FROM ODS.T1 t JOIN [DWH].[T2] d ON 1=1 WHERE x IN (SELECT y FROM T3)")
        self.assertEqual((r["ecrites"], r["lues"]), ([], [("ODS", "T1"), ("DWH", "T2"), ("", "T3")]))

    def test_ecritures(self):
        cas = {
            "INSERT INTO DWH.F (a) SELECT a FROM ODS.S": ([("DWH", "F", "INSERT")], [("ODS", "S")]),
            "UPDATE t SET a = 1 FROM DWH.T t JOIN ODS.U u ON u.id = t.id": ([("DWH", "T", "UPDATE")], [("ODS", "U")]),
            "MERGE DWH.T AS t USING ODS.S AS s ON t.id = s.id WHEN MATCHED THEN UPDATE SET a = 1;":
                ([("DWH", "T", "MERGE")], [("ODS", "S")]),
            "TRUNCATE TABLE ODS.X": ([("ODS", "X", "TRUNCATE")], []),
            "DELETE FROM DWH.D WHERE d < 1": ([("DWH", "D", "DELETE")], []),
        }
        for sql, (ecrites, lues) in cas.items():
            r = tables_de_requete(sql)
            self.assertEqual((r["ecrites"], r["lues"]), (ecrites, lues), sql)

    def test_sans_cte_ni_table_temporaire(self):
        r = tables_de_requete("WITH c AS (SELECT * FROM ODS.A) SELECT * INTO #tmp FROM c; "
                              "INSERT INTO DWH.Z SELECT * FROM #tmp")
        self.assertEqual((r["ecrites"], r["lues"]), ([("DWH", "Z", "INSERT")], [("ODS", "A")]))

    def test_procedure_et_erreur(self):
        self.assertEqual(tables_de_requete("EXEC AUDIT.LOG_DEBUT 1")["procedures"], ["AUDIT.LOG_DEBUT"])
        self.assertTrue(tables_de_requete("SELECT a FROM x WHERE (")["erreur"])
        # Instruction gardée en texte brut par sqlglot : signalée, pas devinée.
        self.assertIn("syntaxe non reconnue", tables_de_requete("ALTER INDEX ALL ON ODS.T REBUILD")["erreur"])


class Composant(unittest.TestCase):
    def test_entrees_de_tables(self):
        expr = '"INSERT INTO " + context.Schema_DWH + ".F SELECT * FROM " + ((String)globalMap.get("t"))'
        tables, bilan = tables_du_composant(expr, VALEURS, "tDBRow_1")
        self.assertEqual([(t["mode"], t["schema"], t["table"], t["confiance"]) for t in tables],
                         [("écrite", "DWH", "F", "déduit"), ("lue", "", "", "non résolu")])
        self.assertEqual((bilan["analysee"], bilan["inconnus"]), (True, 1))


if __name__ == "__main__":
    unittest.main()
