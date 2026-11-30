"""Tests de l'application web : import d'une collecte et écrans Orchestration, sur des données fictives.

Lancer : python -m unittest discover -s tests
"""
import json
import tempfile
from pathlib import Path

from outils_django import preparer

preparer()

from django.test import TestCase  # noqa: E402

from audit_tmc import auditer  # noqa: E402
from orchestration.importeur import importer  # noqa: E402
from jobs.importeur import importer_git, relier  # noqa: E402
from jobs.models import LectureGit  # noqa: E402
from orchestration.models import Collecte, Constat, EtapeTask, Task  # noqa: E402

QUOTIDIEN = {"type": "DAILY"}
MANUEL = {"type": "MANUAL"}


def modele_fictif(plans_par_nom=False):
    """Groupe Distrib fictif : 2 environnements, 1 plan à 2 étapes, des tasks hors plan, 1 task oubliée."""
    def art(i, env="PROD", projet="VENTES_DWH"):
        return {"id": i, "nom": f"J_{i}", "environnement": env, "workspace": "Ventes", "versions": ["0.1", "0.2"],
                "derniere_version": "0.2", "projet": projet, "branche": "main" if projet else None,
                "commit": "abc123def456" if projet else None, "publie_le": "2026-10-01T10:00:00Z"}

    def task(i, a, env="PROD", decl=MANUEL, version="0.2", projet="VENTES_DWH", plans=()):
        return {"cle": f"orch:tmc:{env}:task:{i}", "id": i, "nom": f"T_{i}", "environnement": env,
                "workspace": "Ventes", "artefact": f"J_{a}", "artefact_id": a, "version": version,
                "derniere_version": "0.2", "en_retard": version != "0.2", "projet": projet,
                "moteur": "REMOTE_ENGINE", "declencheur": "Tous les jours à 02:00" if decl is QUOTIDIEN else "Manuel",
                "declencheur_brut": decl, "en_pause": False, "plans": list(plans)}

    plan_cle = "orch:tmc:PROD:plan:pl1"
    lien = "PL_NUIT" if plans_par_nom else plan_cle
    return {
        "source": {"plateforme": "TMC", "region": "eu", "lu_le": "2026-11-30T17:00:00+00:00"},
        "environnements": [{"id": "e1", "nom": "PROD", "defaut": True}, {"id": "e2", "nom": "REC", "defaut": False}],
        "workspaces": [], "projets": [],
        "artefacts": [art("ods"), art("dwh"), art("fin", projet=None), art("rec", env="REC")],
        "tasks": [task("ods", "ods", plans=[lien]),
                  task("dwh", "dwh", version="0.1", plans=[lien]),
                  task("seule", "fin", decl=QUOTIDIEN, projet=None),
                  task("oubliee", "fin", decl=MANUEL, projet=None),
                  task("rec", "rec", env="REC", decl=QUOTIDIEN)],
        "plans": [{"cle": plan_cle, "id": "pl1", "nom": "PL_NUIT", "environnement": "PROD", "workspace": "Ventes",
                   "description": None, "declencheur": "Tous les jours à 02:00", "declencheur_brut": QUOTIDIEN,
                   "en_pause": False, "etapes": [
                       {"ordre": 1, "nom": "Étape 1", "mode": "seule", "condition": None,
                        "tasks": [{"id": "ods", "nom": "T_ods", "artefact": "J_ods", "version": "0.2"}],
                        "en_cas_echec": []},
                       {"ordre": 2, "nom": "Étape 2", "mode": "seule", "condition": None,
                        "tasks": [{"id": "dwh", "nom": "T_dwh", "artefact": "J_dwh", "version": "0.1"}],
                        "en_cas_echec": ["T_ALERTE"]}]}],
        "prochaines_executions": [],
    }


def dossier_fictif(modele):
    d = Path(tempfile.mkdtemp())
    (d / "orchestration.json").write_text(json.dumps(modele, ensure_ascii=False), encoding="utf-8")
    (d / "audit.json").write_text(json.dumps(auditer(modele), ensure_ascii=False), encoding="utf-8")
    return d


class TestImport(TestCase):
    def test_import_complet(self):
        c = importer(dossier_fictif(modele_fictif()))
        self.assertEqual((c.artefacts.count(), c.tasks.count(), c.plans.count()), (4, 5, 1))
        self.assertEqual(c.plans.get().etapes.count(), 2)
        a = c.artefacts.get(ext_id="ods")
        self.assertEqual(a.cle, "orch:tmc:PROD:artefact:ods")   # clé stable ajoutée si absente
        self.assertEqual(a.job_cle, "")                         # lien vers Git : phase C
        t = c.tasks.get(ext_id="dwh")
        self.assertEqual(t.artefact, c.artefacts.get(ext_id="dwh"))
        self.assertTrue(t.en_retard)
        self.assertEqual(c.constats.count(), len(auditer(modele_fictif())))
        self.assertEqual(c.constats.get(regle="ORCH-03").objet_cle, "orch:tmc:PROD:task:oubliee")

    def test_liens_reconstruits_depuis_les_etapes(self):
        """Anciennes collectes : la task cite ses plans par leur nom. Le lien vient des étapes."""
        c = importer(dossier_fictif(modele_fictif(plans_par_nom=True)))
        ligne = EtapeTask.objects.get(etape__plan__collecte=c, etape__ordre=2)
        self.assertEqual(ligne.task, c.tasks.get(ext_id="dwh"))
        self.assertEqual(ligne.etape.en_cas_echec, ["T_ALERTE"])

    def test_reimport_remplace_la_collecte(self):
        d = dossier_fictif(modele_fictif())
        importer(d)
        importer(d)
        self.assertEqual(Collecte.objects.count(), 1)
        self.assertEqual(Task.objects.count(), 5)

    def test_dossier_sans_orchestration(self):
        with self.assertRaises(FileNotFoundError):
            importer(tempfile.mkdtemp())


class TestEcrans(TestCase):
    def setUp(self):
        importer(dossier_fictif(modele_fictif()))

    def test_toutes_les_pages_s_ouvrent(self):
        for url in ("/", "/donnees/", "/jobs/", "/orchestration/", "/orchestration/audit/", "/lineage/"):
            r = self.client.get(url)
            self.assertEqual(r.status_code, 200, url)
            for entree in ("Accueil", "Données", "Jobs", "Orchestration", "Lineage"):
                self.assertContains(r, f">{entree}</a>")

    def test_ce_qui_est_planifie(self):
        r = self.client.get("/orchestration/")
        self.assertContains(r, "PL_NUIT")
        self.assertContains(r, "T_dwh")
        self.assertContains(r, "plus récente publiée : 0.2")   # task sur une version ancienne
        self.assertContains(r, "échec : T_ALERTE")
        self.assertContains(r, "abc123de")                      # commit court
        self.assertEqual([t.nom for t in r.context["hors_plan_planifiees"]], ["T_rec", "T_seule"])
        self.assertEqual(r.context["nb_hors_plan_manuelles"], 1)

    def test_filtre_environnement_et_projet(self):
        r = self.client.get("/orchestration/?env=REC")
        self.assertNotContains(r, "PL_NUIT")
        self.assertEqual([t.nom for t in r.context["hors_plan_planifiees"]], ["T_rec"])
        r = self.client.get("/orchestration/?projet=VENTES_DWH")
        self.assertContains(r, "PL_NUIT")
        self.assertEqual([t.nom for t in r.context["hors_plan_planifiees"]], ["T_rec"])
        r = self.client.get("/orchestration/?env=INCONNU")         # valeur inconnue : ignorée
        self.assertContains(r, "PL_NUIT")

    def test_audit_filtres(self):
        r = self.client.get("/orchestration/audit/")
        self.assertEqual(r.context["total"], Constat.objects.count())
        self.assertContains(r, "Recommandation.")
        r = self.client.get("/orchestration/audit/?regle=ORCH-03")
        self.assertEqual([g["regle"] for g in r.context["groupes"]], ["ORCH-03"])
        self.assertContains(r, "T_oubliee")
        r = self.client.get("/orchestration/audit/?gravite=erreur")
        self.assertTrue(all(g["gravite"] == "erreur" for g in r.context["groupes"]))
        r = self.client.get("/orchestration/audit/?env=REC")
        self.assertTrue(all(x.environnement == "REC" for g in r.context["groupes"] for x in g["lignes"]))

    def test_sans_collecte(self):
        Collecte.objects.all().delete()
        for url in ("/", "/orchestration/", "/orchestration/audit/"):
            self.assertContains(self.client.get(url), "Aucune collecte")


def lecture_git_fictive():
    """Branche main : J_ods modifié depuis le commit publié abc123def456, J_dwh passé en 0.2, J_fin sans commit."""
    def job(nom, dossier, version):
        return {"cle": f"job:VENTES_DWH:{dossier}/{nom}", "projet": "VENTES_DWH", "dossier": dossier, "nom": nom,
                "version": version, "versions": ["0.1", version] if version != "0.1" else ["0.1"],
                "chemin": f"VENTES_DWH/process/{dossier}/{nom}_{version}.properties",
                "dernier_commit": "fff000", "dernier_commit_date": "2026-11-01T10:00:00+01:00",
                "dernier_commit_auteur": "dev@exemple.test"}
    d = Path(tempfile.mkdtemp())
    (d / "jobs.json").write_text(json.dumps({
        "source": {"plateforme": "Git", "mode": "git", "branche": "main", "commit": "fff000",
                   "lu_le": "2026-11-30T18:00:00+00:00"},
        "jobs": [job("J_ods", "ODS", "0.1"), job("J_dwh", "DWH", "0.2"), job("J_fin", "FIN", "0.2")],
        "commits": {"abc123def456": {"trouve": True, "jobs": {
            "job:VENTES_DWH:ODS/J_ods": {"nom": "J_ods", "projet": "VENTES_DWH", "version": "0.1", "versions": ["0.1"],
                                         "chemin": "", "dans_branche": True, "modifie_depuis": True},
            "job:VENTES_DWH:DWH/J_dwh": {"nom": "J_dwh", "projet": "VENTES_DWH", "version": "0.2",
                                         "versions": ["0.1", "0.2"], "chemin": "", "dans_branche": True,
                                         "modifie_depuis": False}}}},
    }), encoding="utf-8")
    return d


class TestLienGit(TestCase):
    def test_import_git_puis_tmc(self):
        """Ordre indifférent : la lecture Git d'abord, la collecte TMC ensuite (relie à l'import)."""
        lec = importer_git(lecture_git_fictive())
        self.assertEqual(lec.jobs.count(), 3)
        c = importer(dossier_fictif(modele_fictif()))
        self.assertEqual(c.lecture_git, lec)
        a = c.artefacts.get(ext_id="ods")
        self.assertEqual((a.job_cle, a.job_methode, a.job_modifie_dans_git), ("job:VENTES_DWH:ODS/J_ods", "commit", True))
        self.assertEqual(a.job_nom_court, "ODS/J_ods")
        fin = c.artefacts.get(ext_id="fin")                      # pas de lien Git dans TMC : par nom et version
        self.assertEqual((fin.job_cle, fin.job_methode), ("job:VENTES_DWH:FIN/J_fin", "nom_version"))
        self.assertEqual(c.artefacts.get(ext_id="rec").job_raison, "aucun job de ce nom dans la branche")

    def test_ecran(self):
        c = importer(dossier_fictif(modele_fictif()))
        r = self.client.get("/orchestration/")
        self.assertContains(r, "aucune lecture importée")
        relier(c, importer_git(lecture_git_fictive()))
        r = self.client.get("/orchestration/")
        self.assertEqual((r.context["git"]["relies"], r.context["git"]["artefacts"], r.context["git"]["taux"]), (3, 4, 75))
        self.assertContains(r, "ODS/J_ods")
        self.assertContains(r, "modifié dans Git depuis la publication")
        self.assertContains(r, "plus récente publiée : 0.2")    # TMC : les deux écarts restent distincts
        self.assertContains(r, "version dans Git : 0.2")          # T_dwh déploie 0.1, Git est en 0.2
        self.assertContains(r, "non relié")
        self.assertEqual(LectureGit.objects.count(), 1)
