"""Contexte à l'exécution : valeurs du Studio, tContextLoad, chargement implicite (collecteurs/contexte_job.py) et
valeurs remplacées par les tasks TMC (jobs/contexte.py). Données fictives. Lancer : python -m unittest discover -s tests
"""
import json
import unittest
from types import SimpleNamespace

from collecteurs.contenu_job import analyser_item
from collecteurs.contexte_job import reglage_du_projet
from jobs.contexte import contexte_a_l_execution, fiabilite_a_l_execution

Q = "&quot;"
JOB = f'''<talendfile:ProcessType xmlns:talendfile="platform:/resource/org.talend.model/model/TalendFile.xsd" defaultContext="Default">
<context name="Default"><contextParameter name="Schema_ODS" value="ODS_DEV"/></context>
<context name="PROD">
  <contextParameter name="Schema_ODS" value="ODS" type="id_String"/>
  <contextParameter name="Dossier" value="F:/in/" type="id_String"/>
  <contextParameter name="Mot" value="secret!" type="id_Password"/>
  <contextParameter name="api_token" value="abc" type="id_String"/>
</context>
<parameters>
  <elementParameter name="IMPLICITCONTEXT_USE_PROJECT_SETTINGS" value="false"/>
  <elementParameter name="IMPLICIT_TCONTEXTLOAD" value="true"/>
  <elementParameter name="FROM_FILE_FLAG_IMPLICIT_CONTEXT" value="true"/>
  <elementParameter name="IMPLICIT_TCONTEXTLOAD_FILE" value="{Q}F:/conf/prod.csv{Q}"/>
</parameters>
<node componentName="tMSSqlOutput"><elementParameter name="UNIQUE_NAME" value="tDBOutput_1"/>
  <elementParameter name="TABLE" value="{Q}CLIENT{Q}"/><elementParameter name="DB_SCHEMA" value="context.Schema_ODS"/>
  <elementParameter name="DATA_ACTION" value="INSERT"/></node>
<node componentName="tFileInputDelimited"><elementParameter name="UNIQUE_NAME" value="tFileInputDelimited_1"/>
  <elementParameter name="FILENAME" value="{Q}F:/conf/context.csv{Q}"/></node>
<node componentName="tMap"><elementParameter name="UNIQUE_NAME" value="tMap_1"/></node>
<node componentName="tContextLoad"><elementParameter name="UNIQUE_NAME" value="tContextLoad_1"/></node>
<connection connectorName="FLOW" source="tFileInputDelimited_1" target="tMap_1" label="row1"/>
<connection connectorName="FLOW" source="tMap_1" target="tContextLoad_1" label="out1"/>
</talendfile:ProcessType>'''.encode()


class TestContexteDuJob(unittest.TestCase):
    def setUp(self):
        self.c = analyser_item(JOB)

    def test_valeurs_du_contexte_de_reference_secrets_masques(self):
        self.assertEqual(self.c["contexte_reference"], "PROD")
        self.assertEqual({v["nom"]: v["valeur"] for v in self.c["contexte"]},
                         {"Schema_ODS": "ODS", "Dossier": "F:/in/", "Mot": "***", "api_token": "***"})

    def test_chargements(self):
        self.assertEqual(self.c["chargement_implicite"], {"projet": False, "actif": True, "source": "fichier F:/conf/prod.csv"})
        self.assertEqual(self.c["chargements_contexte"],
                         [{"composant": "tContextLoad_1",
                           "source": "tFileInputDelimited_1 (tFileInputDelimited : F:/conf/context.csv)"}])

    def test_variables_qui_nomment_une_table(self):
        t = next(t for t in self.c["tables"] if t["table"] == "CLIENT")
        self.assertEqual((t["schema"], t["variables"]), ("ODS", ["Schema_ODS"]))

    def test_reglage_du_projet(self):
        reglage = {"elementParameters": [{"name": "IMPLICIT_TCONTEXTLOAD", "value": "true"},
                                         {"name": "FROM_DATABASE_FLAG_IMPLICIT_CONTEXT", "value": "true"},
                                         {"name": "DBTABLE_IMPLICIT_CONTEXT", "value": '"PARAM_CONTEXTE"'}]}
        self.assertEqual(reglage_du_projet(json.dumps(reglage)), {"actif": True, "source": "table PARAM_CONTEXTE"})
        self.assertIsNone(reglage_du_projet("pas du json"))


def task(nom, **parametres):
    return SimpleNamespace(nom=nom, environnement="PROD", parametres=parametres)


class TestContexteALExecution(unittest.TestCase):
    def setUp(self):
        self.c = analyser_item(JOB)

    def test_valeur_remplacee_par_la_task(self):
        r = contexte_a_l_execution(self.c, [task("T1", Schema_ODS="ODS_PROD", Dossier='"F:/in/"', Mot="***")])
        self.assertEqual([(x["nom"], x["studio"], x["executions"][0]["valeur"], x["tables"]) for x in r["remplacees"]],
                         [("Schema_ODS", "ODS", "ODS_PROD", ["CLIENT"])])
        self.assertEqual(r["identiques"], 2)   # Dossier (même valeur, aux guillemets près) et Mot (secret : jamais comparé)
        self.assertEqual(r["tables_touchees"], ["CLIENT"])
        self.assertEqual(len(r["chargements"]), 2)   # tContextLoad et chargement implicite

    def test_fiabilite_completee(self):
        r = contexte_a_l_execution(self.c, [task("T1", Schema_ODS="ODS_PROD")])
        f = fiabilite_a_l_execution({"niveau": "complet", "raisons": []}, r)
        self.assertEqual((f["niveau"], [x["code"] for x in f["raisons"]]), ("partiel", ["contexte_task", "contexte_charge"]))

    def test_sans_task_ni_chargement(self):
        c = {**self.c, "chargements_contexte": [], "chargement_implicite": {"projet": False, "actif": False, "source": ""}}
        r = contexte_a_l_execution(c, [])
        self.assertEqual((r["remplacees"], r["chargements"]), ([], []))
        self.assertEqual(fiabilite_a_l_execution({"niveau": "complet", "raisons": []}, r)["niveau"], "complet")


if __name__ == "__main__":
    unittest.main()
