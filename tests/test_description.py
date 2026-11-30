"""Tests de la description de job générée sans IA (jobs/description.py), sur des contenus fictifs.

Lancer : python -m unittest discover -s tests
"""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from collecteurs.java_talend import annoter  # noqa: E402
from jobs.description import decrire, enumerer  # noqa: E402


def texte(phrase):
    """Phrase → texte brut, les noms techniques entre accents graves."""
    return "".join(f"`{x['code']}`" if isinstance(x, dict) else x for x in phrase)


def textes(d, partie):
    return [texte(p) for p in d[partie]]


CONTENU = {
    "actifs": {"tMSSqlInput": 1, "tMSSqlOutput": 2, "tMap": 2, "tJava": 1, "tFileInputDelimited": 1,
               "tRESTClient": 1, "tSendMail": 1, "INIT_JOB": 1},
    "desactives": 3, "requetes": 1,
    "tables": [{"nom": "ODS.CLIENT", "mode": "lue", "action": ""},
               {"nom": "DWH.DIM_CLIENT", "mode": "écrite", "action": "UPSERT"},
               {"nom": "DWH.LOG", "mode": "écrite", "action": "INSERT"}],
    "procedures": [{"nom": "INIT_LOGS"}, {"nom": "FIN_LOGS"}],
    "sous_jobs": [{"nom": "J_FILS", "dynamique": False}],
    "joblets": ["INIT_JOB"],
    "java": [{"parties": [{"notes": annoter('System.out.println(context.token);\nString d = "2023-01-01";')[0]}]}],
}


class TestDescription(unittest.TestCase):
    def test_ce_que_fait_le_job(self):
        d = decrire(CONTENU)
        self.assertEqual(textes(d, "fait"), [
            "Il lit la table `ODS.CLIENT` et des fichiers CSV.",
            "Il écrit dans les tables `DWH.DIM_CLIENT` et `DWH.LOG` (insertion, insertion ou mise à jour).",
            "Il appelle les procédures stockées `INIT_LOGS` et `FIN_LOGS`.",
            "Il lance le sous-job `J_FILS`.",
            "Il utilise la joblet `INIT_JOB`.",
            "Il appelle des API web et envoie des e-mails.",
            "Il contient 2 tMap et 1 bloc de code Java.",
        ])

    def test_quand_il_tourne(self):
        d = decrire(CONTENU, {"plans": [("PL_NUIT", "PROD"), ("PL_REPRISE", "PROD")],
                              "declencheurs": ["Tous les jours à 02:00"], "parents": ["SEQ_MAIN"]})
        self.assertEqual(textes(d, "quand"), [
            "Il est lancé par les plans `PL_NUIT` et `PL_REPRISE` (PROD).",
            "Une task le planifie aussi seule : tous les jours à 02:00.",
            "Il est appelé comme sous-job par `SEQ_MAIN`.",
        ])
        self.assertEqual(textes(decrire({}), "quand"),
                         ["Il n'est lancé par aucune task ni aucun autre job : jamais planifié."])

    def test_points_d_attention(self):
        d = decrire(CONTENU, documente=False)
        self.assertEqual(textes(d, "attention"), [
            "Il n'est pas documenté dans le Studio.",
            "3 composants désactivés (du code gardé mais qui ne s'exécute pas).",
            "Il affiche un secret (jeton ou mot de passe) dans la console à 1 endroit.",
            "Valeurs écrites en dur dans le Java : date (1).",
        ])

    def test_job_vide_et_requetes_seules(self):
        self.assertEqual(textes(decrire({}), "fait"),
                         ["Aucune lecture ni écriture de données repérée : job utilitaire ou d'orchestration."])
        self.assertEqual(textes(decrire({"requetes": 2}), "fait"),
                         ["Il exécute 2 requêtes SQL saisies dans le job (tables à détailler)."])

    def test_enumerer(self):
        self.assertEqual(texte(enumerer(["A", "B", "C", "D", "E"])), "`A`, `B`, `C` et 2 autres")
        self.assertEqual(texte(enumerer(["A", "A", "B"])), "`A` et `B`")


if __name__ == "__main__":
    unittest.main()
