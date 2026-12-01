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
