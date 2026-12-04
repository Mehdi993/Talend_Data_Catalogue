"""Ce qui tourne fait foi (collecteurs/publication.py), sur un dépôt Git fictif."""

import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from collecteurs.git import DepotGit, collecter_git  # noqa: E402
from collecteurs.publication import appliquer, choisir, ecarts, environnement_par_defaut  # noqa: E402
from collecteurs.rapprochement import rapprocher  # noqa: E402
from test_collecteur_git import FauxDepot, item, noeud  # noqa: E402


def art(i, commit, env="REC", ws="W1", publie="2026-10-01", nom="J_A"):
    return {"id": i, "nom": nom, "projet": "VENTES_DWH", "commit": commit, "environnement": env, "workspace": ws,
            "branche": "main", "derniere_version": "0.1.0.1", "publie_le": publie, "commit_date": publie,
            "commit_auteur": "dev@exemple.fr"}


class TestChoix(unittest.TestCase):
    def test_environnement_puis_plus_recent(self):
        arts = [art("1", "c1", "DEV", publie="2026-12-01"), art("2", "c2", "REC", "W1", "2026-10-01"),
                art("3", "c3", "REC", "W2", "2026-11-01"), art("4", "c3", "REC", "W3", "2026-09-01"),
                art("5", "", "REC", publie="2026-12-02")]
        retenu, autres = choisir(arts, "REC")
        self.assertEqual((retenu["id"], [a["id"] for a in autres]), ("3", ["2"]))  # même commit c3 : pas un écart
        self.assertEqual(retenu["workspaces"], ["W2", "W3"])  # une version, publiée dans deux workspaces
        self.assertEqual(choisir(arts, "PROD"), (None, []))
        self.assertEqual(choisir(arts, None)[0]["id"], "1")  # sans environnement : le plus récent de tous

    def test_environnement_par_defaut(self):
        self.assertEqual(environnement_par_defaut([art("1", "c", "REC"), art("2", "c", "Prod")]), "Prod")
        self.assertIsNone(environnement_par_defaut([art("1", "c", "REC")]))


class TestEcarts(unittest.TestCase):
    def test_contenu_utile_seulement(self):
        ref = item(noeud("tJava", "tJava_1"), noeud("tDBOutput", "tDBOutput_1", AUTO_COMMIT="true"),
                   noeud("tLogRow", "tLogRow_1")).encode()
        pub = item(noeud("tJava", "tJava_1"), noeud("tDBOutput", "tDBOutput_1", AUTO_COMMIT="false"),
                   noeud("tLogRow", "tLogRow_1", actif=False), noeud("tDie", "tDie_1")).encode()
        self.assertEqual(ecarts(pub, ref), [
            "tDie_1 (tDie) : dans la version qui tourne, retiré de la référence",
            "tDBOutput_1 : AUTO_COMMIT modifié",
            "tLogRow_1 : désactivé dans la version qui tourne, actif dans la référence"])
        # Positions du Studio seulement : aucun écart.
        deplace = ref.replace(b'<node componentName="tJava"', b'<node componentName="tJava" posX="480" posY="96"')
        self.assertNotEqual(deplace, ref)
        self.assertEqual(ecarts(deplace, ref), [])
        self.assertEqual(ecarts(None, ref), ["fichier .item absent d'une des deux versions"])


class TestAppliquer(unittest.TestCase):
    """main a évolué après la publication : la fiche doit décrire la version publiée (sans tMap)."""

    def test_version_qui_tourne(self):
        with tempfile.TemporaryDirectory() as tmp:
            d = FauxDepot(tmp)
            d.job("ODS", "J_A", "0.1", contenu=item(noeud("tJava", "tJava_1")))
            d.job("ODS", "J_B", "0.1")
            c1 = d.commit("publiée")
            d.job("ODS", "J_A", "0.1", contenu=item(noeud("tJava", "tJava_1"), noeud("tMap", "tMap_1")))
            d.commit("évolution non publiée")
            arts = [art("a1", c1, "REC", "W1", "2026-10-01"), art("a2", c1, "DEV", publie="2026-11-01"),
                    art("b1", c1, "REC", nom="J_B")]
            lecture = collecter_git(tmp, "main", [c1], nom_depot="dwh")
            resultats, _ = rapprocher(arts, lecture)
            depot = DepotGit(tmp)
            bilan = appliquer(lecture, arts, resultats, lambda nom: depot, "REC")
            jobs = {j["nom"]: j for j in lecture["jobs"]}
            a, b = jobs["J_A"], jobs["J_B"]
            self.assertEqual(bilan, {"publies": 2, "remplaces": 1, "plusieurs": 0})
            self.assertEqual(a["contenu"]["tmaps"], 0)  # la version publiée, pas main
            self.assertEqual((a["origine"]["motif"], a["origine"]["commit"]), ("publié", c1))
            self.assertEqual(a["publication"]["ecarts"], ["tMap_1 (tMap) : dans la référence, absent de la version qui tourne"])
            self.assertEqual(a["publication"]["reference"]["branche"], "main")
            # J_B identique à main : contenu inchangé, mais on sait que c'est la version qui tourne.
            self.assertEqual((b["origine"]["motif"], b["publication"]["artefact"]["nom"]), ("référence", "J_B"))
            self.assertNotIn("ecarts", b["publication"])


if __name__ == "__main__":
    unittest.main()
