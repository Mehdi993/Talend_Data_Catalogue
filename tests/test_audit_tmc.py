"""Tests de l'audit de l'orchestration, sur un modèle commun fictif.

Lancer : python -m unittest discover -s tests
"""

import unittest
from datetime import date

from audit_tmc import REGLES, auditer, rapport

AUJOURDHUI = date(2026, 11, 30)
QUOTIDIEN = {"type": "DAILY", "atTimes": {"type": "AT_SPECIFIC_TIMES", "times": ["02:00"]}}
MANUEL = {"type": "MANUAL"}


def art(id_, **k):
    a = {"id": id_, "nom": f"J_{id_}", "environnement": "PROD", "workspace": "Ventes", "versions": ["0.1.0"],
         "derniere_version": "0.1.0", "projet": "VENTES", "publie_le": "2026-10-01T10:00:00Z"}
    a.update(k)
    return a


def task(id_, artefact_id, **k):
    t = {"id": id_, "nom": f"T_{id_}", "environnement": "PROD", "workspace": "Ventes", "artefact_id": artefact_id,
         "declencheur": "", "declencheur_brut": QUOTIDIEN, "plans": [], "en_pause": False}
    t.update(k)
    return t


def plan(id_, **k):
    p = {"id": id_, "nom": f"PL_{id_}", "environnement": "PROD", "workspace": "Ventes",
         "declencheur_brut": QUOTIDIEN, "en_pause": False, "etapes": []}
    p.update(k)
    return p


def regles(constats, nom):
    return sorted(c["regle"] for c in constats if c["nom"] == nom)


class TestAudit(unittest.TestCase):
    def setUp(self):
        self.modele = {
            "source": {"plateforme": "TMC", "lu_le": "2026-11-30"},
            "artefacts": [
                art("propre"),
                art("orphelin"),                                                  # ORCH-01
                art("bavard", versions=[f"0.1.{i}" for i in range(12)]),          # ORCH-02
                art("sansgit", projet=None),                                      # ORCH-08
                art("vieux", publie_le="2023-05-02T08:00:00Z"),                   # ORCH-09
            ],
            "tasks": [
                task("propre", "propre", declencheur_brut=MANUEL, plans=["PL_nuit"]),
                task("oubliee", "bavard", declencheur_brut=MANUEL),               # ORCH-03
                task("sansdecl", "sansgit", declencheur_brut=None),               # ORCH-03
                task("seule", "vieux"),                                           # ORCH-04
                task("double", "propre", plans=["PL_nuit"]),                      # ORCH-05
                task("pause", "propre", declencheur_brut=MANUEL, plans=["PL_nuit"], en_pause=True),  # ORCH-06
                task("perso", "propre", declencheur_brut=MANUEL, plans=["PL_nuit"], workspace="Personal"),  # ORCH-10
                task("jumelle", "propre", declencheur_brut=MANUEL, plans=["PL_nuit"], nom="T_JUMELLE"),  # ORCH-11
                task("jumelle2", "propre", declencheur_brut=MANUEL, plans=["PL_nuit"], nom="T_JUMELLE"),
                task("autreenv", "propre", declencheur_brut=MANUEL, plans=["PL_nuit"], nom="T_propre",
                     environnement="REC"),                                       # même nom, autre env : pas un doublon
            ],
            "plans": [plan("nuit"), plan("main", declencheur_brut=MANUEL),        # ORCH-07
                      plan("arrete", en_pause=True)],                             # ORCH-06
        }
        self.c = auditer(self.modele, AUJOURDHUI)

    def test_element_propre_sans_constat(self):
        self.assertEqual(regles(self.c, "J_propre"), [])
        self.assertEqual(regles(self.c, "T_propre"), [])
        self.assertEqual(regles(self.c, "PL_nuit"), [])

    def test_artefacts(self):
        self.assertEqual(regles(self.c, "J_orphelin"), ["ORCH-01"])
        self.assertEqual(regles(self.c, "J_bavard"), ["ORCH-02"])
        self.assertEqual(regles(self.c, "J_sansgit"), ["ORCH-08"])
        self.assertEqual(regles(self.c, "J_vieux"), ["ORCH-09"])

    def test_tasks_et_planification(self):
        self.assertEqual(regles(self.c, "T_oubliee"), ["ORCH-03"])
        self.assertEqual(regles(self.c, "T_sansdecl"), ["ORCH-03"])
        self.assertEqual(regles(self.c, "T_seule"), ["ORCH-04"])
        self.assertEqual(regles(self.c, "T_double"), ["ORCH-05"])

    def test_plans_cites_par_cle_stable(self):
        modele = {"artefacts": [art("propre")],
                  "tasks": [task("double", "propre", plans=["orch:tmc:PROD:plan:nuit"])],
                  "plans": [plan("nuit", cle="orch:tmc:PROD:plan:nuit")]}
        c = next(x for x in auditer(modele, AUJOURDHUI) if x["regle"] == "ORCH-05")
        self.assertIn("plans : PL_nuit", c["detail"])  # le rapport affiche le nom, pas la clé

    def test_pause_personnel_doublon(self):
        self.assertEqual(regles(self.c, "T_pause"), ["ORCH-06"])
        self.assertEqual(regles(self.c, "PL_arrete"), ["ORCH-06"])
        self.assertEqual(regles(self.c, "T_perso"), ["ORCH-10"])
        self.assertEqual(regles(self.c, "T_JUMELLE"), ["ORCH-11", "ORCH-11"])

    def test_plan_manuel(self):
        self.assertEqual(regles(self.c, "PL_main"), ["ORCH-07"])

    def test_toutes_les_regles_couvertes_et_tri(self):
        self.assertEqual({c["regle"] for c in self.c}, set(REGLES))
        self.assertEqual(self.c[0]["gravite"], "erreur")

    def test_rapport(self):
        texte = rapport(self.modele, auditer(self.modele, AUJOURDHUI))
        self.assertIn("1 erreur(s)", texte)
        self.assertIn("## ORCH-05", texte)
        self.assertIn("candidats", texte)


if __name__ == "__main__":
    unittest.main()
