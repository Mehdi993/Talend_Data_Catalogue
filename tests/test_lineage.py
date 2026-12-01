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

from donnees.lineage import construire, parcourir  # noqa: E402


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


if __name__ == "__main__":
    unittest.main()
