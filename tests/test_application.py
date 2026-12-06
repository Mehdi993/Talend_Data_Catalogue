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
from collecteurs.java_talend import annoter  # noqa: E402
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

    def test_schema_du_plan_sequence_et_parallele(self):
        r = self.client.get("/orchestration/")
        self.assertContains(r, 'class="frise-plan"')
        self.assertContains(r, "Tous les jours à 02:00")
        self.assertContains(r, "Fin du plan")
        self.assertNotContains(r, "frise-tasks parallele")      # deux étapes d'une seule task : séquence
        # Étape 2 avec deux tasks lancées ensemble : barres de parallèle.
        m = modele_fictif()
        m["plans"][0]["etapes"][1]["tasks"].append({"id": "seule", "nom": "T_seule", "artefact": "J_fin", "version": "0.2"})
        m["plans"][0]["etapes"][1]["mode"] = "parallèle"
        importer(dossier_fictif(m))
        r = self.client.get("/orchestration/")
        self.assertContains(r, "frise-tasks parallele", count=1)
        self.assertContains(r, "2 tasks en parallèle")
        self.assertContains(r, "aussi planifiée seule")          # T_seule a sa propre planification (ORCH-05)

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


def bloc_java_fictif():
    code = "// calcul\noutput_row.MONTANT = input_row.PRIX * input_row.QTE;\nSystem.out.println(context.api_token);"
    notes, resume = annoter(code)
    return {"composant": "tJavaRow_1", "type": "tJavaRow", "libelle": "<b>__UNIQUE_NAME__</b> Calcul du montant",
            "imports": [], "parties": [{"partie": "code par ligne", "code": code, "notes": notes, "resume": resume}]}


def lecture_git_fictive():
    """Branche main : J_ods modifié depuis le commit publié abc123def456, J_dwh passé en 0.2, J_fin sans commit."""
    def job(nom, dossier, version, **contenu):
        return {"cle": f"job:VENTES_DWH:{dossier}/{nom}", "projet": "VENTES_DWH", "dossier": dossier, "nom": nom,
                "version": version, "versions": ["0.1", version] if version != "0.1" else ["0.1"],
                "chemin": f"VENTES_DWH/process/{dossier}/{nom}_{version}.properties",
                "dernier_commit": "fff000", "dernier_commit_date": "2026-11-01T10:00:00+01:00",
                "dernier_commit_auteur": "dev@exemple.test", "objectif": f"Charge {nom}",
                "contenu": {"composants": 5, "desactives": 1, "blocs_java": 1, "tmaps": 1, "types": {"tMap": 1},
                            "joblets": [], "sous_jobs": [], "procedures": [], "tables": [], "requetes": 0, **contenu}}
    d = Path(tempfile.mkdtemp())
    (d / "images").mkdir()
    (d / "images" / "0123456789abcdef0123.png").write_bytes(b"\x89PNG\r\n\x1a\nfictif")
    ods = job("J_ods", "ODS", "0.1")
    ods["images"] = [{"nom": "process", "fichier": "0123456789abcdef0123.png", "largeur": 800, "hauteur": 400},
                     {"nom": "tMap_1", "fichier": "fedcba9876543210fedc.png", "largeur": 300, "hauteur": 200}]
    (d / "jobs.json").write_text(json.dumps({
        "source": {"plateforme": "Git", "mode": "git", "branche": "main", "commit": "fff000",
                   "lu_le": "2026-11-30T18:00:00+00:00"},
        "jobs": [ods,
                 job("J_dwh", "DWH", "0.2", joblets=["INIT_JOB"],
                     sous_jobs=[{"nom": "J_calcul", "id": "_x", "projet": "VENTES_DWH", "dynamique": False,
                                 "composant": "tRunJob_1", "cle": "job:VENTES_DWH:DWH/J_calcul"}],
                     procedures=[{"nom": "MAJ_LOGS", "composant": "tDBSP_1"}],
                     tables=[{"nom": "DWH.FAIT_VENTES", "mode": "écrite", "composant": "tDBOutput_1",
                              "action": "INSERT"}],
                     java=[bloc_java_fictif()]),
                 job("J_calcul", "DWH", "0.1"),
                 job("J_vieux", "OLD", "0.1",
                     sous_jobs=[{"nom": "J_mort", "id": "_m", "projet": "VENTES_DWH", "dynamique": False,
                                 "composant": "tRunJob_1", "cle": "job:VENTES_DWH:OLD/J_mort"}]),
                 job("J_mort", "OLD", "0.1"), job("J_fin", "FIN", "0.2")],
        "commits": {"abc123def456": {"trouve": True, "jobs": {
            "job:VENTES_DWH:ODS/J_ods": {"nom": "J_ods", "projet": "VENTES_DWH", "version": "0.1", "versions": ["0.1"],
                                         "chemin": "", "dans_branche": True, "modifie_depuis": True},
            "job:VENTES_DWH:DWH/J_dwh": {"nom": "J_dwh", "projet": "VENTES_DWH", "version": "0.2",
                                         "versions": ["0.1", "0.2"], "chemin": "", "dans_branche": True,
                                         "modifie_depuis": False}}}},
    }), encoding="utf-8")
    return d


class TestUneSeuleLectureGit(TestCase):
    """L'import remplace la lecture précédente en entier : pas de doublons, un job retiré de Git disparaît."""
    def test_import_remplace(self):
        from jobs.models import Job, LectureGit
        importer_git(lecture_git_fictive())
        d = Path(tempfile.mkdtemp())
        src = json.loads((lecture_git_fictive() / "jobs.json").read_text(encoding="utf-8"))
        src["jobs"] = src["jobs"][1:]                     # un job supprimé dans Git entre les deux collectes
        src["source"]["lu_le"] = "2099-01-01T00:00:00+00:00"
        (d / "jobs.json").write_text(json.dumps(src), encoding="utf-8")
        lec = importer_git(d)
        self.assertEqual((lec.remplacees, LectureGit.objects.count()), (1, 1))
        self.assertEqual(Job.objects.count(), 5)
        self.assertEqual(Job.objects.values("cle").distinct().count(), 5)


class TestDetailDuJobAPart(TestCase):
    """Le déroulé et le Java (le lourd) sont rangés à part : les listes ne les lisent pas, la fiche si."""
    def test_import_range_le_detail(self):
        from jobs.importeur import separer
        c, d = separer({"tables": [], "java": [{"composant": "tJava_1"}],
                        "deroule": {"etapes": {"a": {"ecrites": [{"nom": "T", "composant": "x", "action": "truncate"},
                                                                 {"nom": "T", "composant": "y", "action": "clear"}]}},
                                    "sequence": [{"etape": "a"}]}})
        self.assertEqual(sorted(d), ["deroule", "java"])
        self.assertNotIn("deroule", c)
        self.assertEqual([x["regle"] for x in c["constats_deroule"]], ["B09"])   # calculée une fois, à l'import

    def test_fiche_lit_le_detail(self):
        from jobs.models import Job
        importer_git(lecture_git_fictive())
        j = next(x for x in Job.objects.all() if x.detail)
        self.assertFalse(set(j.contenu) & {"deroule", "java"})
        r = self.client.get(f"/jobs/{j.cle}/")
        for k, v in j.detail.items():
            self.assertEqual(r.context["c"][k], v)


class TestHistoriqueDesCollectes(TestCase):
    """Chaque import ajoute un résumé à l'historique ; la page compare une collecte à la précédente."""
    def test_deux_collectes_comparees(self):
        from jobs.models import HistoriqueGit
        importer_git(lecture_git_fictive())
        d = Path(tempfile.mkdtemp())
        src = json.loads((lecture_git_fictive() / "jobs.json").read_text(encoding="utf-8"))
        retire = src["jobs"].pop(0)["nom"]                       # supprimé entre les deux collectes
        src["jobs"][0]["dernier_commit"] = "f" * 40              # modifié
        src["jobs"][0]["description"] = src["jobs"][0]["objectif"] = ""
        src["jobs"][0]["contenu"]["constats"] = []
        src["jobs"].append({**src["jobs"][1], "cle": "job:VENTES_DWH:NOUVEAU", "nom": "J_NOUVEAU"})  # ajouté
        src["source"]["lu_le"] = "2099-01-01T00:00:00+00:00"
        src["source"]["version_outil"] = "abc1234"
        (d / "jobs.json").write_text(json.dumps(src), encoding="utf-8")
        importer_git(d)
        self.assertEqual(HistoriqueGit.objects.count(), 2)
        r = self.client.get("/historique/")
        c = r.context["comparaison"]
        self.assertEqual((c["ajoutes"]["noms"], c["supprimes"]["noms"]), (["J_NOUVEAU"], [retire]))
        self.assertEqual(c["modifies"]["noms"], [src["jobs"][0]["nom"]])
        self.assertFalse(c["meme_outil"])                        # version de l'outil inconnue pour la première
        self.assertIn("D01", [x["regle"] for x in c["regles"]])  # description retirée : D01 apparaît
        self.assertContains(r, "affichée")
        # Réimporter la même collecte, par un autre chemin, ne crée pas de doublon dans l'historique.
        importer_git(d.resolve())
        self.assertEqual(HistoriqueGit.objects.count(), 2)


class TestLienGit(TestCase):
    def test_import_git_puis_tmc(self):
        """Ordre indifférent : la lecture Git d'abord, la collecte TMC ensuite (relie à l'import)."""
        lec = importer_git(lecture_git_fictive())
        self.assertEqual(lec.jobs.count(), 6)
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


class TestEcransJobs(TestCase):
    def setUp(self):
        importer_git(lecture_git_fictive())
        importer(dossier_fictif(modele_fictif()))

    def test_liste_quand_il_tourne(self):
        r = self.client.get("/jobs/")
        statuts = {l["job"].nom: l["statut"] for l in r.context["lignes"]}
        # J_mort n'est appelé que par J_vieux, jamais planifié : il ne tourne pas non plus.
        self.assertEqual(statuts, {"J_ods": "plan", "J_dwh": "plan", "J_calcul": "sous_job", "J_vieux": "jamais",
                                   "J_mort": "jamais", "J_fin": "task"})
        self.assertContains(r, "appelé seulement par des jobs jamais planifiés")
        self.assertContains(r, "PL_NUIT")
        self.assertContains(r, "jamais planifié")
        self.assertContains(r, "modifié dans Git depuis la publication")
        r = self.client.get("/jobs/?statut=jamais")
        self.assertEqual([l["job"].nom for l in r.context["lignes"]], ["J_mort", "J_vieux"])
        r = self.client.get("/jobs/?q=calcul")
        self.assertEqual([l["job"].nom for l in r.context["lignes"]], ["J_calcul"])
        r = self.client.get("/jobs/?env=REC")                     # REC n'exécute aucun de ces jobs
        self.assertEqual({l["job"].nom: l["statut"] for l in r.context["lignes"]}["J_ods"], "jamais")

    def test_fiche_resume(self):
        r = self.client.get("/jobs/job:VENTES_DWH:DWH/J_dwh/")
        self.assertEqual(r.status_code, 200)
        for texte in ("Charge J_dwh", "T_dwh", "PL_NUIT", "INIT_JOB", "MAJ_LOGS", "DWH.FAIT_VENTES", "J_calcul"):
            self.assertContains(r, texte)
        self.assertContains(r, "Description générée automatiquement")
        self.assertContains(r, "Il est lancé par le plan")
        self.assertContains(r, "affiche un secret")
        r = self.client.get("/jobs/job:VENTES_DWH:DWH/J_calcul/")
        self.assertContains(r, "Appelé comme sous-job")
        self.assertEqual(self.client.get("/jobs/job:VENTES_DWH:RIEN/J_x/").status_code, 404)

    def test_fiabilite_du_lineage(self):
        r = self.client.get("/jobs/")
        niveaux = {n: nb for n, _, nb in r.context["par_fiabilite"]}
        self.assertEqual(sum(niveaux.values()), len(r.context["lignes"]))
        r = self.client.get("/jobs/?lineage=complet")
        self.assertTrue(all(l["fiabilite"]["niveau"] == "complet" for l in r.context["lignes"]))
        self.assertEqual(len(r.context["lignes"]), niveaux["complet"])
        r = self.client.get("/jobs/job:VENTES_DWH:DWH/J_dwh/")
        self.assertIn(r.context["fiabilite"]["niveau"], ("complet", "partiel", "non fiable"))
        self.assertContains(r, "lineage " + r.context["fiabilite"]["niveau"])

    def test_orchestration_mene_a_la_fiche(self):
        self.assertContains(self.client.get("/orchestration/"), 'href="/jobs/job:VENTES_DWH:ODS/J_ods/"')

    def test_images_du_studio(self):
        # Plus d'onglet Flux : l'ancien lien mène au Résumé, qui montre l'image du job ; la fenêtre de mapping d'un
        # tMap s'ouvre depuis son bloc dans le déroulé (images_mapping, lu par deroule.js).
        r = self.client.get("/jobs/job:VENTES_DWH:ODS/J_ods/?onglet=flux")
        self.assertEqual(r.context["onglet"], "resume")
        self.assertNotContains(r, "onglet=flux")
        self.assertContains(r, 'src="/jobs/image/0123456789abcdef0123.png"')
        self.assertIn("tMap_1", r.context["images_mapping"])
        r = self.client.get("/jobs/image/0123456789abcdef0123.png")
        self.assertEqual((r.status_code, r["Content-Type"]), (200, "image/png"))
        self.assertTrue(b"".join(r.streaming_content).startswith(b"\x89PNG"))
        r.close()
        for mauvais in ("fedcba9876543210fedc.png", "..%2Fjobs.json", "jobs.json"):   # absente, chemin, autre fichier
            self.assertIn(self.client.get(f"/jobs/image/{mauvais}").status_code, (301, 404), mauvais)  # jamais servi
        self.assertEqual(self.client.get("/jobs/job:VENTES_DWH:DWH/J_dwh/").context["images_mapping"], {})

    def test_onglet_analyse_et_note(self):
        # J_ods : modifié dans Git depuis la publication → R08 (alerte), seul constat : 96/100, A.
        r = self.client.get("/jobs/job:VENTES_DWH:ODS/J_ods/?onglet=analyse")
        self.assertEqual([x["regle"] for x in r.context["analyse"]["constats"]], ["R08"])
        self.assertEqual((r.context["analyse"]["score"], r.context["analyse"]["lettre"]), (96, "A"))
        self.assertContains(r, "Version déployée différente de Git")
        self.assertContains(r, "Correction.")
        r = self.client.get("/jobs/")
        notes = {l["job"].nom: l["analyse"]["lettre"] for l in r.context["lignes"]}
        self.assertEqual(notes["J_ods"], "A")
        r = self.client.get("/jobs/?note=E")
        self.assertEqual(r.context["lignes"], [])

    def test_analyse_du_projet(self):
        r = self.client.get("/jobs/analyse/")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.context["nb"], 6)
        self.assertEqual([c["categorie"] for c in r.context["categories"]],
                         ["Performance", "Fiabilité", "Sécurité", "Bonnes pratiques", "Documentation"])
        self.assertEqual(sum(x["nb"] for x in r.context["repartition"]), 6)
        self.assertContains(r, "Comprendre les notes A à E")
        self.assertContains(r, "Performance : ce qui ralentit les jobs")
        self.assertEqual(self.client.get("/jobs/analyse/?tournent=1").context["nb"], 4)   # J_vieux et J_mort exclus
        r = self.client.get("/jobs/?regle=R08")
        self.assertEqual([l["job"].nom for l in r.context["lignes"]], ["J_ods"])

    def test_recherche_globale(self):
        r = self.client.get("/recherche/?q=fait")
        self.assertEqual([g["nom"] for g in r.context["groupes"]], ["Tables"])
        self.assertContains(r, "<mark>FAIT</mark>")                     # terme surligné, sans tenir compte de la casse
        self.assertContains(r, "écrite par")
        r = self.client.get("/recherche/?q=maj_logs")
        self.assertEqual(r.context["groupes"][0]["nom"], "Procédures stockées")
        r = self.client.get("/recherche/?q=J_")
        jobs = r.context["groupes"][0]
        self.assertEqual(jobs["nom"], "Jobs")
        self.assertEqual([e["tourne"] for e in jobs["elements"]][:1], [True])   # les jobs qui tournent d abord
        self.assertEqual(self.client.get("/recherche/?q=PL_NUIT").context["groupes"][0]["nom"], "Plans")
        self.assertEqual(self.client.get("/recherche/?q=x").context["groupes"], [])  # au moins deux caractères
        self.assertContains(self.client.get("/recherche/?q=<script>"), "&lt;script&gt;")  # échappé

    def test_accueil_signaux(self):
        r = self.client.get("/")
        self.assertEqual((r.context["jobs"]["total"], r.context["jobs"]["tournent"], r.context["jobs"]["R08"]), (6, 4, 1))
        for texte in ("À regarder en priorité", "regle=S01", "regle=R08", "statut=jamais", "regle=ORCH-03"):
            self.assertContains(r, texte)
        r = self.client.get("/jobs/?statut=tournent")
        self.assertEqual(len(r.context["lignes"]), 4)


class TestTablesReliees(TestCase):
    """D2 : tables citées par les jobs reliées à la base ; job qui ne touche qu'un schéma exclu masqué."""
    def setUp(self):
        d = Path(tempfile.mkdtemp()) / "jobs.json"
        src = json.loads((lecture_git_fictive() / "jobs.json").read_text(encoding="utf-8"))

        def table(schema, nom, mode="écrite"):
            return {"nom": nom, "mode": mode, "composant": "tDBOutput_1", "action": "INSERT", "schema": schema,
                    "table": nom, "origine_schema": "composant", "confiance": "résolu"}
        for j in src["jobs"]:
            j["contenu"]["tables"] = {"J_dwh": [table("DWH", "FAIT_VENTES"), table("ODS", "DISPARUE", "lue")],
                                      "J_fin": [table("SAS", "EXPORT_FIN")],
                                      "J_vieux": [table("SAS", "VIEUX"), table("DWH", "FAIT_VENTES", "lue")]
                                      }.get(j["nom"], [])
        d.write_text(json.dumps(src), encoding="utf-8")
        importer_git(d.parent)
        from donnees.importeur import importer_base
        export = Path(tempfile.mkdtemp()) / "metadata.json"
        export.write_text(json.dumps({
            "metadata_version": "1.0", "database_engine": "SQL_SERVER", "database_name": "VENTES_REC",
            "database_collation": "French_CI_AS", "extraction_date_utc": "2026-12-01T10:00:00Z",
            "schemas": [{"schema_name": "DWH", "objects": [{"object_name": "FAIT_VENTES", "object_type": "TABLE"}]},
                        {"schema_name": "AUDIT", "objects": [{
                            "object_name": "MAJ_LOGS", "object_type": "PROCEDURE", "source_code_status": "AVAILABLE",
                            "sql_definition": "CREATE PROCEDURE AUDIT.MAJ_LOGS @job varchar(50) AS\r\nUPDATE AUDIT.LOGS SET a = 1",
                            "parameters": [{"ordinal_position": 1, "parameter_name": "@job", "native_data_type": "varchar",
                                            "declared_string_length": 50}]}]}]}),
            encoding="utf-8")
        importer_base(export, "VENTES", ["SAS"])

    def test_job_masque_et_tables_reliees(self):
        noms = {l["job"].nom for l in self.client.get("/jobs/").context["lignes"]}
        self.assertNotIn("J_fin", noms)      # ne touche que SAS : masqué
        self.assertIn("J_vieux", noms)       # SAS et DWH : gardé
        r = self.client.get("/jobs/job:VENTES_DWH:DWH/J_dwh/")
        liens = {t["table"]: t["lien"] for t in r.context["tables"]}
        self.assertEqual(liens["FAIT_VENTES"]["cle"], "table:VENTES.DWH.FAIT_VENTES")
        self.assertEqual(liens["DISPARUE"]["statut"], "absente de la base")
        self.assertContains(r, "DWH.FAIT_VENTES")

    def test_page_donnees_et_fiche_table(self):
        r = self.client.get("/donnees/")
        noms = {l["o"].nom: l for l in r.context["lignes"]}
        self.assertEqual(noms["FAIT_VENTES"]["ecrit"], 1)   # J_dwh l'écrit ; J_vieux la lit
        self.assertEqual(noms["FAIT_VENTES"]["lu"], 1)
        self.assertContains(r, "SQL Server")
        self.assertEqual([l["o"].nom for l in self.client.get("/donnees/?signal=sans_index").context["lignes"]],
                         ["FAIT_VENTES"])
        self.assertContains(self.client.get("/donnees/table:VENTES.DWH.FAIT_VENTES/"), "aucun index")
        from donnees.views import requete_lecture
        from types import SimpleNamespace
        o = SimpleNamespace(schema="DWH", nom="FAIT_VENTES")
        self.assertEqual(requete_lecture(o, [{"column_name": "ID"}, {"column_name": "MONTANT TTC"}], "SQL_SERVER"),
                         "SELECT\n    [ID],\n    [MONTANT TTC]\nFROM [DWH].[FAIT_VENTES];")
        self.assertEqual(requete_lecture(o, [], "POSTGRESQL"), 'SELECT\n    *\nFROM "DWH"."FAIT_VENTES";')
        self.assertEqual(self.client.get("/donnees/?signal=vues").context["lignes"], [])  # aucune vue dans l'export fictif
        r = self.client.get("/donnees/?signal=absentes")
        self.assertEqual([(a["schema"], a["nom"]) for a in r.context["lignes_absentes"]], [("ODS", "DISPARUE")])
        r = self.client.get("/donnees/table:VENTES.DWH.FAIT_VENTES/")
        self.assertEqual(r.status_code, 200)
        self.assertEqual([u["l"]["job"].nom for u in r.context["ecrivent"]], ["J_dwh"])
        self.assertEqual([u["l"]["job"].nom for u in r.context["lisent"]], ["J_vieux"])
        self.assertEqual(self.client.get("/donnees/table:VENTES.DWH.INCONNUE/").status_code, 404)
        # La fiche job et la recherche mènent à la fiche table.
        self.assertContains(self.client.get("/jobs/job:VENTES_DWH:DWH/J_dwh/"), "/donnees/table:VENTES.DWH.FAIT_VENTES/")
        self.assertContains(self.client.get("/recherche/?q=fait_v"), "/donnees/table:VENTES.DWH.FAIT_VENTES/")


    def test_procedures(self):
        # J_dwh appelle MAJ_LOGS (tDBSP_1) : la fiche job mène à la fiche de la procédure, qui cite le job.
        r = self.client.get("/jobs/job:VENTES_DWH:DWH/J_dwh/")
        self.assertContains(r, 'href="/donnees/procedure:VENTES.AUDIT.MAJ_LOGS/"')
        r = self.client.get("/donnees/procedure:VENTES.AUDIT.MAJ_LOGS/")
        self.assertEqual([u["l"]["job"].nom for u in r.context["appels"]], ["J_dwh"])
        self.assertContains(r, "UPDATE AUDIT.LOGS")
        self.assertContains(r, "varchar(50)")
        r = self.client.get("/donnees/?signal=routines")
        self.assertEqual([x["o"].nom for x in r.context["lignes_routines"]], ["MAJ_LOGS"])
        self.assertEqual(r.context["routines_absentes"], [])
        self.assertContains(self.client.get("/recherche/?q=maj_lo"), 'href="/donnees/procedure:VENTES.AUDIT.MAJ_LOGS/"')


class TestReglesAvecLaBase(TestCase):
    """P02 (lookup chargé en mémoire sur une grosse table) et D03 (table écrite sans description) : règles qui
    croisent le job avec l'export de la base, calculées à l'affichage."""
    def setUp(self):
        d = Path(tempfile.mkdtemp()) / "jobs.json"
        src = json.loads((lecture_git_fictive() / "jobs.json").read_text(encoding="utf-8"))

        def table(nom, mode, composant):
            return {"nom": nom, "mode": mode, "composant": composant, "action": "INSERT" if mode == "écrite" else "",
                    "schema": "DWH", "table": nom, "origine_schema": "composant", "confiance": "résolu"}
        for j in src["jobs"]:
            if j["nom"] == "J_dwh":
                j["contenu"]["tables"] = [table("CLIENT", "lue", "tDBInput_2"), table("PRODUIT", "lue", "tDBInput_3"),
                                          table("PETITE", "lue", "tDBInput_4"),
                                          table("FAIT_VENTES", "écrite", "tDBOutput_1"),
                                          table("FAIT_DECRIT", "écrite", "tDBOutput_2")]
                j["contenu"]["lookups"] = [
                    {"mapping": "tMap_1", "entree": "clients", "mode": "LOAD_ONCE", "composant": "tDBInput_2", "where": False},
                    {"mapping": "tMap_1", "entree": "produits", "mode": "LOAD_ONCE", "composant": "tDBInput_3", "where": True},
                    {"mapping": "tMap_1", "entree": "petite", "mode": "LOAD_ONCE", "composant": "tDBInput_4", "where": False}]
        d.write_text(json.dumps(src), encoding="utf-8")
        importer_git(d.parent)
        from donnees.importeur import importer_base

        def t(nom, lignes, description=""):
            return {"object_name": nom, "object_type": "TABLE", "estimated_row_count": lignes, "description": description}
        export = Path(tempfile.mkdtemp()) / "metadata.json"
        export.write_text(json.dumps({
            "metadata_version": "1.0", "database_engine": "SQL_SERVER", "database_name": "VENTES_REC",
            "database_collation": "French_CI_AS", "extraction_date_utc": "2026-12-01T10:00:00Z",
            "schemas": [{"schema_name": "DWH", "objects": [
                t("CLIENT", 12_400_000), t("PRODUIT", 8_000_000), t("PETITE", 900), t("FAIT_VENTES", 10),
                t("FAIT_DECRIT", 10, "Ventes décrites")]}]}), encoding="utf-8")
        importer_base(export, "VENTES", [])

    def test_lookup_sur_grosse_table_et_tables_sans_description(self):
        r = self.client.get("/jobs/job:VENTES_DWH:DWH/J_dwh/?onglet=analyse")
        regles = {c["regle"]: c for c in r.context["analyse"]["constats"]}
        # PRODUIT est lue avec un WHERE, PETITE est petite : seule CLIENT est signalée.
        self.assertEqual(regles["P02"]["detail"], "tMap_1 ← DWH.CLIENT (12 400 000 lignes)")
        self.assertEqual(regles["D03"]["detail"], "DWH.FAIT_VENTES")
        # La liste des jobs donne la même note que la fiche.
        ligne = next(l for l in self.client.get("/jobs/").context["lignes"] if l["job"].nom == "J_dwh")
        self.assertEqual(ligne["analyse"]["score"], r.context["analyse"]["score"])
        # La base a des descriptions : pas de remarque générale.
        self.assertEqual(self.client.get("/jobs/analyse/").context["remarques"], [])

    def test_base_sans_aucune_description_remarque_generale(self):
        from donnees.models import LectureBase
        LectureBase.objects.get().objets.update(description="")
        r = self.client.get("/jobs/job:VENTES_DWH:DWH/J_dwh/?onglet=analyse")
        self.assertNotIn("D03", {c["regle"] for c in r.context["analyse"]["constats"]})
        page = self.client.get("/jobs/analyse/")
        self.assertEqual([x["regle"] for x in page.context["remarques"]], ["D03"])
        self.assertContains(page, "Aucune des 5 tables de la base importée")


class TestConventionDeduite(TestCase):
    """B07 sans convention déclarée : remarque générale par projet Talend ; rien si le client a mis « jobs = [] »."""
    def test_remarque(self):
        from types import SimpleNamespace as N
        from jobs.analyse import remarques_projet
        jobs = [N(nom=f"J_ODS_T{i}", projet="VENTES") for i in range(8)] + [
            N(nom=n, projet="VENTES") for n in ("j_ods_a", "JOB_X1", "JOB_X2", "JOB_X3", "Copy_of_J_ODS_T1", "API")]
        (r,) = remarques_projet(None, N(conventions=None), jobs)
        self.assertEqual(r["titre"], "Convention de nommage constatée, non déclarée")
        self.assertEqual(r["detail"], "Les noms de jobs commencent par J_ (9 jobs, dont 1 écrit j_) ou JOB_ (3 jobs) : "
                                      "12 jobs sur 14 (86 %). 2 débuts de noms différents coexistent. À l'écart : "
                                      "1 nom de copie ou d'essai et 1 autre nom hors convention.")
        self.assertEqual(remarques_projet(None, N(conventions={"jobs": [], "projets": {}}), jobs), [])


class TestDonneesSansBase(TestCase):
    def test_page_vide(self):
        self.assertContains(self.client.get("/donnees/"), "Aucune base importée")



class TestEcranLineage(TestCase):
    """L2 : J_dwh lit ODS.VENTES et écrit DWH.FAIT_VENTES et AUDIT.LOGS (schéma technique) ; la vue DWH.V_CA lit
    DWH.FAIT_VENTES."""
    def setUp(self):
        d = Path(tempfile.mkdtemp()) / "jobs.json"
        src = json.loads((lecture_git_fictive() / "jobs.json").read_text(encoding="utf-8"))

        def table(schema, nom, mode):
            return {"nom": nom, "mode": mode, "composant": "tDBOutput_1", "action": "INSERT", "schema": schema,
                    "table": nom, "origine_schema": "composant", "confiance": "résolu"}
        for j in src["jobs"]:
            j["contenu"]["tables"] = [table("ODS", "VENTES", "lue"), table("DWH", "FAIT_VENTES", "écrite"),
                                      table("AUDIT", "LOGS", "écrite")] if j["nom"] == "J_dwh" else []
        d.write_text(json.dumps(src), encoding="utf-8")
        importer_git(d.parent)
        importer(dossier_fictif(modele_fictif()))
        from donnees.importeur import importer_base
        colonne = lambda n, i, pk=False: {"column_name": n, "ordinal_position": i, "native_data_type": "int",
                                          "is_primary_key": pk}
        export = Path(tempfile.mkdtemp()) / "metadata.json"
        export.write_text(json.dumps({
            "metadata_version": "1.0", "database_engine": "SQL_SERVER", "database_name": "VENTES_REC",
            "database_collation": "French_CI_AS", "extraction_date_utc": "2026-12-01T10:00:00Z",
            "schemas": [{"schema_name": "ODS", "objects": [{"object_name": "VENTES", "object_type": "TABLE",
                                                            "columns": [colonne("MONTANT", 1), colonne("ID", 2, True)]}]},
                        {"schema_name": "DWH", "objects": [
                            {"object_name": "FAIT_VENTES", "object_type": "TABLE", "columns": [colonne("ID", 1, True)]},
                            {"object_name": "V_CA", "object_type": "VIEW", "dependencies": [
                                {"referenced_schema": "DWH", "referenced_object": "FAIT_VENTES"}]}]},
                        {"schema_name": "AUDIT", "objects": [{"object_name": "LOGS", "object_type": "TABLE"}]}]}),
            encoding="utf-8")
        importer_base(export, "VENTES", [], ["AUDIT"])

    def test_lineage_des_tables(self):
        r = self.client.get("/lineage/")
        self.assertEqual([l["o"].nom for l in r.context["lignes"]][:1], ["FAIT_VENTES"])   # la plus reliée d'abord
        r = self.client.get("/lineage/?table=table:VENTES.DWH.FAIT_VENTES")
        d = r.context["donnees"]
        self.assertEqual({b["nom"]: b["couche"] for b in d["blocs"]}, {"FAIT_VENTES": 0, "VENTES": -1, "V_CA": 1})
        self.assertEqual(sorted((l["nature"], [j["nom"] for j in l["jobs"]]) for l in d["liens"]),
                         [("job", ["J_dwh"]), ("vue", [])])
        self.assertEqual(r.context["nb_masques"], 0)
        ventes = next(b for b in d["blocs"] if b["nom"] == "VENTES")
        self.assertEqual([c["n"] for c in ventes["colonnes"]], ["ID", "MONTANT"])          # clé primaire en tête
        self.assertContains(r, 'src="/static/donnees/lineage.js?v=')
        # AUDIT.LOGS : masquée par défaut, affichée sur demande.
        r = self.client.get("/lineage/?table=table:VENTES.ODS.VENTES&sens=aval")
        self.assertEqual({b["nom"] for b in r.context["donnees"]["blocs"]}, {"VENTES", "FAIT_VENTES", "V_CA"})
        self.assertEqual(r.context["nb_masques"], 1)
        r = self.client.get("/lineage/?table=table:VENTES.ODS.VENTES&sens=aval&techniques=1")
        self.assertIn("LOGS", {b["nom"] for b in r.context["donnees"]["blocs"]})
        self.assertEqual([l["o"].nom for l in self.client.get("/lineage/?q=v_c").context["lignes"]], ["V_CA"])
        # La fiche table mène au lineage.
        self.assertContains(self.client.get("/donnees/table:VENTES.DWH.FAIT_VENTES/"),
                            "/lineage/?table=table%3AVENTES.DWH.FAIT_VENTES")

    def test_dependances_de_donnees(self):
        # J_dwh écrit DWH.FAIT_VENTES ; J_calcul lit la vue DWH.V_CA construite dessus ; J_fin lit AUDIT.LOGS
        # (schéma technique : ne relie pas les jobs).
        from jobs.models import Job
        for nom, tables in (("J_calcul", [{"nom": "V_CA", "mode": "lue", "schema": "DWH", "table": "V_CA"}]),
                            ("J_fin", [{"nom": "LOGS", "mode": "lue", "schema": "AUDIT", "table": "LOGS"}])):
            j = Job.objects.get(nom=nom)
            j.contenu = {**j.contenu, "tables": [{**t, "composant": "tDBInput_1", "confiance": "résolu"} for t in tables]}
            j.save()
        r = self.client.get("/jobs/job:VENTES_DWH:DWH/J_dwh/")
        aval = r.context["dep_cotes"][1][1]
        self.assertEqual([(x["job"].nom, [(t["nom"], t.get("via")) for t in x["tables"]]) for x in aval],
                         [("J_calcul", [("DWH.V_CA", "DWH.FAIT_VENTES")])])
        self.assertEqual(aval[0]["statut"], "sous_job")
        self.assertContains(r, "Dépendances de données")
        self.assertContains(r, "/donnees/table:VENTES.DWH.V_CA/")
        amont = self.client.get("/jobs/job:VENTES_DWH:DWH/J_calcul/").context["dep_cotes"][0][1]
        self.assertEqual([x["job"].nom for x in amont], ["J_dwh"])
        self.assertEqual(self.client.get("/lineage/jobs/").status_code, 404)   # l'onglet Jobs du lineage est retiré

    def test_seulement_les_jobs_qui_tournent(self):
        # J_vieux, jamais planifié, lit ODS.VENTES et écrit DWH.FAIT_VENTES : son lien n'apparaît qu'avec « tous=1 ».
        from jobs.models import Job
        j = Job.objects.get(nom="J_vieux")
        j.contenu = {**j.contenu, "tables": [
            {"nom": "VENTES", "mode": "lue", "schema": "ODS", "table": "VENTES", "composant": "in", "confiance": "résolu"},
            {"nom": "V_CA", "mode": "écrite", "schema": "DWH", "table": "V_CA", "composant": "out", "confiance": "résolu"}]}
        j.save()
        noms = lambda url: {(l["de"].split(".")[-1], l["vers"].split(".")[-1])
                            for l in self.client.get(url).context["donnees"]["liens"] if l["jobs"]}
        self.assertEqual(noms("/lineage/?table=table:VENTES.ODS.VENTES&sens=aval"), {("VENTES", "FAIT_VENTES")})
        self.assertEqual(noms("/lineage/?table=table:VENTES.ODS.VENTES&sens=aval&tous=1"),
                         {("VENTES", "FAIT_VENTES"), ("VENTES", "V_CA")})

    def test_fichier_dans_le_lineage(self):
        # J_dwh lit ODS.VENTES et un fichier CSV déposé, et écrit DWH.FAIT_VENTES (lineage par le flux).
        from jobs.models import Job
        j = Job.objects.get(nom="J_dwh")
        t = lambda schema, nom, mode, comp, **x: {"nom": nom, "mode": mode, "schema": schema, "table": nom,
                                                  "composant": comp, "confiance": "résolu", **x}
        j.contenu = {**j.contenu, "flux": True,
                     "tables": [t("ODS", "VENTES", "lue", "in_v"), t("DWH", "FAIT_VENTES", "écrite", "out_f", amont=["in_v", "in_csv"])],
                     "ressources": [{"type": "fichier", "mode": "lue", "composant": "in_csv", "motif": "D:/in/ventes_*.csv",
                                     "format": "CSV", "colonnes": [{"n": "MONTANT", "t": "BigDecimal"}], "confiance": "déduit"}]}
        j.save()
        r = self.client.get("/lineage/?table=table:VENTES.DWH.FAIT_VENTES&sens=amont")
        blocs = {b["nom"]: b for b in r.context["donnees"]["blocs"]}
        self.assertEqual(blocs["ventes_*.csv"]["type"], "fichier")
        self.assertEqual(blocs["ventes_*.csv"]["schema"], "FICHIER · CSV")
        self.assertEqual(blocs["ventes_*.csv"]["colonnes"][0]["n"], "MONTANT")
        liens = {(l["de"], l["vers"]) for l in r.context["donnees"]["liens"]}
        self.assertIn(("fichier:d:/in/ventes_*.csv", "table:VENTES.DWH.FAIT_VENTES"), liens)
        r = self.client.get("/lineage/?table=fichier:d:/in/ventes_*.csv&sens=aval")      # départ : le fichier
        self.assertEqual({b["nom"] for b in r.context["donnees"]["blocs"]}, {"ventes_*.csv", "FAIT_VENTES", "V_CA"})
        # La recherche du Lineage ne propose que des tables et des vues (option A, choix de Mehdi).
        self.assertEqual(self.client.get("/lineage/?q=ventes_").context["lignes"], [])

    def test_onglet_fichiers_et_api(self):
        # J_dwh lit un CSV (avec sa structure), le copie vers l'archive, et appelle une API.
        from jobs.models import Job
        j = Job.objects.get(nom="J_dwh")
        r = lambda mode, comp, motif, fmt, cols=(), type_="fichier": {
            "type": type_, "mode": mode, "composant": comp, "motif": motif, "format": fmt, "confiance": "déduit",
            "colonnes": [{"n": c, "t": "String"} for c in cols], "expression": "", **({"amont": []} if mode == "écrite" else {})}
        j.contenu = {**j.contenu, "flux": True, "ressources": [
            r("lue", "copie", "D:/in/ventes_*.csv", "copie"), r("écrite", "copie", "D:/archive/ventes_*.csv", "copie"),
            r("lue", "in_csv", "D:/in/ventes_*.csv", "CSV", ["MONTANT", "DATE"]),
            r("lue", "api", "https://api.exemple.test/v1", "GET", ["body"], "api")]}
        j.save()
        # L'ancien onglet « Fichiers et API » mène au Résumé : fichiers et API sont avec les tables.
        rep = self.client.get("/jobs/job:VENTES_DWH:DWH/J_dwh/?onglet=fichiers")
        self.assertEqual(rep.context["onglet"], "resume")
        self.assertNotContains(rep, "onglet=fichiers")
        self.assertEqual([(x["composant"], x["mode"]) for x in rep.context["ressources"]],
                         [("api", "lue"), ("in_csv", "lue"), ("copie", "lue"), ("copie", "écrite")])
        fichiers = {g["nom"]: g for g in rep.context["tables_ordre"] if g.get("ressource")}
        self.assertEqual([o["libelle"] for o in fichiers["D:/in/ventes_*.csv"]["ops"]], ["lu", "copié"])
        self.assertEqual(fichiers["D:/in/ventes_*.csv"]["t"]["format"], "CSV")   # le composant qui lit, pas la copie
        self.assertTrue(fichiers["D:/archive/ventes_*.csv"]["copie"])
        self.assertEqual(fichiers["https://api.exemple.test/v1"]["mode"], "lu")
        self.assertContains(rep, "D:/archive/ventes_*.csv")
        self.assertContains(rep, "2 colonnes")
        # Dans le lineage, la copie vers l'archive n'apparaît pas, et le fichier garde la structure du tFileInput.
        from donnees.views import graphe_du_perimetre
        from donnees.models import LectureBase
        from noyau.perimetre import perimetre_de
        from django.test import RequestFactory
        g = graphe_du_perimetre(perimetre_de(RequestFactory().get("/")), LectureBase.derniere())
        self.assertNotIn("fichier:d:/archive/ventes_*.csv", g.ressources)
        self.assertEqual([c["n"] for c in g.ressources["fichier:d:/in/ventes_*.csv"]["colonnes"]], ["MONTANT", "DATE"])


class TestHoraires(TestCase):
    """Journée type : heures de lancement déduites des exécutions prévues (heure de Paris)."""

    def test_heures_et_jours(self):
        from orchestration.importeur import horaires
        # Du lundi 30/11 au dimanche 06/12/2026, 07:00 UTC = 08:00 à Paris ; un lancement le samedi à 21:30 UTC.
        dates = [f"2026-12-0{j}T07:00:00Z" for j in range(1, 7)] + ["2026-11-30T07:00:00Z", 1796506200000]
        self.assertEqual(horaires(dates, "Europe/Paris"),
                         [{"heure": "08:00", "jours": [0, 1, 2, 3, 4, 5, 6]}, {"heure": "22:30", "jours": [5]}])
        self.assertEqual(horaires(["pas une date", None], "Europe/Paris"), [])

    def test_ecran_horaires(self):
        m = modele_fictif()
        m["prochaines_executions"] = [{"type": "plan", "id": "pl1", "nom": "PL_NUIT", "date": d + "T01:00:00Z"}
                                      for d in ("2026-11-30", "2026-12-01", "2026-12-02", "2026-12-03", "2026-12-04")]
        importer(dossier_fictif(m))
        r = self.client.get("/orchestration/horaires/")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.context["heures"][2]["nb"], 1)            # 01:00 UTC = 02:00 à Paris
        self.assertContains(r, "02:00")
        self.assertContains(r, "PL_NUIT")
        self.assertContains(r, "du lundi au vendredi")
        self.assertEqual(r.context["plus_chargee"]["heure"], 2)

    def test_environnements_lus_dans_tmc(self):
        """Les environnements viennent de la collecte, quels que soient leurs noms : rien n'est écrit en dur."""
        m = modele_fictif()
        m["environnements"].append({"id": "e3", "nom": "QA_EUROPE", "defaut": False})
        m["plans"][0]["horaires"] = [{"heure": "02:00", "jours": list(range(7)), "frequence": "tous les jours"}]
        m["plans"].append(dict(m["plans"][0], cle="orch:tmc:QA_EUROPE:plan:pl9", id="pl9", nom="PL_QA",
                               environnement="QA_EUROPE", horaires=[{"heure": "06:30", "jours": [0], "frequence": "le lundi"}]))
        importer(dossier_fictif(m))
        r = self.client.get("/orchestration/horaires/")
        self.assertContains(r, '<option value="QA_EUROPE"')
        self.assertEqual(r.context["nb_avec_heure"], 2)
        r = self.client.get("/orchestration/horaires/?env=QA_EUROPE")
        self.assertEqual([v["nom"] for v in r.context["voies"]], ["PL_QA"])
        self.assertContains(r, "le lundi")
        r = self.client.get("/orchestration/horaires/?env=REC")      # environnement sans plan ni task planifiés
        self.assertContains(r, "Aucun plan ni aucune task planifiés dans l")

    def test_tasks_planifiees_dans_la_frise(self):
        """Une task qui a sa propre planification figure dans la frise, à côté des plans."""
        m = modele_fictif()
        m["plans"][0]["horaires"] = [{"heure": "02:00", "jours": list(range(7)), "frequence": "tous les jours"}]
        seule = next(t for t in m["tasks"] if t["id"] == "seule")
        seule["horaires"] = [{"heure": "06:15", "jours": list(range(7)), "frequence": "tous les jours"}]
        ods = next(t for t in m["tasks"] if t["id"] == "ods")       # dans PL_NUIT et planifiée seule
        ods["horaires"] = [{"heure": "01:00", "jours": [5], "frequence": "le samedi"}]
        importer(dossier_fictif(m))
        r = self.client.get("/orchestration/horaires/")
        self.assertEqual([(v["type"], v["nom"]) for v in r.context["voies"]],
                         [("task", "T_ods"), ("plan", "PL_NUIT"), ("task", "T_seule")])
        self.assertEqual((r.context["nb_plans_heure"], r.context["nb_tasks_heure"], r.context["nb_doubles"]), (1, 2, 1))
        self.assertContains(r, "aussi lancée par un plan")
        self.assertEqual(r.context["heures"][6]["nb"], 1)

    def test_collecte_sans_heures(self):
        importer(dossier_fictif(modele_fictif()))
        r = self.client.get("/orchestration/horaires/")
        self.assertContains(r, "Aucune heure de lancement")
