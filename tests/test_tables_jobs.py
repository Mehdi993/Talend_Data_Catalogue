"""Tests de D2 : schéma des tables citées par un job (contextes, connexions) et rapprochement avec la base.

Job et base fictifs. Lancer : python -m unittest discover -s tests
"""
import unittest

from collecteurs.contenu_job import analyser_item
from collecteurs.rapprochement_tables import indexer, job_hors_perimetre, relier_table

T = 'xmlns:talendfile="platform:/resource/org.talend.model/model/TalendFile.xsd"'


def noeud(type_, nom, **params):
    p = "".join(f'<elementParameter name="{k}" value="{v}"/>' for k, v in {"UNIQUE_NAME": nom, **params}.items())
    return f'<node componentName="{type_}">{p}</node>'


def item(*noeuds):
    q = "&quot;"
    contexte = lambda nom, ods: (f'<context name="{nom}">'
                                 f'<contextParameter name="Schema_ODS" value="{ods}"/>'
                                 f'<contextParameter name="Schema_DWH" value="DWH"/>'
                                 f'<contextParameter name="Schema_SAS" value="SAS"/></context>')
    return (f'<talendfile:ProcessType {T} defaultContext="Default">{contexte("Default", "ODS_DEV")}'
            f'{contexte("PROD", "ODS")}{"".join(noeuds)}</talendfile:ProcessType>').replace("~", q).encode()


JOB = item(
    noeud("tMSSqlConnection", "cnx_dwh", SCHEMA_DB="context.Schema_DWH"),
    # 1. Schéma lu dans la connexion utilisée.
    noeud("tMSSqlOutput", "out_dim", USE_EXISTING_CONNECTION="true", CONNECTION="cnx_dwh", DB_SCHEMA="~~",
          TABLE="~DIM_CLIENT~", DATA_ACTION="INSERT"),
    # 2. Schéma du composant, résolu avec le contexte PROD (pas le contexte par défaut).
    noeud("tMSSqlInput", "in_ods", USE_EXISTING_CONNECTION="false", DB_SCHEMA="context.Schema_ODS",
          TABLE="~[CLIENT_BRUT]~"),
    # 3. Schéma écrit dans le nom de la table, en dur.
    noeud("tMSSqlOutput", "out_sas", USE_EXISTING_CONNECTION="false", DB_SCHEMA="~~", TABLE="~SAS.EXPORT_X~"),
    # 4. Nom calculé à l'exécution.
    noeud("tMSSqlOutput", "out_dyn", DB_SCHEMA="~~", TABLE='~SF_~+((String)globalMap.get(~flux~))'),
    # 5. Connexion absente du job (connexion partagée).
    noeud("tMSSqlInput", "in_part", USE_EXISTING_CONNECTION="true", CONNECTION="cnx_ailleurs", TABLE="~T_REF~"),
    # 6. Aucun schéma nulle part : schéma par défaut de l'utilisateur.
    noeud("tMSSqlInput", "in_defaut", USE_EXISTING_CONNECTION="false", DB_SCHEMA="~~", TABLE="~PARAMETRE~"),
)


class SchemaDesTables(unittest.TestCase):
    def setUp(self):
        r = analyser_item(JOB)
        self.contexte = r["contexte_reference"]
        self.t = {x["composant"]: x for x in r["tables"]}

    def test_contexte_prod_retenu(self):
        self.assertEqual(self.contexte, "PROD")

    def test_resolution(self):
        attendu = {
            "out_dim": ("DWH", "DIM_CLIENT", "résolu", "connexion cnx_dwh"),
            "in_ods": ("ODS", "CLIENT_BRUT", "résolu", "composant"),
            "out_sas": ("SAS", "EXPORT_X", "certain", "nom de la table"),
            "out_dyn": ("", "", "non résolu", ""),
            "in_part": ("", "T_REF", "non résolu", "connexion cnx_ailleurs introuvable"),
            "in_defaut": ("", "PARAMETRE", "certain", "schéma par défaut (dbo ?)"),
        }
        for composant, (schema, table, confiance, origine) in attendu.items():
            t = self.t[composant]
            self.assertEqual((t["schema"], t["table"], t["confiance"], t["origine_schema"]),
                             (schema, table, confiance, origine), composant)
            self.assertFalse([k for k in t if k.startswith("_")], "champs de travail retirés")


class Rapprochement(unittest.TestCase):
    def setUp(self):
        objets = [{"cle": f"table:B.{s}.{n}", "schema": s, "nom": n} for s, n in
                  (("DWH", "DIM_CLIENT"), ("ODS", "CLIENT_BRUT"), ("ODS", "DOUBLE"), ("DWH", "DOUBLE"),
                   ("dbo", "PARAMETRE"), ("ODS", "UNIQUE_ODS"), ("SAS", "EXPORT_X"))]
        self.index = indexer(objets)

    def lien(self, schema, table, confiance="résolu"):
        return relier_table({"schema": schema, "table": table, "confiance": confiance}, self.index, ["sas", "ADM"])

    def test_statuts(self):
        self.assertEqual(self.lien("dwh", "dim_client")["cle"], "table:B.DWH.DIM_CLIENT")  # casse ignorée (CI)
        self.assertEqual(self.lien("ODS", "INCONNUE")["statut"], "absente de la base")
        self.assertEqual(self.lien("SAS", "EXPORT_X")["statut"], "ignorée")
        self.assertEqual(self.lien("ADM", "PAS_EXPORTEE")["statut"], "ignorée")
        self.assertEqual(self.lien("", "", "non résolu")["statut"], "non résolue")

    def test_schema_vide(self):
        self.assertEqual(self.lien("", "PARAMETRE", "certain")["cle"], "table:B.dbo.PARAMETRE")  # dbo d'abord
        l = self.lien("", "UNIQUE_ODS", "certain")
        self.assertEqual((l["statut"], l["confiance"]), ("reliée", "déduit"))
        self.assertEqual(self.lien("", "DOUBLE", "certain")["statut"], "ambiguë")
        self.assertEqual(self.lien("", "EXPORT_X", "certain")["statut"], "ignorée")

    def test_job_masque_seulement_s_il_ne_touche_que_des_schemas_exclus(self):
        self.assertTrue(job_hors_perimetre(["ignorée", "ignorée"]))
        self.assertFalse(job_hors_perimetre(["ignorée", "reliée"]))  # job mixte : gardé
        self.assertFalse(job_hors_perimetre([]))  # job sans table : gardé


if __name__ == "__main__":
    unittest.main()


def lien(source, cible, type_="FLOW"):
    return f'<connection connectorName="{type_}" source="{source}" target="{cible}"/>'


# Deux traitements indépendants dans un même job (cas réel signalé par Mehdi), un déclencheur entre les deux,
# une mémoire partagée tHashOutput → tHashInput, une requête INSERT … SELECT et un TRUNCATE.
JOB_FLUX = item(
    noeud("tMSSqlInput", "in_a", DB_SCHEMA="~ODS~", TABLE="~VENTES~"),
    noeud("tMap", "tMap_1"),
    noeud("tMSSqlOutput", "out_a", DB_SCHEMA="~DWH~", TABLE="~VENTES~", DATA_ACTION="INSERT"),
    noeud("tMSSqlInput", "in_b", DB_SCHEMA="~ODS~", TABLE="~STOCKS~"),
    noeud("tMSSqlOutput", "out_b", DB_SCHEMA="~DWH~", TABLE="~STOCKS~", DATA_ACTION="INSERT"),
    noeud("tMSSqlInput", "in_c", DB_SCHEMA="~ODS~", TABLE="~CLIENTS~"),
    noeud("tHashOutput", "tHashOutput_1"),
    noeud("tHashInput", "tHashInput_1", LINK_WITH="tHashOutput_1"),
    noeud("tMSSqlOutput", "out_c", DB_SCHEMA="~DWH~", TABLE="~CLIENTS~", DATA_ACTION="INSERT"),
    noeud("tMSSqlRow", "row_sql", QUERY="~INSERT INTO DWH.SYNTHESE SELECT * FROM DWH.VENTES; TRUNCATE TABLE DWH.TEMP~"),
    lien("in_a", "tMap_1"), lien("tMap_1", "out_a"),
    lien("in_b", "out_b"),
    lien("out_a", "in_b", "SUBJOB_OK"),                      # déclencheur : ne transmet pas de lignes
    lien("in_c", "tHashOutput_1"), lien("tHashInput_1", "out_c"),
)


class FluxDuJob(unittest.TestCase):
    def setUp(self):
        r = analyser_item(JOB_FLUX)
        self.assertTrue(r["flux"])
        self.ecrites = {(t["table"], t["composant"]): t for t in r["tables"] if t["mode"] == "écrite"}

    def test_traitements_independants(self):
        self.assertEqual(self.ecrites[("VENTES", "out_a")]["amont"], ["in_a", "tMap_1"])
        self.assertEqual(self.ecrites[("STOCKS", "out_b")]["amont"], ["in_b"])      # pas in_a : SUBJOB_OK ignoré

    def test_memoire_partagee(self):
        self.assertEqual(self.ecrites[("CLIENTS", "out_c")]["amont"], ["in_c", "tHashInput_1", "tHashOutput_1"])

    def test_instruction_sql(self):
        self.assertEqual(self.ecrites[("SYNTHESE", "row_sql")]["lues_instruction"], [["DWH", "VENTES"]])
        self.assertEqual(self.ecrites[("TEMP", "row_sql")]["lues_instruction"], [])


# Fichiers et API (collecteurs/ressources_job.py) : un dossier parcouru par tFileList, un export daté, une API,
# un appel d'authentification (ignoré) et une copie vers l'archive.
JOB_FICHIERS = item(
    noeud("tFileList", "tFileList_1", DIRECTORY="context.Schema_ODS+~/in~"),
    noeud("tFileInputDelimited", "in_csv", FILENAME='((String)globalMap.get(~tFileList_1_CURRENT_FILEPATH~))'),
    noeud("tMSSqlOutput", "out_ods", DB_SCHEMA="~ODS~", TABLE="~VENTES~", DATA_ACTION="INSERT"),
    noeud("tMSSqlInput", "in_dwh", DB_SCHEMA="~DWH~", TABLE="~FAIT~"),
    noeud("tFileOutputExcel", "out_xls", FILENAME=r'~D:\\export\\~+(String)globalMap.get(~date~)+~_ventes.xlsx~'),
    noeud("tRESTClient", "api_get", URL='~https://api.exemple.test/v2/vehicules?page=~+context.Schema_DWH', METHOD="GET"),
    noeud("tRESTClient", "api_jeton", URL='~https://login.exemple.test/oauth2/token~', METHOD="POST"),
    noeud("tMSSqlOutput", "out_veh", DB_SCHEMA="~ODS~", TABLE="~VEHICULES~", DATA_ACTION="INSERT"),
    noeud("tFileCopy", "copie", FILENAME='~D:/in/a.csv~', DESTINATION='~D:/archive~'),
    lien("in_csv", "out_ods"), lien("in_dwh", "out_xls"), lien("api_get", "out_veh"),
)


class FichiersEtApi(unittest.TestCase):
    def setUp(self):
        r = analyser_item(JOB_FICHIERS)
        self.res = {(x["composant"], x["mode"]): x for x in r["ressources"]}
        self.tables = {t["table"]: t for t in r["tables"] if t["mode"] == "écrite"}

    def test_chemins(self):
        self.assertEqual(self.res[("in_csv", "lue")]["motif"], "ODS/in/*")           # dossier et masque du tFileList
        self.assertEqual(self.res[("out_xls", "écrite")]["motif"], "D:/export/*_ventes.xlsx")
        self.assertEqual(self.res[("out_xls", "écrite")]["confiance"], "déduit")
        self.assertEqual(self.res[("out_xls", "écrite")]["format"], "Excel")
        self.assertEqual(self.res[("copie", "écrite")]["motif"], "D:/archive/a.csv")

    def test_api(self):
        self.assertEqual(self.res[("api_get", "lue")]["motif"], "https://api.exemple.test/v2/vehicules")
        self.assertNotIn(("api_jeton", "écrite"), self.res)                           # authentification ignorée
        from collecteurs.ressources_job import AUTHENTIFICATION
        self.assertTrue(AUTHENTIFICATION.search("https://identity-api.exemple.test/auth/providers/sign-in"))
        self.assertFalse(AUTHENTIFICATION.search("https://api.exemple.test/v2/authors"))

    def test_flux(self):
        self.assertEqual(self.tables["VENTES"]["amont"], ["in_csv"])                  # fichier → table
        self.assertEqual(self.tables["VEHICULES"]["amont"], ["api_get"])              # API → table
        self.assertEqual(self.res[("out_xls", "écrite")]["amont"], ["in_dwh"])        # table → fichier


class MotifDeChemin(unittest.TestCase):
    def test_motifs(self):
        from collecteurs.ressources_job import motif_chemin
        valeurs = {"dossier": r"\\serveur\partage" + "\\", "vide": ""}
        self.assertEqual(motif_chemin('context.dossier+"CROSS/"+(String)globalMap.get("d")+"_APV.csv"', valeurs),
                         ("//serveur/partage/CROSS/*_APV.csv", "déduit"))
        self.assertEqual(motif_chemin("context.url", {"url": "\"https://a.test/v1\""}), ("https://a.test/v1", "résolu"))
        self.assertEqual(motif_chemin('"F:/x.csv"', valeurs), ("F:/x.csv", "certain"))
        self.assertEqual(motif_chemin('context.inconnu+(String)globalMap.get("f")', valeurs), ("", "non résolu"))


class ContexteDeReference(unittest.TestCase):
    """Chez un autre client, le contexte de production peut s'appeler PRD : réglable (collecte_git.py --contexte)."""
    def test_nom_regle(self):
        job = JOB.replace(b'<context name="PROD">', b'<context name="PRD">')
        self.assertEqual(analyser_item(job)["contexte_reference"], "Default")          # PROD absent : défaut
        self.assertEqual(analyser_item(job, contextes_reference=("PROD", "PRD"))["contexte_reference"], "PRD")
