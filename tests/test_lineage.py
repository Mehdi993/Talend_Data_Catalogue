"""Tests du lineage des tables (donnees/lineage.py), sur un projet fictif.

Lancer : python -m unittest discover -s tests

    J_ods   (fichier)          ──▶ ODS.CLIENT
    J_dim   ODS.CLIENT         ──▶ DWH.DIM_CLIENT
    J_fait  ODS.VENTES, DWH.DIM_CLIENT ──▶ DWH.FAIT_VENTES et AUDIT.LOGS (framework de logs)
    J_maj   DWH.FAIT_VENTES    ──▶ DWH.FAIT_VENTES (mise à jour sur place)
    vue DTM.V_CA lit DWH.FAIT_VENTES
    J_dtm   DTM.V_CA           ──▶ DTM.CA_MENSUEL
"""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from donnees.lineage import construire, construire_jobs, masques_par_filtre, parcourir  # noqa: E402


def t(nom):
    return f"table:VENTES.{nom}"


def usages_fictifs():
    jobs = {}

    def usage(table, job, *modes):
        jobs.setdefault(t(table), {})[f"job:P:{job}"] = {
            "modes": set(modes), "job": {"cle": f"job:P:{job}", "nom": job, "statut": "plan"}}
    usage("ODS.CLIENT", "J_ods", "écrite")
    usage("ODS.CLIENT", "J_dim", "lue")
    usage("DWH.DIM_CLIENT", "J_dim", "écrite")
    usage("ODS.VENTES", "J_fait", "lue")
    usage("DWH.DIM_CLIENT", "J_fait", "lue")
    usage("DWH.FAIT_VENTES", "J_fait", "écrite")
    usage("AUDIT.LOGS", "J_fait", "écrite")
    usage("DWH.FAIT_VENTES", "J_maj", "lue", "écrite")
    usage("DTM.V_CA", "J_dtm", "lue")
    usage("DTM.CA_MENSUEL", "J_dtm", "écrite")
    jobs["procedure:VENTES.AUDIT.MAJ_LOGS"] = {"job:P:J_fait": {"modes": {"appelée"}, "job": {}}}  # ignorée
    return jobs


class TestLineage(unittest.TestCase):
    def setUp(self):
        self.g = construire(usages_fictifs(), [(t("DTM.V_CA"), [t("DWH.FAIT_VENTES")])])
        self.audit = {t("AUDIT.LOGS")}

    def test_amont(self):
        r = parcourir(self.g, t("DWH.FAIT_VENTES"), "amont", 2, self.audit)
        self.assertEqual(r["couches"], {t("DWH.FAIT_VENTES"): 0, t("ODS.VENTES"): -1, t("DWH.DIM_CLIENT"): -1,
                                        t("ODS.CLIENT"): -2})
        liens = {(l["de"], l["vers"]): [j["nom"] for j in l["jobs"]] for l in r["liens"]}
        self.assertEqual(liens, {(t("ODS.VENTES"), t("DWH.FAIT_VENTES")): ["J_fait"],
                                 (t("DWH.DIM_CLIENT"), t("DWH.FAIT_VENTES")): ["J_fait"],
                                 (t("ODS.CLIENT"), t("DWH.DIM_CLIENT")): ["J_dim"]})

    def test_profondeur(self):
        r = parcourir(self.g, t("DWH.FAIT_VENTES"), "amont", 1, self.audit)
        self.assertNotIn(t("ODS.CLIENT"), r["couches"])
        r = parcourir(self.g, t("ODS.CLIENT"), "aval", 0, self.audit)      # 0 : toute la chaîne
        self.assertEqual(r["couches"][t("DTM.CA_MENSUEL")], 4)

    def test_aval_par_une_vue(self):
        r = parcourir(self.g, t("DWH.FAIT_VENTES"), "aval", 2, self.audit)
        self.assertEqual(r["couches"], {t("DWH.FAIT_VENTES"): 0, t("DTM.V_CA"): 1, t("DTM.CA_MENSUEL"): 2})
        vue = next(l for l in r["liens"] if l["vers"] == t("DTM.V_CA"))
        self.assertEqual((vue["nature"], vue["jobs"]), ("vue", []))

    def test_tables_techniques(self):
        self.assertNotIn(t("AUDIT.LOGS"), parcourir(self.g, t("ODS.VENTES"), "aval", 2, self.audit)["couches"])
        self.assertEqual(parcourir(self.g, t("ODS.VENTES"), "aval", 2)["couches"][t("AUDIT.LOGS")], 1)
        # La table de départ reste affichée même si son schéma est masqué.
        r = parcourir(self.g, t("AUDIT.LOGS"), "les_deux", 1, self.audit)
        self.assertEqual(set(r["couches"]), {t("AUDIT.LOGS"), t("ODS.VENTES"), t("DWH.DIM_CLIENT")})

    def test_boucle_et_table_sans_source(self):
        self.assertNotIn((t("DWH.FAIT_VENTES"), t("DWH.FAIT_VENTES")), self.g.liens)
        self.assertEqual(list(self.g.boucles[t("DWH.FAIT_VENTES")]), ["job:P:J_maj"])
        self.assertEqual(list(self.g.sans_source[t("ODS.CLIENT")]), ["job:P:J_ods"])
        self.assertNotIn(t("DWH.FAIT_VENTES"), self.g.sans_source)   # J_maj seul n'en fait pas une source
        self.assertFalse(any(k[0].startswith("procedure:") for k in self.g.liens))

    def test_table_sans_lien(self):
        self.assertEqual(parcourir(self.g, t("DWH.INCONNUE"), "les_deux", 2), {"couches": {t("DWH.INCONNUE"): 0},
                                                                            "liens": []})


class TestMasquesParLeFiltre(unittest.TestCase):
    """Le filtre « seulement les jobs qui tournent » ne doit rien cacher en silence (table alimentée par une API)."""

    def job(self, nom, statut):
        return {"cle": f"job:P:{nom}", "nom": nom, "statut": statut}

    def test_table_alimentee_seulement_par_des_jobs_jamais_planifies(self):
        users, webhook = self.job("J_USERS", "jamais"), self.job("J_WEBHOOK", "tourne")
        lecteur = self.job("J_DWH_USER", "jamais")
        usages = {
            "api:https://identity": {users["cle"]: {"modes": {"lue"}, "job": users}},
            "table:B.ODS.UTILISATEUR": {users["cle"]: {"modes": {"écrite"}, "job": users},
                                        lecteur["cle"]: {"modes": {"lue"}, "job": lecteur}},
            "table:B.DWH.UTILISATEUR": {lecteur["cle"]: {"modes": {"écrite"}, "job": lecteur}},
            "table:B.ODS.CLIENT": {webhook["cle"]: {"modes": {"écrite"}, "job": webhook}},
        }
        flux = {users["cle"]: {"paires": {("api:https://identity", "table:B.ODS.UTILISATEUR")}, "sans_source": set()},
                lecteur["cle"]: {"paires": {("table:B.ODS.UTILISATEUR", "table:B.DWH.UTILISATEUR")}, "sans_source": set()},
                webhook["cle"]: {"paires": set(), "sans_source": {"table:B.ODS.CLIENT"}}}
        g = construire(usages, flux=flux)
        r = masques_par_filtre(g, "table:B.ODS.UTILISATEUR", lambda c: c.split(":", 1)[-1])
        self.assertEqual([(e["job"]["nom"], e["sources"]) for e in r["alimentent"]], [("J_USERS", ["https://identity"])])
        self.assertEqual([(e["job"]["nom"], e["cibles"]) for e in r["lisent"]], [("J_DWH_USER", ["B.DWH.UTILISATEUR"])])
        self.assertTrue(r["sans_alimentation"])
        # Une table écrite par un job qui tourne : rien de caché, pas d'alerte.
        r = masques_par_filtre(g, "table:B.ODS.CLIENT")
        self.assertEqual((r["alimentent"], r["lisent"], r["sans_alimentation"]), ([], [], False))


if __name__ == "__main__":
    unittest.main()


class TestLineageJobs(unittest.TestCase):
    """Vision Jobs : un lien quand un job écrit une table qu'un autre lit ; les vues sont transparentes."""
    def setUp(self):
        u = usages_fictifs()
        u[t("AUDIT.LOGS")]["job:P:J_dtm"] = {"modes": {"lue"}, "job": {"cle": "job:P:J_dtm", "nom": "J_dtm"}}
        self.vues = [(t("DTM.V_CA"), [t("DWH.FAIT_VENTES")])]
        self.g = construire_jobs(u, self.vues, {t("AUDIT.LOGS")})
        self.g_tout = construire_jobs(u, self.vues)

    def test_liens(self):
        liens = {(a.split(":")[-1], b.split(":")[-1]): [x["nom"] for x in l["tables"].values()]
                 for (a, b), l in self.g.liens.items()}
        self.assertEqual(liens, {("J_ods", "J_dim"): ["ODS.CLIENT"], ("J_dim", "J_fait"): ["DWH.DIM_CLIENT"],
                                 ("J_fait", "J_maj"): ["DWH.FAIT_VENTES"], ("J_fait", "J_dtm"): ["DTM.V_CA"],
                                 ("J_maj", "J_dtm"): ["DTM.V_CA"]})
        vue = self.g.liens[("job:P:J_fait", "job:P:J_dtm")]["tables"][t("DTM.V_CA")]
        self.assertEqual(vue["via"], "DWH.FAIT_VENTES")    # la vue lit la table écrite par J_fait

    def test_tables_techniques(self):
        self.assertNotIn(("job:P:J_fait", "job:P:J_dtm"), {k for k, l in self.g.liens.items()
                                                           if any(x["nom"] == "AUDIT.LOGS" for x in l["tables"].values())})
        tables = self.g_tout.liens[("job:P:J_fait", "job:P:J_dtm")]["tables"]
        self.assertEqual(sorted(x["nom"] for x in tables.values()), ["AUDIT.LOGS", "DTM.V_CA"])

    def test_parcours(self):
        r = parcourir(self.g, "job:P:J_fait", "amont", 0)
        self.assertEqual(r["couches"], {"job:P:J_fait": 0, "job:P:J_dim": -1, "job:P:J_ods": -2})
        r = parcourir(self.g, "job:P:J_fait", "aval", 1)
        self.assertEqual(set(r["couches"]), {"job:P:J_fait", "job:P:J_maj", "job:P:J_dtm"})


class TestLineageParLeFlux(unittest.TestCase):
    """J_fait lit ODS.VENTES et DWH.DIM_CLIENT, écrit DWH.FAIT_VENTES et AUDIT.LOGS ; son flux montre que les logs
    ne viennent d'aucune des deux tables : plus de lien ODS.VENTES → AUDIT.LOGS."""
    def test_flux(self):
        flux = {"job:P:J_fait": {"paires": {(t("ODS.VENTES"), t("DWH.FAIT_VENTES")), (t("DWH.DIM_CLIENT"), t("DWH.FAIT_VENTES"))},
                                 "sans_source": {t("AUDIT.LOGS")}}}
        g = construire(usages_fictifs(), flux=flux)
        self.assertNotIn((t("ODS.VENTES"), t("AUDIT.LOGS")), g.liens)
        self.assertIn((t("ODS.VENTES"), t("DWH.FAIT_VENTES")), g.liens)
        self.assertEqual(g.liens[(t("ODS.VENTES"), t("DWH.FAIT_VENTES"))]["jobs"]["job:P:J_fait"]["confiance"], "certain")
        self.assertEqual(list(g.sans_source[t("AUDIT.LOGS")]), ["job:P:J_fait"])
        # Les autres jobs, sans suivi des flux, gardent la règle « lit A, écrit B » (confiance « déduit »).
        self.assertEqual(g.liens[(t("ODS.CLIENT"), t("DWH.DIM_CLIENT"))]["jobs"]["job:P:J_dim"]["confiance"], "déduit")
