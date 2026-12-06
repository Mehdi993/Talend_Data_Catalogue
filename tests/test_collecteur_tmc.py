"""Tests du collecteur TMC avec un faux TMC (données fictives, aucun appel réseau).

Lancer : python -m unittest discover -s tests
"""

import io
import json
import unittest
import urllib.error
import urllib.parse

from collecteurs.tmc import ClientTMC, ErreurTMC, collecter, decrire_declencheur, masquer_parametres, resume, vers_modele

ENV = {"id": "env1", "name": "PROD", "default": True}
WS = {"id": "ws1", "name": "Ventes", "type": "shared", "owner": "admin", "environment": ENV}

FAUX = {
    "/orchestration/environments": [ENV],
    "/orchestration/workspaces": [WS],
    "/orchestration/projects": {"items": [{"id": "p1", "name": "VENTES_DWH", "technicalLabel": "VENTES_DWH"}], "total": 1},
    "/orchestration/artifacts": {"items": [
        {"id": "a1", "name": "J_ODS_VENTES", "type": "standard", "versions": ["1.2.0", "1.10.0", "1.9.0"], "workspace": WS},
        {"id": "a2", "name": "J_DWH_FAIT_VENTES", "type": "standard", "versions": ["0.3.0", "0.4.0"], "workspace": WS}], "total": 2},
    "/orchestration/artifacts/a1/versions/1.10.0": {"createDate": "2026-11-20T10:00:00Z", "publisher": "s.benali",
        "repositorySources": {"project": "VENTES_DWH", "branch": "main", "commit": {"id": "abc123", "author": "S. Ben Ali"}}},
    "/orchestration/artifacts/a2/versions/0.4.0": {"createDate": "2026-11-21T10:00:00Z", "publisher": "s.benali"},
    "/orchestration/executables/tasks": {"items": [
        {"executable": "t1", "name": "T_ODS_VENTES", "workspace": WS, "artifactId": "a1"},
        {"executable": "t2", "name": "T_DWH_FAIT_VENTES", "workspace": WS, "artifactId": "a2"},
        {"executable": "t3", "name": "T_TEST", "workspace": WS, "artifactId": "a2"}], "total": 3},
    "/orchestration/executables/tasks/t1": {"artifactBase": {"id": "a1", "name": "J_ODS_VENTES", "version": "1.10.0"},
        "parameters": {"schema_ods": "ODS", "db_password": "secret!"}},
    "/orchestration/executables/tasks/t2": {"artifactBase": {"id": "a2", "name": "J_DWH_FAIT_VENTES", "version": "0.3.0"}},
    "/orchestration/executables/tasks/t3": {"artifactBase": {"id": "a2", "version": "0.4.0"}},
    "/orchestration/executables/tasks/t1/run-config": {"runtime": {"type": "REMOTE_ENGINE"}},
    "/orchestration/executables/tasks/t2/run-config": {"runtime": {"type": "REMOTE_ENGINE"},
        "trigger": {"type": "MULTIPLE", "atTimes": {"type": "AT_SPECIFIC_TIMES"}}},
    # Détail des planifications : seul endroit où TMC donne les heures d'un déclencheur « MULTIPLE ».
    "/orchestration/schedules": {"items": [{"executableId": "t2", "executableType": "TASK", "triggers": [
        {"type": "WEEKLY", "interval": 1, "timeZone": "Europe/Paris", "atTimes": {"type": "AT_SPECIFIC_TIMES", "times": ["12:00"]},
         "atDays": {"type": "DAY_OF_WEEK", "days": ["SATURDAY"]}}]}], "total": 1},
    "/orchestration/executables/tasks/t3/run-config": {"runtime": {"type": "CLOUD"}},
    "/orchestration/executables/plans": {"items": [{"executable": "pl1", "name": "PL_NUIT_VENTES", "workspace": WS}], "total": 1},
    "/orchestration/executables/plans/pl1": {"name": "PL_NUIT_VENTES", "chart": {
        "name": "Étape 1", "condition": "ALL_SUCCEEDED", "flows": [{"id": "t1", "name": "T_ODS_VENTES"}],
        "nextStep": {"name": "Étape 2", "flows": [{"id": "t2"}, {"id": "t3"}],
                     "stepOnException": {"flows": [{"id": "t9", "name": "T_ALERTE"}]}}}},
    "/orchestration/executables/plans/pl1/run-config": {"trigger": {"type": "DAILY", "interval": 1, "startDate": "2026-01-01",
        "timeZone": "Europe/Paris", "atTimes": {"type": "AT_SPECIFIC_TIMES", "times": ["02:00"]}}},
    "/orchestration/executables/plans/pl1/run-config/events": {"items": [{"datetime": "2026-11-29T01:00:00Z"}], "total": 1},
}


class FausseReponse(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def faux_tmc(appels):
    def ouvrir(requete, timeout=None):
        assert requete.get_method() == "GET"
        chemin = urllib.parse.urlparse(requete.full_url).path
        appels.append(chemin)
        if chemin not in FAUX:
            raise urllib.error.HTTPError(requete.full_url, 404, "absent", {}, None)
        return FausseReponse(json.dumps(FAUX[chemin]).encode())
    return ouvrir


class TestCollecteurTMC(unittest.TestCase):
    def setUp(self):
        self.appels = []
        client = ClientTMC("jeton-de-test", "https://faux", ouvrir=faux_tmc(self.appels), pause=lambda s: None, journal=lambda m: None)
        self.brut = collecter(client)
        self.m = vers_modele(self.brut)

    def test_lecture_seule_et_appels(self):
        self.assertTrue(self.appels)
        self.assertTrue(self.m["source"]["lecture_seule"])

    def test_secret_masque(self):
        params = self.brut["tasks"][0]["detail"]["parameters"]
        self.assertEqual(params["db_password"], "***")
        self.assertEqual(params["schema_ods"], "ODS")
        self.assertNotIn("secret!", json.dumps(self.brut))
        # Le modèle garde les valeurs des paramètres de la task (contexte à l'exécution), secrets masqués.
        t = next(t for t in self.m["tasks"] if t["parametres"])
        self.assertEqual(t["parametres"], {"db_password": "***", "schema_ods": "ODS"})
        self.assertNotIn("secret!", json.dumps(self.m))

    def test_artefact_relie_au_projet(self):
        a1 = next(a for a in self.m["artefacts"] if a["id"] == "a1")
        self.assertEqual(a1["derniere_version"], "1.10.0")  # tri numérique, pas alphabétique
        self.assertEqual((a1["projet"], a1["branche"], a1["commit"]), ("VENTES_DWH", "main", "abc123"))

    def test_task_en_retard(self):
        t2 = next(t for t in self.m["tasks"] if t["id"] == "t2")
        self.assertTrue(t2["en_retard"])
        self.assertEqual(t2["cle"], "orch:tmc:PROD:task:t2")
        self.assertEqual(t2["plans"], ["orch:tmc:PROD:plan:pl1"])  # clé stable, pas le nom

    def test_cles_stables_artefact(self):
        a1 = next(a for a in self.m["artefacts"] if a["id"] == "a1")
        self.assertEqual(a1["cle"], "orch:tmc:PROD:artefact:a1")
        self.assertIsNone(a1["job"])  # rempli en phase C
        t = next(t for t in self.m["tasks"] if t["artefact_id"] == "a1")
        self.assertEqual(t["artefact_cle"], a1["cle"])

    def test_planification_multiple_detaillee(self):
        t2 = next(t for t in self.m["tasks"] if t["id"] == "t2")
        self.assertEqual(t2["declencheur"], "Chaque semaine, sam. à 12:00 (Europe/Paris)")
        self.assertEqual(t2["horaires"], [{"heure": "12:00", "jours": [5], "frequence": "le samedi", "fuseau": "Europe/Paris"}])
        p = self.m["plans"][0]   # déclencheur quotidien lu dans le run-config
        self.assertEqual(p["horaires"], [{"heure": "02:00", "jours": list(range(7)), "frequence": "tous les jours",
                                          "fuseau": "Europe/Paris"}])

    def test_horaires_de(self):
        from collecteurs.tmc import horaires_de
        mensuel = {"type": "MONTHLY", "atTimes": {"type": "AT_TIME", "time": "08:10"}, "atDays": {"type": "DAY_OF_MONTH", "day": 1}}
        self.assertEqual(horaires_de([mensuel])[0]["frequence"], "le 1 de chaque mois")
        intervalle = {"type": "DAILY", "atTimes": {"type": "AT_INTERVALS", "interval": 30, "startTime": "08:00", "endTime": "09:00"}}
        self.assertEqual([h["heure"] for h in horaires_de([intervalle])], ["08:00", "08:30", "09:00"])
        self.assertEqual(horaires_de([{"type": "MANUAL"}, {"type": "CRON", "cronExpression": "0 2 * * *"}]), [])

    def test_plan_en_etapes(self):
        p = self.m["plans"][0]
        self.assertEqual(p["declencheur"], "Tous les jours à 02:00 (Europe/Paris)")
        self.assertEqual([e["mode"] for e in p["etapes"]], ["seule", "parallèle"])
        self.assertEqual(p["etapes"][1]["tasks"][1]["nom"], "T_TEST")
        self.assertEqual(p["etapes"][1]["en_cas_echec"], ["T_ALERTE"])
        self.assertEqual(self.m["prochaines_executions"][0]["nom"], "PL_NUIT_VENTES")

    def test_resume(self):
        texte = resume(self.m)
        self.assertIn("VENTES_DWH", texte)
        self.assertIn("Artefacts sans projet Studio connu : 1", texte)


class TestDeclencheurs(unittest.TestCase):
    def test_phrases(self):
        self.assertEqual(decrire_declencheur(None), "Aucun déclencheur")
        self.assertEqual(decrire_declencheur({"type": "WEEKLY", "atDays": {"type": "DAY_OF_WEEK", "days": ["MONDAY", "FRIDAY"]},
                                              "atTimes": {"type": "AT_TIME", "time": "04:30"}}), "Chaque semaine, lun., ven. à 04:30")
        self.assertEqual(decrire_declencheur({"type": "CRON", "cronExpression": "15 5 * * 1-6"}), "CRON 15 5 * * 1-6")
        self.assertIn("toutes les 60 min de 08:00 à 20:00", decrire_declencheur(
            {"type": "DAILY", "atTimes": {"type": "AT_INTERVALS", "interval": 60, "startTime": "08:00", "endTime": "20:00"}}))

    def test_masquage(self):
        self.assertEqual(masquer_parametres({"API_KEY": "x", "ville": "Paris"}), {"API_KEY": "***", "ville": "Paris"})


class TestFormeReelleTMC(unittest.TestCase):
    """Champs tels que le vrai TMC les renvoie (collecte du 30/11/2026), avec des valeurs fictives."""

    def setUp(self):
        art = {"id": "a1", "name": "J_ODS_CLIENT", "version": "0.1.6"}
        self.m = vers_modele({
            "environnements": [ENV], "workspaces": [WS],
            "artefacts": [{"id": "a1", "name": "J_ODS_CLIENT", "versions": ["0.1.6", "0.1.7"], "workspace": WS}],
            "versions_artefacts": {"a1": {"repository": {"project": "PROJET_X", "branch": "main",
                                                        "commit": {"id": "c0ffee", "author": "dev@exemple.fr"}}}},
            "tasks": [{"liste": {"executable": "t1", "name": "TASK_ODS_CLIENT", "workspace": WS, "artifactId": "a1",
                                 "runtime": {"type": "REMOTE_ENGINE"}},
                       "detail": {"artifact": art},
                       "run_config": {"trigger": {"type": "MULTIPLE", "timeZone": "Europe/Paris",
                                                  "atTimes": {"type": "AT_SPECIFIC_TIMES", "times": ["10:00", "14:00"]}}}}],
            "plans": [{"liste": {"executable": "pl1", "name": "PL_CLIENT", "workspace": WS},
                       "detail": {"chart": {"name": "LOAD_ODS", "flows": [{"id": "t1", "name": "TASK_ODS_CLIENT", "artifact": art}]}},
                       "run_config": {"trigger": {"type": "MANUAL", "atTimes": {"type": "AT_SPECIFIC_TIMES", "times": ["11:46"]}}}}],
        })

    def test_projet_lu_dans_repository(self):
        a = self.m["artefacts"][0]
        self.assertEqual((a["projet"], a["branche"], a["commit"]), ("PROJET_X", "main", "c0ffee"))

    def test_task_lit_artifact(self):
        t = self.m["tasks"][0]
        self.assertEqual((t["artefact"], t["version"], t["projet"]), ("J_ODS_CLIENT", "0.1.6", "PROJET_X"))
        self.assertTrue(t["en_retard"])  # 0.1.6 alors que 0.1.7 est publiée

    def test_version_plus_recente_pas_en_retard(self):
        # Cas réel : la task pointe sur 0.1.6 alors que l'artefact ne liste que 0.1.5.
        m = vers_modele({"environnements": [ENV], "workspaces": [WS],
                         "artefacts": [{"id": "a1", "name": "SEQ", "versions": ["0.1.5"], "workspace": WS}],
                         "tasks": [{"liste": {"executable": "t1", "name": "T", "workspace": WS},
                                    "detail": {"artifact": {"id": "a1", "version": "0.1.6"}}, "run_config": {}}]})
        self.assertFalse(m["tasks"][0]["en_retard"])

    def test_etape_de_plan_lit_artifact(self):
        self.assertEqual(self.m["plans"][0]["etapes"][0]["tasks"][0]["artefact"], "J_ODS_CLIENT")

    def test_declencheurs_multiple_et_manuel(self):
        self.assertEqual(self.m["tasks"][0]["declencheur"], "Planification multiple à 10:00, 14:00 (Europe/Paris)")
        self.assertEqual(self.m["plans"][0]["declencheur"], "Manuel (aucune planification)")


class TestErreurs(unittest.TestCase):
    def test_jeton_absent(self):
        with self.assertRaises(ErreurTMC):
            ClientTMC("", "https://faux")

    def test_401(self):
        def ouvrir(r, timeout=None):
            raise urllib.error.HTTPError(r.full_url, 401, "refusé", {}, None)
        c = ClientTMC("x", "https://faux", ouvrir=ouvrir, pause=lambda s: None, journal=lambda m: None)
        with self.assertRaisesRegex(ErreurTMC, "jeton refusé"):
            c.get("/orchestration/environments")

    def test_429_puis_succes(self):
        essais = []
        def ouvrir(r, timeout=None):
            essais.append(1)
            if len(essais) == 1:
                raise urllib.error.HTTPError(r.full_url, 429, "trop", {"Retry-After": "1"}, None)
            return FausseReponse(b"[]")
        c = ClientTMC("x", "https://faux", ouvrir=ouvrir, pause=lambda s: None, journal=lambda m: None)
        self.assertEqual(c.get("/orchestration/environments"), [])
        self.assertEqual(len(essais), 2)


if __name__ == "__main__":
    unittest.main()
