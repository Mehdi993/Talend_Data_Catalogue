"""Tests du collecteur Git et du rapprochement artefact → job, sur un faux dépôt créé par le test.

Lancer : python -m unittest discover -s tests
"""
import base64
import os
import struct
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from collecteurs.git import COMMANDES_LECTURE, DepotGit, ErreurGit, collecter_dossier, collecter_git, regrouper  # noqa: E402
from collecteurs.rapprochement import rapprocher, version_job  # noqa: E402

def png(largeur, hauteur):
    """En-tête PNG fictif (signature + IHDR) : suffisant pour lire la taille."""
    entete = b"\x89PNG\r\n\x1a\n" + struct.pack(">I", 13) + b"IHDR" + struct.pack(">II", largeur, hauteur)
    return base64.b64encode(entete + b"\x08\x02\x00\x00\x00" + b"\x00" * 8).decode()


def screenshot(*entrees):
    lignes = "".join(f'<talendfile:ScreenshotsMap key="{k}" value="{v}"/>' for k, v in entrees)
    return ('<?xml version="1.0" encoding="UTF-8"?><xmi:XMI xmi:version="2.0" xmlns:xmi="http://www.omg.org/XMI" '
            'xmlns:talendfile="platform:/resource/org.talend.model/model/TalendFile.xsd">' + lignes + "</xmi:XMI>")


ENV = dict(os.environ, GIT_AUTHOR_NAME="Dev", GIT_AUTHOR_EMAIL="dev@exemple.test",
           GIT_COMMITTER_NAME="Dev", GIT_COMMITTER_EMAIL="dev@exemple.test")


def properties(nom, version, supprime=False):
    etat = ' deleted="true"' if supprime else ""
    return (f'<?xml version="1.0" encoding="UTF-8"?>\n<xmi:XMI xmi:version="2.0" xmlns:xmi="http://www.omg.org/XMI" '
            f'xmlns:TalendProperties="http://www.talend.org/properties">\n'
            f'  <TalendProperties:Property xmi:id="p" id="_id_{nom}" label="{nom}" version="{version}" '
            f'purpose="Objectif de {nom}"/>\n'
            f'  <TalendProperties:ItemState xmi:id="s" path=""{etat}/>\n</xmi:XMI>\n')


def noeud(type_, nom, actif=True, version="0.102", **params):
    p = "".join(f'<elementParameter field="TEXT" name="{k.replace("__", ":")}" value="{v}"/>' for k, v in params.items())
    return (f'<node componentName="{type_}" componentVersion="{version}">'
            f'<elementParameter field="TEXT" name="UNIQUE_NAME" value="{nom}"/>'
            f'<elementParameter field="CHECK" name="ACTIVATE" value="{"true" if actif else "false"}"/>{p}</node>')


def item(*noeuds):
    return ('<?xml version="1.0" encoding="UTF-8"?><talendfile:ProcessType xmlns:talendfile="platform:/resource/'
            'org.talend.model/model/TalendFile.xsd">' + "".join(noeuds) + "</talendfile:ProcessType>")


# Séquence fictive : une joblet maison, un sous-job (par identifiant), un sous-job d'un projet de référence,
# une procédure stockée, une requête, une table écrite et une table d'un composant désactivé ; une joblet d'un projet
# de référence (absente du dépôt) et un composant du nouveau framework (SalesforceInput, version « 1 », pas une joblet).
ITEM_SEQ = item(
    noeud("INIT_JOB", "INIT_JOB_1", version="0.1"),
    noeud("jlt_ref", "jlt_ref_1", version="0.2"),
    noeud("SalesforceInput", "SalesforceInput_1", version="1"),
    noeud("tRunJob", "tRunJob_1", PROCESS="J_ODS_CLIENT", PROCESS__PROCESS_TYPE_PROCESS="VENTES_DWH:_id_J_ODS_CLIENT"),
    noeud("tRunJob", "tRunJob_2", PROCESS="J_REF", PROCESS__PROCESS_TYPE_PROCESS="REFERENTIEL:_id_ailleurs"),
    noeud("tMSSqlSP", "tDBSP_1", SP_NAME="&quot;MAJ_LOGS&quot;"),
    noeud("tMSSqlInput", "tDBInput_1", TABLE="&quot;&quot;", QUERY="&quot;select * from ODS.CLIENT&quot;"),
    noeud("tMSSqlOutput", "tDBOutput_1", TABLE="&quot;DWH.DIM_CLIENT&quot;", DATA_ACTION="UPSERT"),
    noeud("tMSSqlOutput", "tDBOutput_2", actif=False, TABLE="&quot;DWH.ANCIENNE&quot;"),
    noeud("tJava", "tJava_1"), noeud("tLogRow", "tLogRow_1"))


class FauxDepot:
    """Projet fictif VENTES_DWH dans un dépôt Git temporaire (le seul dépôt où l'on écrit : le nôtre)."""

    def __init__(self, dossier):
        self.d = Path(dossier)
        self.g("init", "-q", "-b", "main")
        (self.d / "VENTES_DWH").mkdir()
        (self.d / "VENTES_DWH" / "talend.project").write_text("<projet/>")

    def g(self, *args):
        return subprocess.run(["git", "-C", str(self.d), *args], check=True, capture_output=True, env=ENV).stdout.decode().strip()

    def job(self, dossier, nom, version, supprime=False, contenu=None):
        base = self.d / "VENTES_DWH" / "process" / dossier if dossier else self.d / "VENTES_DWH" / "process"
        base.mkdir(parents=True, exist_ok=True)
        (base / f"{nom}_{version}.properties").write_text(properties(nom, version, supprime), encoding="utf-8")
        (base / f"{nom}_{version}.item").write_text(contenu or item(noeud("tJava", "tJava_1")), encoding="utf-8")

    def joblet(self, nom, contenu=None):
        base = self.d / "VENTES_DWH" / "joblets"
        base.mkdir(parents=True, exist_ok=True)
        (base / f"{nom}_0.1.properties").write_text(properties(nom, "0.1"), encoding="utf-8")
        if contenu:
            (base / f"{nom}_0.1.item").write_text(contenu, encoding="utf-8")

    def commit(self, message):
        self.g("add", "-A")
        self.g("commit", "-q", "-m", message)
        return self.g("rev-parse", "HEAD")


class TestJobletDeGestionDErreur(unittest.TestCase):
    """Une joblet qui contient un tLogCatcher actif est la gestion d'erreur des jobs qui l'utilisent : hors de la
    séquence des étapes. Une joblet au tLogCatcher désactivé reste une étape ordinaire."""
    def test_joblet_lue_dans_le_depot(self):
        with tempfile.TemporaryDirectory() as tmp:
            d = FauxDepot(tmp)
            d.joblet("jlt_erreurs", item(noeud("tLogCatcher", "tLogCatcher_1"), noeud("tMSSqlSP", "tDBSP_1")))
            d.joblet("jlt_inerte", item(noeud("tLogCatcher", "tLogCatcher_1", actif=False), noeud("tJava", "tJava_1")))
            d.job("DWH", "J_DWH", "0.1", contenu=item(noeud("tJava", "tJava_1"), noeud("jlt_erreurs", "jlt_erreurs_1", version="0.1"),
                                                      noeud("jlt_inerte", "jlt_inerte_1", version="0.1")))
            d.commit("joblets")
            (job,) = collecter_git(tmp, "main")["jobs"]
        c = job["contenu"]
        self.assertEqual(c["joblets_erreur"], ["jlt_erreurs"])
        d = c["deroule"]
        (ecoute,) = d["ecoute"]
        self.assertEqual(d["etapes"][ecoute[0]["etape"]]["resume"],
                         "joblet jlt_erreurs : se déclenche à toute erreur du job")
        self.assertNotIn(ecoute[0]["etape"], [i.get("etape") for i in d["sequence"]])
        self.assertIn("Joblet jlt_inerte", [d["etapes"][i["etape"]]["titre"] for i in d["sequence"]])


class TestCollecteurGit(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        d = FauxDepot(cls.tmp.name)
        d.job("ODS", "J_ODS_CLIENT", "0.1")
        d.job("DWH", "J_DWH_VENTES", "0.1")
        d.job("", "SEQ_NUIT", "0.1", contenu=ITEM_SEQ)
        d.joblet("INIT_JOB")
        d.job("OLD", "J_ANCIEN", "0.1", supprime=True)
        cls.c1 = d.commit("première version")
        # Branche de travail publiée dans TMC, jamais fusionnée dans main.
        d.g("checkout", "-q", "-b", "FEATURE")
        d.job("CRM", "J_CRM", "0.1")
        cls.c_feature = d.commit("job CRM")
        d.g("checkout", "-q", "main")
        # main évolue après la publication : J_DWH_VENTES passe en 0.2, J_ODS_CLIENT est modifié.
        d.job("DWH", "J_DWH_VENTES", "0.2")
        d.job("ODS", "J_ODS_CLIENT", "0.1", contenu=item(noeud("tJava", "tJava_1"), noeud("tMap", "tMap_1")))
        # Capture du Studio : le job, le tMap actif, un ancien tMap supprimé, une entrée qui n'est pas une image.
        (d.d / "VENTES_DWH" / "process" / "ODS" / "J_ODS_CLIENT_0.1.screenshot").write_text(screenshot(
            ("tMap_7", png(10, 10)), ("tMap_1", png(300, 200)), ("process", png(1200, 600)),
            ("tMap_2", base64.b64encode(b"pas une image").decode())), encoding="utf-8")
        cls.c2 = d.commit("évolutions")
        d.g("checkout", "-q", "FEATURE")  # la branche active ne doit pas compter
        cls.images = tempfile.TemporaryDirectory()
        cls.lecture = collecter_git(cls.tmp.name, "main", [cls.c1, cls.c_feature, "0" * 40], cls.images.name)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()
        cls.images.cleanup()

    def test_images_du_studio(self):
        ods = next(j for j in self.lecture["jobs"] if j["nom"] == "J_ODS_CLIENT")
        # Le job d'abord, puis le tMap actif ; tMap_7 (supprimé) et l'entrée illisible sont ignorés.
        self.assertEqual([(i["nom"], i["largeur"], i["hauteur"]) for i in ods["images"]],
                         [("process", 1200, 600), ("tMap_1", 300, 200)])
        for i in ods["images"]:
            fichier = Path(self.images.name) / i["fichier"]
            self.assertTrue(fichier.read_bytes().startswith(b"\x89PNG"))
            self.assertRegex(i["fichier"], r"^[0-9a-f]{20}\.png$")
        self.assertEqual(next(j for j in self.lecture["jobs"] if j["nom"] == "SEQ_NUIT")["images"], [])

    def test_jobs_de_la_branche_de_prod(self):
        cles = [j["cle"] for j in self.lecture["jobs"]]
        self.assertEqual(cles, ["job:VENTES_DWH:J_DWH_VENTES", "job:VENTES_DWH:J_ODS_CLIENT",
                                "job:VENTES_DWH:SEQ_NUIT"])  # J_ANCIEN est dans la corbeille, J_CRM hors main
        dwh = self.lecture["jobs"][0]
        self.assertEqual((dwh["version"], dwh["versions"]), ("0.2", ["0.1", "0.2"]))
        self.assertEqual(dwh["dernier_commit"], self.c2)
        self.assertEqual(self.lecture["jobs"][2]["dernier_commit"], self.c1)
        self.assertEqual(self.lecture["source"]["commit"], self.c2)

    def test_contenu_du_job(self):
        seq = self.lecture["jobs"][2]
        self.assertEqual((seq["objectif"], seq["id_talend"]), ("Objectif de SEQ_NUIT", "_id_SEQ_NUIT"))
        c = seq["contenu"]
        self.assertEqual((c["composants"], c["desactives"], c["blocs_java"], c["requetes"]), (11, 1, 1, 1))
        self.assertEqual(c["joblets"], ["INIT_JOB", "jlt_ref"])
        self.assertEqual([(s["nom"], s["cle"], s["projet"]) for s in c["sous_jobs"]],
                         [("J_ODS_CLIENT", "job:VENTES_DWH:J_ODS_CLIENT", "VENTES_DWH"), ("J_REF", "", "REFERENTIEL")])
        self.assertEqual(c["procedures"], [{"nom": "MAJ_LOGS", "composant": "tDBSP_1"}])
        # Table de la requête SQL du tDBInput (D3) ; la table du composant désactivé est ignorée.
        self.assertEqual([(t["nom"], t["mode"]) for t in c["tables"]], [("ODS.CLIENT", "lue"), ("DWH.DIM_CLIENT", "écrite")])
        self.assertEqual(self.lecture["jobs"][1]["contenu"]["tmaps"], 1)

    def test_commits_cites(self):
        cm = self.lecture["commits"]
        self.assertFalse(cm["0" * 40]["trouve"])
        j1 = cm[self.c1]["jobs"]
        self.assertTrue(j1["job:VENTES_DWH:J_ODS_CLIENT"]["modifie_depuis"])
        self.assertTrue(j1["job:VENTES_DWH:J_DWH_VENTES"]["modifie_depuis"])
        self.assertFalse(j1["job:VENTES_DWH:SEQ_NUIT"]["modifie_depuis"])
        crm = cm[self.c_feature]["jobs"]["job:VENTES_DWH:J_CRM"]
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
        self.assertEqual([(j["cle"], j["version"]) for j in lec["jobs"]], [("job:VENTES_DWH:J_A", "0.3")])
        self.assertEqual(lec["jobs"][0]["origine"]["motif"], "dossier")


class TestBranchesComplementaires(unittest.TestCase):
    """Référence main ; la branche SALES apporte seulement ses jobs absents de main, dans les dossiers choisis."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        d = FauxDepot(cls.tmp.name)
        d.job("CROSS/PIAZ", "J_COMMUN", "0.1")
        d.job("GUEST", "J_GUEST_MAIN", "0.1")
        d.job("zOLD", "J_VIEUX", "0.1")
        cls.c_main = d.commit("main")
        d.g("checkout", "-q", "-b", "SALES")
        # J_COMMUN déplacé dans un autre dossier et modifié : déjà dans main, donc ignoré.
        (d.d / "VENTES_DWH" / "process" / "CROSS" / "PIAZ" / "J_COMMUN_0.1.properties").unlink()
        (d.d / "VENTES_DWH" / "process" / "CROSS" / "PIAZ" / "J_COMMUN_0.1.item").unlink()
        d.job("DIGITALL/OPENFLEX/CLIENT", "J_COMMUN", "0.1", contenu=item(noeud("tMap", "tMap_1")))
        d.job("DIGITALL/OPENFLEX/CLIENT", "J_OPENFLEX_CLIENT", "0.1", contenu=ITEM_SEQ)
        d.job("GUEST", "J_GUEST_NEUF", "0.1")
        d.job("MARKETING", "J_MKT", "0.1")          # hors des dossiers choisis
        d.job("DIGITALL/OPENFLEXION", "J_PIEGE", "0.1")  # préfixe trompeur : à ne pas prendre
        cls.c_sales = d.commit("sales")
        d.g("checkout", "-q", "main")
        cls.lecture = collecter_git(cls.tmp.name, "main", [cls.c_sales], nom_depot="dwh", niveau_sous_projet=1,
                                    dossiers_ignores=["zOLD"],
                                    complements=[{"branche": "SALES", "dossiers": ["DIGITALL/OPENFLEX", "GUEST"]}])
        cls.jobs = {j["nom"]: j for j in cls.lecture["jobs"]}

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_jobs_retenus(self):
        self.assertEqual(sorted(self.jobs), ["J_COMMUN", "J_GUEST_MAIN", "J_GUEST_NEUF", "J_OPENFLEX_CLIENT"])
        self.assertEqual(self.lecture["source"]["complements"][0]["jobs"], 2)

    def test_jobs_exclus_comptes(self):
        self.assertEqual(self.lecture["source"]["dossiers_ignores"], ["zOLD"])
        self.assertEqual(self.lecture["source"]["exclus"], [{"projet": "VENTES_DWH", "nom": "J_VIEUX", "dossier": "zOLD"}])

    def test_la_reference_fait_foi(self):
        commun = self.jobs["J_COMMUN"]
        self.assertEqual((commun["dossier"], commun["origine"]["branche"], commun["origine"]["motif"]),
                         ("CROSS/PIAZ", "main", "référence"))
        self.assertEqual(commun["contenu"]["tmaps"], 0)

    def test_origine_et_sous_projet(self):
        o = self.jobs["J_OPENFLEX_CLIENT"]
        self.assertEqual(o["origine"], {"depot": "dwh", "branche": "SALES", "commit": self.c_sales, "motif": "complément"})
        self.assertEqual((o["sous_projet"], self.jobs["J_COMMUN"]["sous_projet"]), ("DIGITALL", "CROSS"))
        self.assertEqual(o["dernier_commit"], self.c_sales)
        # Le sous-job J_ODS_CLIENT de ITEM_SEQ n'existe pas ici : pas de lien inventé.
        self.assertTrue(all(s["cle"] == "" for s in o["contenu"]["sous_jobs"] if s["nom"] == "J_ODS_CLIENT"))

    def test_commit_publie_depuis_le_complement(self):
        jc = self.lecture["commits"][self.c_sales]["jobs"]
        self.assertFalse(jc["job:VENTES_DWH:J_OPENFLEX_CLIENT"]["modifie_depuis"])  # identique à la branche lue
        self.assertTrue(jc["job:VENTES_DWH:J_COMMUN"]["modifie_depuis"])            # main a une autre version
        self.assertFalse(jc["job:VENTES_DWH:J_MKT"]["dans_branche"])

    def test_branche_complementaire_inconnue(self):
        with self.assertRaises(ErreurGit):
            collecter_git(self.tmp.name, "main", complements=[{"branche": "ABSENTE"}])

    def test_homonymes(self):
        jobs = regrouper(["P/process/A/J_X_0.1.properties", "P/process/B/J_X_0.1.properties"],
                         lambda c: properties("J_X", "0.1").encode())
        self.assertEqual(sorted(jobs), ["job:P:A/J_X", "job:P:B/J_X"])
        self.assertTrue(all(j["homonyme"] for j in jobs.values()))


class TestExclusionDeDossiers(unittest.TestCase):
    """Dossiers à exclure de l'analyse, choisis par le client (configuration, dossiers_ignores)."""

    def test_prefixes_et_jokers(self):
        from collecteurs.git import dans_dossiers
        cas = {("zOLD", "zOLD"): True, ("zOLD/A", "zOLD"): True, ("zOLDIES", "zOLD"): False,
               ("CROSS/zOLD", "zOLD"): False,                   # sans joker : à partir de process/
               ("zOLD_2019/X", "zold*"): True,                  # joker, majuscules indifférentes
               ("CROSS/OLD_ARCHIVE/X", "*ARCHIVE*"): True,      # à n'importe quelle profondeur
               ("CROSS/TEST", "*/TEST"): True, ("TESTS", "*/TEST"): False, ("CROSS/PIAZ", "*ARCHIVE*"): False}
        for (dossier, motif), attendu in cas.items():
            self.assertEqual(dans_dossiers(dossier, [motif]), attendu, (dossier, motif))

    def test_resume_et_exclus_publies(self):
        from collecte_git import resume
        lecture = {"source": {"lu_le": "2026-12-05", "depots": [
            {"mode": "dossier", "depot": "dwh", "dossiers_ignores": ["zOLD*"],
             "exclus": [{"projet": "P", "nom": "J_VIEUX", "dossier": "zOLD"},
                        {"projet": "P", "nom": "J_MORT", "dossier": "zOLD"}]}]},
            "jobs": [], "commits": {}}
        texte = resume(lecture, [{"id": "1", "nom": "J_VIEUX", "environnement": "PROD"}])
        self.assertIn("dossiers exclus de l'analyse (zOLD*) : 2 jobs non lus", texte)
        self.assertIn("- `zOLD` : 2 jobs", texte)
        self.assertIn("1 job exclu mais publié dans TMC", texte)
        self.assertIn("- J_VIEUX (`zOLD`) : artefact J_VIEUX (PROD)", texte)

    def test_mode_dossier(self):
        with tempfile.TemporaryDirectory() as tmp:
            d = FauxDepot(tmp)
            d.job("CROSS", "J_GARDE", "0.1")
            d.job("ARCHIVES_2020", "J_ANCIEN", "0.1")
            lec = collecter_dossier(tmp, dossiers_ignores=["ARCHIVE*"])
        self.assertEqual([j["nom"] for j in lec["jobs"]], ["J_GARDE"])
        self.assertEqual([e["nom"] for e in lec["source"]["exclus"]], ["J_ANCIEN"])


if __name__ == "__main__":
    unittest.main()
