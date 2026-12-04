"""Déroulé d'un job : étapes dans l'ordre d'exécution, plomberie repliée, graphe de données avec lookup, filtre et
rejet. Job fictif construit ici (aucune donnée client)."""

import unittest
from xml.sax.saxutils import quoteattr

from outils_django import preparer as preparer_django

preparer_django()

from collecteurs.contenu_job import analyser_item  # noqa: E402
from jobs.deroule import placer, preparer
from jobs.views import tables_par_ordre

STYLES = {"FLOW": "0", "LOOKUP": "8", "SUBJOB_OK": "1", "COMPONENT_OK": "3", "SUBJOB_ERROR": "4", "RUN_IF": "6",
          "PARALLELIZE": "13", "SYNCHRONIZE": "12", "ITERATE": "7", "REJECT": "0"}


def n(type_, nom, actif=True, y=0, **params):
    p = "".join(f'<elementParameter name="{k}" value={quoteattr(v)}/>' for k, v in params.items())
    return (f'<node componentName="{type_}" componentVersion="0.102" posX="0" posY="{y}">'
            f'<elementParameter name="UNIQUE_NAME" value="{nom}"/>'
            f'<elementParameter name="ACTIVATE" value="{"true" if actif else "false"}"/>{p}</node>')


def lien(type_, source, cible, label="row1", condition=""):
    nom = "FLOW" if type_ == "LOOKUP" else type_
    cond = f'<elementParameter name="CONDITION" value={quoteattr(condition)}/>' if condition else ""
    return (f'<connection connectorName="{nom}" lineStyle="{STYLES[type_]}" label="{label}" source="{source}" '
            f'target="{cible}">{cond}</connection>')


TMAP = ('<node componentName="tMap" componentVersion="2.1" posX="0" posY="0">'
        '<elementParameter name="UNIQUE_NAME" value="tMap_1"/><nodeData>'
        '<inputTables name="ventes" lookupMode="LOAD_ONCE" matchingMode="UNIQUE_MATCH"/>'
        '<inputTables name="produits" lookupMode="RELOAD" matchingMode="UNIQUE_MATCH" innerJoin="true">'
        '<mapperTableEntries name="CODE" expression="ventes.CODE_PRODUIT"/></inputTables>'
        '<outputTables name="vers_dwh" activateExpressionFilter="true" expressionFilter="ventes.MONTANT &gt; 0">'
        '<mapperTableEntries name="CODE" expression="ventes.CODE_PRODUIT"/></outputTables>'
        '<outputTables name="rejets" rejectInnerJoin="true"/>'
        '</nodeData></node>')

JOB = ('<?xml version="1.0" encoding="UTF-8"?><talendfile:ProcessType xmlns:talendfile="platform:/resource/x">'
       '<context name="PROD"/>'
       + n("tPrejob", "tPrejob_1", y=0)
       + n("tMSSqlConnection", "tDBConnection_1", y=0)
       + n("tFixedFlowInput", "tFixedFlowInput_1", y=10)
       + n("tMSSqlSP", "tDBSP_1", y=10, SP_NAME='"INIT_LOG"')
       + n("tMSSqlRow", "tDBRow_1", y=20, QUERY='"TRUNCATE TABLE DWH.FAIT_VENTES"')
       + n("tParallelize", "tParallelize_1", y=30)
       + n("tMSSqlInput", "tDBInput_1", y=40, TABLE='"VENTES"', QUERY='"SELECT * FROM ODS.VENTES"')
       + n("tMSSqlInput", "tDBInput_2", y=50, TABLE='"PRODUITS"', QUERY='"SELECT * FROM ODS.PRODUITS"')
       + TMAP
       + n("tMSSqlOutput", "tDBOutput_1", y=40, TABLE='"DWH.FAIT_VENTES"', DATA_ACTION="INSERT", TABLE_ACTION="NONE")
       + n("tLogRow", "tLogRow_1", y=60)
       + n("tMSSqlInput", "tDBInput_3", y=70, TABLE='"STOCK"', QUERY='"SELECT * FROM ODS.STOCK"')
       + n("tFilterRow", "tFilterRow_1", y=70)
       + n("tMSSqlOutput", "tDBOutput_2", y=70, TABLE='"DWH.STOCK"', DATA_ACTION="INSERT", TABLE_ACTION="TRUNCATE")
       + n("tMSSqlInput", "tDBInput_9", actif=False, y=90, TABLE='"VIEILLE"')
       + n("tMSSqlCommit", "tDBCommit_1", y=80)
       + n("tDie", "tDie_1", y=95)
       + lien("COMPONENT_OK", "tPrejob_1", "tDBConnection_1")
       + lien("FLOW", "tFixedFlowInput_1", "tDBSP_1")
       + lien("SUBJOB_OK", "tFixedFlowInput_1", "tDBRow_1")
       + lien("SUBJOB_OK", "tDBRow_1", "tParallelize_1")
       + lien("PARALLELIZE", "tParallelize_1", "tDBInput_1")
       + lien("PARALLELIZE", "tParallelize_1", "tDBInput_3")
       + lien("SYNCHRONIZE", "tParallelize_1", "tDBCommit_1")
       + lien("FLOW", "tDBInput_1", "tMap_1", "ventes")
       + lien("LOOKUP", "tDBInput_2", "tMap_1", "produits")
       + lien("FLOW", "tMap_1", "tDBOutput_1", "vers_dwh")
       + lien("FLOW", "tMap_1", "tLogRow_1", "rejets")
       + lien("FLOW", "tDBInput_3", "tFilterRow_1", "stock")
       + lien("FLOW", "tFilterRow_1", "tDBOutput_2", "stock_ok")
       + lien("SUBJOB_ERROR", "tDBInput_3", "tDie_1")
       + lien("FLOW", "tDBInput_9", "tDBOutput_2", "vieux")
       + '</talendfile:ProcessType>').encode()


class TestDeroule(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.c = analyser_item(JOB)
        cls.d = cls.c["deroule"]
        cls.e = cls.d["etapes"]

    def test_ordre_des_etapes(self):
        seq = self.d["sequence"]
        self.assertEqual(seq[0]["bloc"], "prejob")
        self.assertEqual([self.e[x["etape"]]["titre"] for x in seq[1:3]],
                         ["Journalisation", "Vide DWH.FAIT_VENTES"])
        parallele = seq[3]
        self.assertEqual(len(parallele["parallele"]), 2)
        self.assertEqual(self.e[parallele["parallele"][0][0]["etape"]]["titre"], "Charge DWH.FAIT_VENTES")
        self.assertEqual(self.e[seq[4]["etape"]]["titre"], "Validation (commit)")

    def test_plomberie_et_desactives(self):
        self.assertEqual(self.e["tFixedFlowInput_1"]["type"], "technique")
        self.assertEqual(self.e["tDBCommit_1"]["type"], "technique")
        self.assertEqual(self.d["desactives"], 1)
        self.assertNotIn("tDBInput_9", self.e)
        # La branche « stock » s'arrête sur erreur : le tDie n'est pas dans la séquence principale.
        self.assertTrue(self.e["tDie_1"]["sur_erreur"])
        self.assertEqual(self.e["tDBInput_3"]["erreur"], ["tDie_1"])

    def test_graphe_lookup_filtre_rejet(self):
        etape = self.e["tDBInput_1"]
        roles = {x["id"]: x["role"] for x in etape["noeuds"]}
        self.assertEqual(roles["tDBInput_2"], "lookup")
        self.assertEqual(roles["tMap_1:vers_dwh"], "filtre")
        self.assertEqual(roles["tDBOutput_1"], "cible")
        liens = {(l["de"], l["a"]): l for l in etape["liens"]}
        self.assertEqual(liens[("tDBInput_2", "tMap_1")]["genre"], "lookup")
        self.assertIn("jointure interne sur CODE", liens[("tDBInput_2", "tMap_1")]["libelle"])
        self.assertIn(("tMap_1:vers_dwh", "tDBOutput_1"), liens)
        self.assertEqual(liens[("tMap_1", "tLogRow_1")]["genre"], "rejet")
        tmap = next(x for x in etape["noeuds"] if x["id"] == "tMap_1")
        detail = dict(tmap["details"])
        self.assertIn("rechargé à chaque ligne", detail["Lookup produits"])
        self.assertIn("ventes.MONTANT > 0", detail["Sortie vers_dwh"])
        self.assertIn("rejet des lignes sans correspondance", detail["Sortie rejets"])

    def test_numerotation_et_vue_ensemble(self):
        v = preparer(self.d)
        self.assertEqual(v["numeros"], {"tDBRow_1": 1, "tDBInput_1": 2, "tDBInput_3": 3})
        self.assertEqual(v["defaut"], "ensemble")
        self.assertIn("En parallèle · 2 branches", str(v["frise"]))
        ensemble = v["details"]["ensemble"]
        self.assertIn("étape 1 (truncate)", dict(ensemble["t:DWH.FAIT_VENTES"])["Écrite par"])

    def test_matrice_etapes_tables(self):
        m = preparer(self.d)["matrice"]
        self.assertEqual([g["nom"] for g in m["groupes"]], ["DWH", "ODS"])
        noms = [c["nom"] for c in m["colonnes"]]
        fait = noms.index("DWH.FAIT_VENTES")
        codes = {l["num"]: l["cases"][fait]["code"] for l in m["lignes"]}
        self.assertEqual(codes, {1: "E", 2: "E", 3: ""})  # vidée à l'étape 1, chargée à l'étape 2
        produits = noms.index("ODS.PRODUITS")
        self.assertIn("lue en lookup", m["lignes"][1]["cases"][produits]["titre"])
        self.assertIn("vidée (TRUNCATE)", m["lignes"][0]["cases"][fait]["titre"])
        self.assertFalse(m["proposee"])  # petit job : la liste des tables suffit

    def test_prefixe_commun_retire(self):
        from jobs.deroule import _prefixe
        self.assertEqual(_prefixe(["CROSS_PIAZ_BI_FAIT_VN", "CROSS_PIAZ_BI_FAIT_VO", "CROSS_PIAZ_BI_VNWVER"]),
                         "CROSS_PIAZ_BI_")
        self.assertEqual(_prefixe(["VENTES"]), "")
        self.assertEqual(_prefixe(["DIM_A", "FAIT_B"]), "")

    def test_regles_du_deroule(self):
        from jobs.analyse import constats_deroule
        # Job fictif : la table est vidée deux fois (B09), et deux branches parallèles écrivent et lisent la même
        # table (R10).
        etape = lambda ecrites=(), lues=(): {"ecrites": list(ecrites), "lues": list(lues)}
        t = lambda nom, comp, action="": {"nom": nom, "composant": comp, "action": action}
        d = {"etapes": {"a": etape([t("DWH.F", "tDBRow_1", "truncate")]),
                        "b": etape([t("DWH.F", "tDBOutput_1", "vidée puis insertion")]),
                        "c": etape([t("DWH.G", "tDBOutput_2", "insertion")], [t("DWH.F", "tDBInput_3")])},
             "sequence": [{"etape": "a"}, {"parallele": [[{"etape": "b"}], [{"etape": "c"}]], "etape": "p"}]}
        regles = {x["regle"]: x for x in constats_deroule(d)}
        self.assertEqual(regles["B09"]["detail"], "DWH.F")
        self.assertEqual(regles["B09"]["composants"], ["tDBOutput_1", "tDBRow_1"])
        self.assertEqual(regles["R10"]["detail"], "DWH.F")
        self.assertEqual(regles["R10"]["composants"], ["tDBInput_3", "tDBOutput_1"])
        self.assertEqual(constats_deroule(self.d), [])  # le job de test vide puis charge : schéma normal

    def test_placement_en_colonnes(self):
        etape = self.e["tDBInput_1"]
        noeuds, liens, largeur, hauteur = placer(etape["noeuds"], etape["liens"])
        x = {n["id"]: n["x"] for n in noeuds}
        self.assertLess(x["tDBInput_1"], x["tMap_1"])
        self.assertLess(x["tMap_1"], x["tMap_1:vers_dwh"])
        self.assertLess(x["tMap_1:vers_dwh"], x["tDBOutput_1"])
        self.assertEqual(x["tDBInput_2"], x["tDBInput_1"])  # le lookup juste avant le tMap
        self.assertTrue(all(l["d"].startswith("M") for l in liens))

    def test_une_ligne_par_table_dans_l_ordre(self):
        v = preparer(self.d)
        lignes = tables_par_ordre(self.c["tables"], self.d, v)
        fait = next(g for g in lignes if g["nom"].endswith("FAIT_VENTES"))
        self.assertEqual([(o["num"], o["libelle"]) for o in fait["ops"]],
                         [(1, "vidée (TRUNCATE)"), (2, "insertion")])
        stock = next(g for g in lignes if g["nom"].endswith("DWH.STOCK"))
        self.assertEqual(stock["ops"][0]["libelle"], "vidée puis insertion")


class TestMemoireTampon(unittest.TestCase):
    def test_lookup_sur_memoire_nomme_par_sa_source(self):
        job = ('<?xml version="1.0"?><talendfile:ProcessType xmlns:talendfile="platform:/resource/x">'
               + n("tMSSqlInput", "tDBInput_1", y=0, TABLE='"DIM_CLIENT"', QUERY='"SELECT * FROM DWH.DIM_CLIENT"')
               + n("tHashOutput", "tHashOutput_1", y=0)
               + n("tMSSqlInput", "tDBInput_2", y=10, TABLE='"VENTES"', QUERY='"SELECT * FROM ODS.VENTES"')
               + n("tHashInput", "tHashInput_1", y=20, LINK_WITH="true", LIST="tHashOutput_1")
               + TMAP.replace('name="produits"', 'name="clients"')
               + n("tMSSqlOutput", "tDBOutput_1", y=10, TABLE='"DWH.FAIT"', DATA_ACTION="INSERT")
               + lien("FLOW", "tDBInput_1", "tHashOutput_1")
               + lien("SUBJOB_OK", "tDBInput_1", "tDBInput_2")
               + lien("FLOW", "tDBInput_2", "tMap_1", "ventes")
               + lien("LOOKUP", "tHashInput_1", "tMap_1", "clients")
               + lien("FLOW", "tMap_1", "tDBOutput_1", "vers_dwh")
               + '</talendfile:ProcessType>').encode()
        d = analyser_item(job)["deroule"]
        self.assertEqual(d["etapes"]["tDBInput_1"]["titre"], "Met en mémoire DWH.DIM_CLIENT")
        lookup = next(x for x in d["etapes"]["tDBInput_2"]["noeuds"] if x["id"] == "tHashInput_1")
        self.assertEqual((lookup["role"], lookup["titre"]), ("lookup", "mémoire DWH.DIM_CLIENT"))
        # Vue d'ensemble : l'étape 1 écrit la mémoire, l'étape 2 la lit en lookup.
        ens = preparer(d)["details"]["ensemble"]["t:mémoire DWH.DIM_CLIENT"]
        self.assertEqual(dict(ens), {"Nom": "mémoire DWH.DIM_CLIENT", "Écrite par": "étape 1",
                                     "Lue par": "étape 2 · lookup"})


if __name__ == "__main__":
    unittest.main()
