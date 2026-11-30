"""Tests du collecteur Git et du rapprochement artefact → job, sur un faux dépôt créé par le test.

Lancer : python -m unittest discover -s tests
"""
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from collecteurs.git import COMMANDES_LECTURE, DepotGit, ErreurGit, collecter_dossier, collecter_git  # noqa: E402
from collecteurs.rapprochement import rapprocher, version_job  # noqa: E402

ENV = dict(os.environ, GIT_AUTHOR_NAME="Dev", GIT_AUTHOR_EMAIL="dev@exemple.test",
           GIT_COMMITTER_NAME="Dev", GIT_COMMITTER_EMAIL="dev@exemple.test")


def properties(nom, version, supprime=False):
    etat = ' deleted="true"' if supprime else ""
    return (f'<?xml version="1.0" encoding="UTF-8"?>\n<xmi:XMI xmi:version="2.0" xmlns:xmi="http://www.omg.org/XMI" '
            f'xmlns:TalendProperties="http://www.talend.org/properties">\n'
            f'  <TalendProperties:Property xmi:id="p" id="i" label="{nom}" version="{version}"/>\n'
            f'  <TalendProperties:ItemState xmi:id="s" path=""{etat}/>\n</xmi:XMI>\n')


class FauxDepot:
    """Projet fictif VENTES_DWH dans un dépôt Git temporaire (le seul dépôt où l'on écrit : le nôtre)."""

    def __init__(self, dossier):
        self.d = Path(dossier)
        self.g("init", "-q", "-b", "main")
        (self.d / "VENTES_DWH").mkdir()
        (self.d / "VENTES_DWH" / "talend.project").write_text("<projet/>")

    def g(self, *args):
        return subprocess.run(["git", "-C", str(self.d), *args], check=True, capture_output=True, env=ENV).stdout.decode().strip()

    def job(self, dossier, nom, version, supprime=False, contenu="v"):
        base = self.d / "VENTES_DWH" / "process" / dossier if dossier else self.d / "VENTES_DWH" / "process"
        base.mkdir(parents=True, exist_ok=True)
        (base / f"{nom}_{version}.properties").write_text(properties(nom, version, supprime), encoding="utf-8")
        (base / f"{nom}_{version}.item").write_text(contenu, encoding="utf-8")

    def commit(self, message):
        self.g("add", "-A")
        self.g("commit", "-q", "-m", message)
        return self.g("rev-parse", "HEAD")


class TestCollecteurGit(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        d = FauxDepot(cls.tmp.name)
        d.job("ODS", "J_ODS_CLIENT", "0.1")
        d.job("DWH", "J_DWH_VENTES", "0.1")
        d.job("", "SEQ_NUIT", "0.1")
        d.job("OLD", "J_ANCIEN", "0.1", supprime=True)
        cls.c1 = d.commit("première version")
        # Branche de travail publiée dans TMC, jamais fusionnée dans main.
        d.g("checkout", "-q", "-b", "FEATURE")
        d.job("CRM", "J_CRM", "0.1")
        cls.c_feature = d.commit("job CRM")
        d.g("checkout", "-q", "main")
        # main évolue après la publication : J_DWH_VENTES passe en 0.2, J_ODS_CLIENT est modifié.
        d.job("DWH", "J_DWH_VENTES", "0.2")
        d.job("ODS", "J_ODS_CLIENT", "0.1", contenu="v2")
        cls.c2 = d.commit("évolutions")
        d.g("checkout", "-q", "FEATURE")  # la branche active ne doit pas compter
        cls.lecture = collecter_git(cls.tmp.name, "main", [cls.c1, cls.c_feature, "0" * 40])

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_jobs_de_la_branche_de_prod(self):
        cles = [j["cle"] for j in self.lecture["jobs"]]
        self.assertEqual(cles, ["job:VENTES_DWH:DWH/J_DWH_VENTES", "job:VENTES_DWH:ODS/J_ODS_CLIENT",
                                "job:VENTES_DWH:SEQ_NUIT"])  # J_ANCIEN est dans la corbeille, J_CRM hors main
        dwh = self.lecture["jobs"][0]
        self.assertEqual((dwh["version"], dwh["versions"]), ("0.2", ["0.1", "0.2"]))
        self.assertEqual(dwh["dernier_commit"], self.c2)
        self.assertEqual(self.lecture["jobs"][2]["dernier_commit"], self.c1)
        self.assertEqual(self.lecture["source"]["commit"], self.c2)

    def test_commits_cites(self):
        cm = self.lecture["commits"]
        self.assertFalse(cm["0" * 40]["trouve"])
        j1 = cm[self.c1]["jobs"]
        self.assertTrue(j1["job:VENTES_DWH:ODS/J_ODS_CLIENT"]["modifie_depuis"])
        self.assertTrue(j1["job:VENTES_DWH:DWH/J_DWH_VENTES"]["modifie_depuis"])
        self.assertFalse(j1["job:VENTES_DWH:SEQ_NUIT"]["modifie_depuis"])
        crm = cm[self.c_feature]["jobs"]["job:VENTES_DWH:CRM/J_CRM"]
        self.assertFalse(crm["dans_branche"])

    def test_lecture_seule(self):
        self.assertNotIn("checkout", COMMANDES_LECTURE)
        with self.assertRaises(ErreurGit):
            DepotGit(self.tmp.name).git("checkout", "main")
        self.assertEqual(FauxDepot.g(type("x", (), {"d": Path(self.tmp.name)})(), "branch", "--show-current"), "FEATURE")

    def test_branche_inconnue(self):
        with self.assertRaises(ErreurGit):
            collecter_git(self.tmp.name, "PROD")

    def test_rapprochement(self):
        def art(i, nom, version, commit="", projet="VENTES_DWH"):
            return {"id": i, "nom": nom, "derniere_version": version, "commit": commit, "projet": projet}
        artefacts = [
            art("a1", "J_ODS_CLIENT", "0.1.0.20261001", self.c1),       # par commit, modifié depuis
            art("a2", "SEQ_NUIT", "0.1.0.20261001", self.c1),           # par commit, identique
            art("a3", "J_CRM", "0.1.0.20261001", self.c_feature),       # par commit, hors main
            art("a4", "J_DWH_VENTES", "0.2.0.20261101", projet=""),     # sans lien Git : nom et version
            art("a5", "J_DWH_VENTES", "0.1.3.20261001", "0" * 40),      # commit absent : 0.1 existe encore dans Git
            art("a7", "J_DWH_VENTES", "0.5.0", ""),                     # version inconnue de Git : par nom
            art("a6", "J_INCONNU", "0.1.0", "0" * 40),                  # non relié
        ]
        r, bilan = rapprocher(artefacts, self.lecture)
        self.assertEqual((r["a1"]["methode"], r["a1"]["modifie_dans_git"]), ("commit", True))
        self.assertEqual((r["a2"]["job"], r["a2"]["modifie_dans_git"]), ("job:VENTES_DWH:SEQ_NUIT", False))
        self.assertEqual((r["a3"]["methode"], r["a3"]["dans_branche"]), ("commit", False))
        self.assertEqual((r["a4"]["methode"], r["a4"]["version_git"]), ("nom_version", "0.2"))
        self.assertEqual((r["a5"]["methode"], r["a5"]["version_git"]), ("nom_version", "0.2"))
        self.assertEqual(r["a7"]["methode"], "nom")
        self.assertEqual((r["a6"]["job"], r["a6"]["raison"]), ("", "commit absent du dépôt, et job absent de la branche"))
        self.assertEqual((bilan["relies"], bilan["taux"], bilan["modifies_dans_git"], bilan["hors_branche"]),
                         (6, 86, 1, 1))

    def test_version_job(self):
        self.assertEqual(version_job("0.1.0.20242504014250"), "0.1")
        self.assertEqual(version_job("1.12.3"), "1.12")

    def test_mode_dossier(self):
        with tempfile.TemporaryDirectory() as t:
            p = Path(t) / "VENTES_DWH" / "process" / "ODS"
            p.mkdir(parents=True)
            (p / "J_A_0.1.properties").write_text(properties("J_A", "0.1"), encoding="utf-8")
            (p / "J_A_0.3.properties").write_text(properties("J_A", "0.3"), encoding="utf-8")
            lec = collecter_dossier(t)
        self.assertEqual(lec["source"]["mode"], "dossier")
        self.assertEqual([(j["cle"], j["version"]) for j in lec["jobs"]], [("job:VENTES_DWH:ODS/J_A", "0.3")])


if __name__ == "__main__":
    unittest.main()
