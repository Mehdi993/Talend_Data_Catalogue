"""Tests de l'annotation du Java saisi dans les tJava, tJavaRow et tJavaFlex (code fictif).

Lancer : python -m unittest discover -s tests
"""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from collecteurs.contenu_job import analyser_item  # noqa: E402
from collecteurs.java_talend import annoter, sans_commentaires  # noqa: E402

TJAVAROW = '''// Normalisation du client
output_row.ID_CLIENT = input_row.ID;
output_row.EMAIL = StringHandling.DOWNCASE(input_row.EMAIL_CLIENT);
output_row.SEGMENT = Regles.segment(input_row.CA, context.seuil_vip);
output_row.SOURCE = "CRM";
globalMap.put("nb_clients", (Integer) globalMap.get("nb_clients") + 1);
context.derniere_date = TalendDate.getCurrentDate();
System.out.println("token : " + context.access_token);
/* ancien code
output_row.X = input_row.Y;
*/
try { traiter(); } catch (Exception e) {}
String sql = "SELECT * FROM DWH.CLIENT"; String fichier = "D:\\\\flux\\\\clients.csv"; // "http://pas.une.url"
'''


def par_ligne(notes):
    lignes = {}
    for n in notes:
        lignes.setdefault(n["ligne"], []).append((n["type"], n["detail"]))
    return lignes


class TestAnnotation(unittest.TestCase):
    def setUp(self):
        self.notes, self.resume = annoter(TJAVAROW, routines={"Regles"})
        self.l = par_ligne(self.notes)

    def test_affectations_lineage(self):
        self.assertIn(("affectation", "ID_CLIENT ← ID"), self.l[2])
        self.assertIn(("affectation", "EMAIL ← EMAIL_CLIENT"), self.l[3])
        self.assertIn(("affectation", "SOURCE ← valeur calculée"), self.l[5])
        self.assertEqual([a["sortie"] for a in self.resume["affectations"]], ["ID_CLIENT", "EMAIL", "SEGMENT", "SOURCE"])

    def test_routines_context_globalmap(self):
        self.assertIn(("routine", "routine système StringHandling.DOWNCASE"), self.l[3])
        self.assertIn(("routine", "routine du projet Regles.segment"), self.l[4])
        self.assertIn(("context", "lit context.seuil_vip"), self.l[4])
        self.assertIn(("context", "écrit context.derniere_date"), self.l[7])
        self.assertIn(("globalMap", 'écrit "nb_clients"'), self.l[6])
        self.assertIn(("globalMap", 'lit "nb_clients"'), self.l[6])
        self.assertEqual(self.resume["context_ecrits"], ["derniere_date"])
        self.assertEqual(self.resume["context_lus"], ["access_token", "seuil_vip"])

    def test_risques_et_valeurs_en_dur(self):
        self.assertIn(("risque", "secret affiché dans la console"), self.l[8])
        self.assertIn(("risque", "exception avalée (catch vide)"), self.l[12])
        self.assertIn(("sql", "requête SQL dans le Java"), self.l[13])
        self.assertTrue(any(t == "en_dur" and d.startswith("chemin en dur") for t, d in self.l[13]))
        self.assertIn(("personnel", "indice de donnée personnelle : email"), self.l[3])

    def test_commentaires_ignores(self):
        self.assertNotIn(1, self.l)
        self.assertFalse(any(n["ligne"] in (9, 10, 11) for n in self.notes))   # bloc /* */
        self.assertEqual(self.resume["lignes_commentees"], 4)
        self.assertFalse(any("URL" in d for t, d in self.l[13]))               # URL dans un commentaire
        self.assertEqual(sans_commentaires('a = "x // y"; // fin'), ['a = "x // y"; '])


class TestBlocsDansLeJob(unittest.TestCase):
    def test_tjavaflex_et_composant_desactive(self):
        xml = ('<P xmlns:t="x"><node componentName="tJavaFlex" componentVersion="0.101">'
               '<elementParameter name="UNIQUE_NAME" value="tJavaFlex_1"/>'
               '<elementParameter name="CODE_START" value="int n = 0;"/>'
               '<elementParameter name="CODE_MAIN" value="n++;&#xA;output_row.N = n;"/>'
               '<elementParameter name="CODE_END" value=""/>'
               '<elementParameter name="IMPORT" value="//import java.util.List;&#xA;import java.time.*;"/></node>'
               '<node componentName="tJava" componentVersion="0.101">'
               '<elementParameter name="UNIQUE_NAME" value="tJava_9"/><elementParameter name="ACTIVATE" value="false"/>'
               '<elementParameter name="CODE" value="System.exit(1);"/></node></P>').encode()
        c = analyser_item(xml)
        self.assertEqual(len(c["java"]), 1)                                      # tJava désactivé ignoré
        b = c["java"][0]
        self.assertEqual([p["partie"] for p in b["parties"]], ["début", "par ligne"])   # fin vide ignorée
        self.assertEqual(b["imports"], ["import java.time.*;"])
        self.assertEqual(b["parties"][1]["notes"][0]["type"], "affectation")


if __name__ == "__main__":
    unittest.main()
