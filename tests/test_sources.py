"""Fichier de configuration des sources des jobs (collecteurs/sources.py), avec des données fictives."""

import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from collecteurs.sources import ErreurConfiguration, lire_configuration, lire_reglages  # noqa: E402

EXEMPLE = Path(__file__).resolve().parent.parent / "docs" / "exemples" / "sources.toml"


class TestConfiguration(unittest.TestCase):
    def ecrire(self, texte, clones=("dwh",), git=True):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        racine = Path(self.tmp.name)
        for c in clones:
            (racine / c / (".git" if git else "VENTES")).mkdir(parents=True)
        f = racine / "client.toml"
        f.write_text(texte, encoding="utf-8")
        return f

    def test_complet(self):
        f = self.ecrire('''
[[depots]]
nom = "dwh"
clone = "dwh"
reference = "main"
sous_projet = 1
dossiers_ignores = ["zOLD_JOB/"]

[[depots.complements]]
branche = "SALES"
dossiers = ["DIGITALL/OPENFLEX", "GUEST_SUITE"]
''')
        (d,) = lire_configuration(f)
        self.assertEqual(d["clone"], Path(self.tmp.name) / "dwh")  # chemin relatif au fichier
        self.assertEqual((d["reference"], d["sous_projet"], d["dossiers_ignores"], d["git"]), ("main", 1, ["zOLD_JOB"], True))
        self.assertEqual(d["complements"], [{"branche": "SALES", "dossiers": ["DIGITALL/OPENFLEX", "GUEST_SUITE"]}])

    def test_plusieurs_depots_et_valeurs_par_defaut(self):
        f = self.ecrire('[[depots]]\nclone = "a"\nreference = "main"\n[[depots]]\nclone = "b"\nreference = "master"\n',
                        clones=("a", "b"))
        a, b = lire_configuration(f)
        self.assertEqual((a["nom"], b["nom"], a["sous_projet"], a["complements"]), ("a", "b", 0, []))

    def test_erreurs_claires(self):
        cas = {
            "": "aucun dépôt",
            '[[depots]]\nreference = "main"\n': "clone",
            '[[depots]]\nclone = "dwh"\n': "branche de référence",
            '[[depots]]\nclone = "dwh"\nreference = "main"\nsous_projet = "1"\n': "sous_projet",
            '[[depots]]\nclone = "dwh"\nreference = "main"\n[[depots.complements]]\ndossiers = ["X"]\n': "branche",
            '[[depots]]\nnom = "x"\nclone = "dwh"\nreference = "main"\n[[depots]]\nnom = "x"\nclone = "dwh"\nreference = "main"\n': "déjà utilisé",
            "[[depots]\n": "illisible",
        }
        for texte, attendu in cas.items():
            with self.subTest(attendu=attendu), self.assertRaisesRegex(ErreurConfiguration, attendu):
                lire_configuration(self.ecrire(texte))

    def test_complement_sans_git(self):
        f = self.ecrire('[[depots]]\nclone = "dwh"\n[[depots.complements]]\nbranche = "X"\n', git=False)
        with self.assertRaisesRegex(ErreurConfiguration, "clone Git"):
            lire_configuration(f)

    def test_exemple_documente(self):
        # L'exemple fourni doit rester lisible (ses clones fictifs n'existent pas : mode dossier, sans complément).
        self.assertTrue(EXEMPLE.exists())
        with self.assertRaisesRegex(ErreurConfiguration, "clone Git"):
            lire_configuration(EXEMPLE)


if __name__ == "__main__":
    unittest.main()


class TestConventions(unittest.TestCase):
    """Section [conventions] : absente (None, convention déduite), motifs par défaut et par projet, liste vide."""
    def lire(self, texte):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        f = Path(d.name) / "client.toml"
        f.write_text(texte, encoding="utf-8")
        return lire_reglages(f)["conventions"]

    def test_absente(self):
        self.assertIsNone(self.lire('environnement_reference = "PROD"'))

    def test_defaut_et_projet(self):
        self.assertEqual(self.lire('[conventions]\njobs = ["J_*", "SEQ_*"]\n\n[conventions.projets.STOCK]\njobs = ["STG_*"]\n'),
                         {"jobs": ["J_*", "SEQ_*"], "projets": {"STOCK": ["STG_*"]}})

    def test_liste_vide_desactive(self):
        self.assertEqual(self.lire("[conventions]\njobs = []\n"), {"jobs": [], "projets": {}})

    def test_mauvais_format(self):
        with self.assertRaises(ErreurConfiguration):
            self.lire('[conventions]\njobs = "J_*"\n')

    def test_exemple_documente(self):
        self.assertIsNotNone(lire_reglages(EXEMPLE)["conventions"])
