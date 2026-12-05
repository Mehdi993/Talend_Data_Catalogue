"""Tables au nom calculé à l'exécution (jobs modèles, schéma Dynamic) : expression en clair et tables possibles lues
dans le Java du job. Job fictif. Lancer : python -m unittest discover -s tests
"""
import unittest

from collecteurs.contenu_job import analyser_item
from collecteurs.nom_calcule import completer_motifs, deplier, sans_commentaires, valeurs_possibles, variables
from jobs.description import decrire

CHOIX = '''String fileName = ((String)globalMap.get("tFileList_1_CURRENT_FILE")) ;
String tableName = null ;
if (fileName.startsWith("VENTES")) { tableName = "T_VENTES"; }
else if (fileName.startsWith("STOCK")) { tableName = "T_STOCK"; }
globalMap.put("tableName", tableName);'''

PREFIXE = '''String pars[] = fileName.split("_");
//String tableName = "ANCIEN_" + fileName;
String tableName = "T_PIAZ_" + StringHandling.UPCASE(pars[2]);
globalMap.put("table", tableName) ;'''


class TestValeursPossibles(unittest.TestCase):
    def test_liste_exacte_des_if_else(self):
        vals, sources = valeurs_possibles('(String)globalMap.get("tableName")', {}, [("tJava_4", CHOIX)])
        self.assertEqual(vals, ["T_VENTES", "T_STOCK"])
        self.assertEqual(sources, ["tJava_4"])

    def test_prefixe_donne_un_motif_sans_lire_les_commentaires(self):
        vals, _ = valeurs_possibles('(String)globalMap.get("table")', {}, [("tJava_4", sans_commentaires(PREFIXE))])
        self.assertEqual(vals, ["T_PIAZ_*"])

    def test_litteral_et_contexte(self):
        self.assertEqual(valeurs_possibles('"SF_"+((String)globalMap.get("flux"))', {}, [])[0], ["SF_*"])
        self.assertEqual(valeurs_possibles('context.t + "_X"', {"t": "T"}, [])[0], ["T_X"])

    def test_rien_de_connu(self):
        self.assertEqual(valeurs_possibles('(String)globalMap.get("inconnu")', {}, [])[0], [])

    def test_expression_en_clair(self):
        self.assertEqual(variables('context.table + context.VPD_ID'), ["context.table", "context.VPD_ID"])
        self.assertEqual(variables('(String)globalMap.get("tableName")'), ["globalMap « tableName »"])


class TestMotifsEtDepliage(unittest.TestCase):
    def test_motif_complete_par_les_tables_du_job(self):
        tables = [{"nom": "x", "schema": "", "table": "", "candidats": ["ODS.T_PIAZ_*"]},
                  {"nom": "ODS.T_PIAZ_A", "schema": "ODS", "table": "T_PIAZ_A"},
                  {"nom": "ODS.AUTRE", "schema": "ODS", "table": "AUTRE"}]
        t = completer_motifs(tables)[0]
        self.assertEqual(t["candidats"], ["ODS.T_PIAZ_A"])
        self.assertEqual(t["motif"], "ODS.T_PIAZ_*")

    def test_deplier(self):
        t = {"nom": '(String)globalMap.get("t")', "mode": "écrite", "schema": "", "table": "",
             "confiance": "non résolu", "candidats": ["ODS.A", "ODS.B"]}
        d = deplier([t])
        self.assertEqual([(x["schema"], x["table"], x["possible"]) for x in d], [("ODS", "A", True), ("ODS", "B", True)])
        # Un motif sans table trouvée : l'entrée d'origine reste.
        self.assertEqual(len(deplier([{**t, "candidats": ["ODS.SF_*"]}])), 1)


def _xml(v):
    return v.replace("&", "&amp;").replace('"', "&quot;").replace("<", "&lt;").replace("\n", "&#10;")


def noeud(type_, nom, colonnes="", **params):
    p = "".join(f'<elementParameter name="{k}" value="{_xml(v)}"/>' for k, v in {"UNIQUE_NAME": nom, **params}.items())
    return f'<node componentName="{type_}">{p}{colonnes}</node>'


def lien(de, a, genre="FLOW"):
    return f'<connection connectorName="{genre}" source="{de}" target="{a}" label="{genre}"/>'


JOB = ('<talendfile:ProcessType xmlns:talendfile="platform:/resource/org.talend.model/model/TalendFile.xsd">'
       '<context name="PROD"/>'
       + noeud("tMSSqlConnection", "cnx", SCHEMA_DB='"ODS"')
       + noeud("tMSSqlRow", "vider", USE_EXISTING_CONNECTION="true", CONNECTION="cnx",
               QUERY='"TRUNCATE TABLE ODS.T_VENTES; TRUNCATE TABLE ODS.T_STOCK;"')
       + noeud("tJava", "tJava_4", CODE=CHOIX)
       + noeud("tFileInputDelimited", "tFileInputDelimited_2", '<metadata><column name="data" type="id_Dynamic"/></metadata>',
               FILENAME='((String)globalMap.get("tFileList_1_CURRENT_FILEPATH"))')
       + noeud("tMSSqlOutput", "charger", '<metadata><column name="data" type="id_Dynamic"/></metadata>',
               USE_EXISTING_CONNECTION="true", CONNECTION="cnx", TABLE='(String)globalMap.get("tableName")',
               DATA_ACTION="INSERT")
       + lien("tFileInputDelimited_2", "charger") + '</talendfile:ProcessType>').encode()


class TestJobModele(unittest.TestCase):
    def setUp(self):
        self.c = analyser_item(JOB)

    def test_table_calculee(self):
        t = next(x for x in self.c["tables"] if x.get("expression"))
        self.assertEqual(t["expression"], ["globalMap « tableName »"])
        self.assertEqual(t["candidats"], ["ODS.T_VENTES", "ODS.T_STOCK"])   # schéma de la connexion
        self.assertEqual(t["valeurs_par"], ["tJava_4"])
        self.assertEqual(self.c["schema_dynamique"], ["tFileInputDelimited_2", "charger"])

    def test_vue_d_ensemble_relie_l_etape_de_chargement(self):
        etapes = self.c["deroule"]["etapes"]
        possibles = [t["nom"] for e in etapes.values() for t in e["ecrites"] if t.get("possible")]
        self.assertEqual(possibles, ["ODS.T_VENTES", "ODS.T_STOCK"])

    def test_description(self):
        d = decrire(self.c)
        texte = lambda lignes: " ".join("".join(p if isinstance(p, str) else p["code"] for p in l) for l in lignes)
        self.assertIn("ODS.T_VENTES", texte(d["fait"]))
        self.assertIn("Schéma Dynamic (tFileInputDelimited_2)", texte(d["attention"]))
        self.assertIn("globalMap « tableName » : 2 valeurs possibles lues", texte(d["attention"]))


if __name__ == "__main__":
    unittest.main()
