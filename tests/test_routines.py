"""Routines du projet appelées par un job (collecteurs/routines.py) : version retenue, découpage des méthodes,
appels dans les tMap et le Java. Données fictives. Lancer : python -m unittest discover -s tests
"""
import unittest

from collecteurs.contenu_job import analyser_item
from collecteurs.routines import appels, derniere_version, methodes

ROUTINE = '''package routines;

public class Outils {
    /**
     * Vrai si la chaîne est nulle ou vide. { une accolade dans le commentaire }
     */
    public static boolean estVide(String s) {
        if (s == null) { return true; }
        return s.trim().isEmpty() || s.equals("}");
    }

    // Surcharge pour les dates
    public static boolean estVide(java.util.Date d) {
        return d == null;
    }

    public static String marque(String code) throws Exception {
        return code == null ? "?" : code.substring(0, 2);
    }
}
'''

Q = "&quot;"
JOB = f'''<P xmlns:t="x">
<node componentName="tMap"><elementParameter name="UNIQUE_NAME" value="tMap_1"/>
  <nodeData><outputTables name="out"><mapperTableEntries name="A" expression="Outils.estVide(row1.A) ? null : row1.A"/>
  <mapperTableEntries name="B" expression="TalendDate.getCurrentDate()"/></outputTables></nodeData></node>
<node componentName="tJava"><elementParameter name="UNIQUE_NAME" value="tJava_1"/>
  <elementParameter name="CODE" value="// Outils.marque(x) en commentaire&#xA;String m = Outils.marque(context.c);&#xA;System.out.println({Q}Outils.estVide(){Q});"/></node>
<node componentName="tJava"><elementParameter name="UNIQUE_NAME" value="tJava_2"/><elementParameter name="ACTIVATE" value="false"/>
  <elementParameter name="CODE" value="Outils.autre();"/></node>
</P>'''.encode()


class TestRoutines(unittest.TestCase):
    def test_derniere_version(self):
        chemins = ["P/code/routines/Outils_0.1.item", "P/code/routines/A/Outils_0.10.item", "P/code/routines/Outils_0.9.item",
                   "P/code/routines/Outils_0.9.properties", "P/process/J_0.1.item"]
        self.assertEqual(derniere_version(chemins), {"Outils": "P/code/routines/A/Outils_0.10.item"})

    def test_methodes_avec_commentaire_et_surcharge(self):
        m = methodes(ROUTINE)
        self.assertEqual(sorted(m), ["estVide", "marque"])
        self.assertTrue(m["estVide"].startswith("    /**\n     * Vrai si la chaîne"))
        self.assertIn('s.equals("}");\n    }\n\n    // Surcharge pour les dates', m["estVide"])
        self.assertTrue(m["estVide"].endswith("return d == null;\n    }"))
        self.assertEqual(m["marque"].splitlines()[0], "    public static String marque(String code) throws Exception {")

    def test_appels_dans_le_job(self):
        c = analyser_item(JOB, routines={"Outils"})
        # Routine système (TalendDate), appel en commentaire, dans une chaîne ou dans un composant désactivé : ignorés.
        self.assertEqual(c["routines"], [{"routine": "Outils", "methode": "estVide", "composants": ["tMap_1"]},
                                         {"routine": "Outils", "methode": "marque", "composants": ["tJava_1"]}])

    def test_sans_routine_du_projet(self):
        self.assertEqual(appels([("tMap_1", ["Outils.estVide(x)"])], set()), [])


class TestCollecte(unittest.TestCase):
    def test_code_des_methodes_joint_au_job(self):
        from collecteurs.git import ajouter_contenu
        fichiers = {"P/process/J_0.1.item": JOB, "P/code/routines/Outils_0.1.item": b"class Outils {}",
                    "P/code/routines/Outils_0.2.item": ROUTINE.encode()}
        jobs = {"job:P:J": {"nom": "J", "chemin": "P/process/J_0.1.properties"}}
        ajouter_contenu(jobs, list(fichiers), lambda chemins: {c: fichiers[c] for c in chemins if c in fichiers},
                        barre=False)
        code = jobs["job:P:J"]["contenu"]["routines_code"]
        self.assertEqual(sorted(code), ["Outils.estVide", "Outils.marque"])
        self.assertIn("return code == null", code["Outils.marque"])   # version 0.2, la plus récente


if __name__ == "__main__":
    unittest.main()
