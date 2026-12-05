"""Déroulé d'un job : étapes dans l'ordre d'exécution, plomberie repliée, graphe de données avec lookup, filtre et
rejet. Job fictif construit ici (aucune donnée client)."""

import unittest
from xml.sax.saxutils import quoteattr

from outils_django import preparer as preparer_django

preparer_django()

from collecteurs.contenu_job import analyser_item  # noqa: E402
from lxml import etree  # noqa: E402

from collecteurs.deroule_job import mapping_sortie  # noqa: E402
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


def nf(type_, nom, y=0, *params):
    """Nœud dont les paramètres portent leur type de champ du Studio (field), comme dans un vrai .item."""
    p = "".join(f'<elementParameter field="{f}" name="{k}" value={quoteattr(v)}/>' for k, f, v in params)
    return (f'<node componentName="{type_}" componentVersion="0.102" posX="0" posY="{y}">'
            f'<elementParameter field="TEXT" name="UNIQUE_NAME" value="{nom}"/>'
            f'<elementParameter field="CHECK" name="ACTIVATE" value="true"/>{p}</node>')


REQUETE = '"SELECT ID, NOM\r\nFROM ODS.CLIENT\r\nWHERE DATE_MAJ > \'" + context.date_min + "\'"'
JOB_DETAIL = ('<?xml version="1.0" encoding="UTF-8"?><talendfile:ProcessType xmlns:talendfile="platform:/resource/x">'
              + nf("tMSSqlInput", "tDBInput_1", 0, ("TABLE", "DBTABLE", '"CLIENT"'), ("QUERY", "MEMO_SQL", REQUETE))
              + nf("tJavaFlex", "tJavaFlex_1", 0, ("CODE_START", "MEMO_JAVA", "int n = 0;"),
                   ("CODE_MAIN", "MEMO_JAVA", "n++;\r\nrow2.NOM = row1.NOM.trim();"),
                   ("CODE_END", "MEMO_JAVA", 'System.out.println(n + " lignes");'),
                   ("IMPORT", "MEMO_IMPORT", "import java.util.*;"))
              + nf("tMSSqlOutput", "tDBOutput_1", 0, ("TABLE", "DBTABLE", '"DWH.CLIENT"'),
                   ("DATA_ACTION", "CLOSED_LIST", "UPSERT"), ("TABLE_ACTION", "CLOSED_LIST", "NONE"))
              + nf("tJava", "tJava_1", 10, ("CODE", "MEMO_JAVA", 'context.date_min = "2026-01-01";'),
                   ("IMPORT", "MEMO_IMPORT", "import java.time.LocalDate;"))
              + nf("tFileCopy", "tFileCopy_1", 20, ("FILENAME", "FILE", 'context.dossier_in + "/clients.csv"'),
                   ("DESTINATION", "DIRECTORY", "context.dossier_archive"), ("REMOVE_FILE", "CHECK", "true"),
                   ("REPLACE_FILE", "CHECK", "false"), ("LABEL", "TEXT", "Archive"), ("COMMENT", "MEMO", ""),
                   ("FTP_PASSWORD", "PASSWORD", "secret123"), ("API_KEY", "TEXT", "cle-fictive"))
              + lien("FLOW", "tDBInput_1", "tJavaFlex_1", "row1")
              + lien("FLOW", "tJavaFlex_1", "tDBOutput_1", "row2")
              + lien("SUBJOB_OK", "tDBInput_1", "tJava_1")
              + lien("SUBJOB_OK", "tJava_1", "tFileCopy_1")
              + '</talendfile:ProcessType>').encode()


class TestDetailAuClic(unittest.TestCase):
    """Le clic sur une étape montre ce qu'elle fait : requête et code tels qu'écrits, cible et action, paramètres
    utiles des autres composants (mots de passe masqués)."""

    @classmethod
    def setUpClass(cls):
        cls.d = analyser_item(JOB_DETAIL)["deroule"]
        cls.v = preparer(cls.d)

    def detail(self, composant):
        for graphe in self.v["details"].values():
            if composant in graphe:
                return dict(graphe[composant])
        self.fail(f"{composant} sans détail au clic")

    def test_requete_telle_qu_ecrite(self):
        self.assertEqual(self.detail("tDBInput_1")["Requête"],
                         '"SELECT ID, NOM\nFROM ODS.CLIENT\nWHERE DATE_MAJ > \'" + context.date_min + "\'"')

    def test_sortie_table_et_action(self):
        d = self.detail("tDBOutput_1")
        self.assertIn("DWH.CLIENT", d["Table écrite"])
        self.assertIn("Opérations", d)

    def test_tjavaflex_en_trois_parties(self):
        d = self.detail("tJavaFlex_1")
        self.assertEqual(d["Code de début"], "int n = 0;")
        self.assertEqual(d["Code principal (chaque ligne)"], "n++;\nrow2.NOM = row1.NOM.trim();")
        self.assertEqual(d["Code de fin"], 'System.out.println(n + " lignes");')
        self.assertEqual(d["Imports"], "import java.util.*;")

    def test_tjava_code_et_imports(self):
        d = self.detail("tJava_1")
        self.assertEqual(d["Code"], 'context.date_min = "2026-01-01";')
        self.assertEqual(d["Imports"], "import java.time.LocalDate;")

    def test_parametres_utiles_et_secrets_masques(self):
        d = self.detail("tFileCopy_1")
        self.assertEqual(d["FILENAME"], 'context.dossier_in + "/clients.csv"')
        self.assertEqual(d["DESTINATION"], "context.dossier_archive")
        self.assertEqual(d["REMOVE_FILE"], "true")
        self.assertEqual(d["FTP_PASSWORD"], "(masqué)")
        self.assertEqual(d["API_KEY"], "(masqué)")
        for absent in ("REPLACE_FILE", "LABEL", "COMMENT", "UNIQUE_NAME", "ACTIVATE"):
            self.assertNotIn(absent, d)
        self.assertNotIn("secret123", str(self.v["details"]))

    def test_etape_technique_cliquable(self):
        cle = next(c for c, e in self.d["etapes"].items() if "tJava_1" in [x["id"] for x in e.get("noeuds", [])])
        self.assertIn(cle, [g["id"] for g in self.v["graphes"]])
        self.assertIn(f'data-graphe="{cle}"', str(self.v["frise"]))


def entree(nom, expression=""):
    return f'<mapperTableEntries name="{nom}" expression={quoteattr(expression)} type="id_String"/>'


TMAP_TRANSFO = ('<node componentName="tMap" componentVersion="2.1" posX="0" posY="0">'
                '<elementParameter name="UNIQUE_NAME" value="tMap_1"/><nodeData>'
                '<inputTables name="row1" lookupMode="LOAD_ONCE" matchingMode="UNIQUE_MATCH"/>'
                '<varTables name="Var">'
                + entree("PRIX", "!Relational.ISNULL(row1.PRIX) ? new BigDecimal(row1.PRIX) : null")
                + entree("TAUX", "0.2") + entree("CODE", "row1.CODE") + entree("RESERVE") + '</varTables>'
                '<outputTables name="vers_dwh">'
                + entree("ID", "row1.ID") + entree("NOM", "row1.NOM") + entree("CODE_PRODUIT", "row1.CODE")
                + entree("PRIX_TTC", "Var.PRIX.multiply(new BigDecimal(1.2))")
                + entree("TELEPHONE", 'row1.MOBILE == null ? null :\n  "+33" + row1.MOBILE')
                + entree("SOURCE", '"CRM"') + entree("DATE_CHARGE", "context.date_charge")
                + entree("COMMENTAIRE") + '</outputTables>'
                '</nodeData></node>')


class TestTransformationsTmap(unittest.TestCase):
    """Le clic sur un tMap montre ses variables et, par sortie, les colonnes calculées, renommées, constantes, vides
    et recopiées."""

    @classmethod
    def setUpClass(cls):
        job = ('<?xml version="1.0"?><talendfile:ProcessType xmlns:talendfile="platform:/resource/x">'
               + n("tMSSqlInput", "tDBInput_1", y=0, TABLE='"CLIENT"', QUERY='"SELECT * FROM ODS.CLIENT"')
               + TMAP_TRANSFO
               + n("tMSSqlOutput", "tDBOutput_1", y=0, TABLE='"DWH.CLIENT"', DATA_ACTION="INSERT")
               + lien("FLOW", "tDBInput_1", "tMap_1", "row1")
               + lien("FLOW", "tMap_1", "tDBOutput_1", "vers_dwh")
               + '</talendfile:ProcessType>').encode()
        noeuds = analyser_item(job)["deroule"]["etapes"]["tDBInput_1"]["noeuds"]
        tmap = next(x for x in noeuds if x["id"] == "tMap_1")
        cls.d = dict(tmap["details"])
        cls.m = tmap["mapping"]

    def test_bilan_de_la_sortie(self):
        self.assertIn("8 colonnes : 3 calculées, 3 recopiées (dont 1 renommée), 1 constante, 1 vide",
                      self.d["Sortie vers_dwh"])

    def test_variables(self):
        self.assertEqual(self.d["Variables"],
                         "PRIX = !Relational.ISNULL(row1.PRIX) ? new BigDecimal(row1.PRIX) : null\nTAUX = 0.2\n"
                         "CODE = row1.CODE\nRESERVE = (vide)")

    def test_mapping_complet_dans_l_ordre_du_studio(self):
        so = self.m[0]
        self.assertEqual(so["nom"], "vers_dwh")
        self.assertEqual([(c["cible"], c["type"], c["origine"], c["regle"]) for c in so["colonnes"]], [
            ("ID", "String", "row1.ID", "recopiée"),
            ("NOM", "String", "row1.NOM", "recopiée"),
            ("CODE_PRODUIT", "String", "row1.CODE", "renommée"),
            ("PRIX_TTC", "String", "Var.PRIX", "calculée"),
            ("TELEPHONE", "String", "row1.MOBILE", "calculée"),
            ("SOURCE", "String", "", "constante"),
            ("DATE_CHARGE", "String", "context.date_charge", "calculée"),
            ("COMMENTAIRE", "String", "", "vide")])
        tel = so["colonnes"][4]
        self.assertEqual(tel["expression"], 'row1.MOBILE == null ? null : "+33" + row1.MOBILE')
        self.assertEqual(so["calculs"], [])  # aucun calcul répété ici

    def test_mapping_transmis_a_la_fiche(self):
        job = ('<?xml version="1.0"?><talendfile:ProcessType xmlns:talendfile="platform:/resource/x">'
               + n("tMSSqlInput", "tDBInput_1", y=0, TABLE='"CLIENT"', QUERY='"SELECT * FROM ODS.CLIENT"')
               + TMAP_TRANSFO
               + n("tMSSqlOutput", "tDBOutput_1", y=0, TABLE='"DWH.CLIENT"', DATA_ACTION="INSERT")
               + lien("FLOW", "tDBInput_1", "tMap_1", "row1") + lien("FLOW", "tMap_1", "tDBOutput_1", "vers_dwh")
               + '</talendfile:ProcessType>').encode()
        v = preparer(analyser_item(job)["deroule"])
        self.assertEqual(len(v["mappings"]["tDBInput_1"]["tMap_1"][0]["colonnes"]), 8)


class TestMappingComplet(unittest.TestCase):
    """Les colonnes qui ont le même calcul, à leur colonne d'origine près, renvoient au même calcul numéroté ;
    aucune n'est perdue. Une sortie qui ne fait que recopier le dit en clair."""

    def sortie(self, colonnes, flux=("ods", "lk", "Var")):
        xml = "<outputTables name='out'>" + "".join(entree(nom, ex) for nom, ex in colonnes) + "</outputTables>"
        return mapping_sortie(etree.fromstring(xml), list(flux))

    def test_meme_calcul_numerote(self):
        conv = 'common.isNullOrEmpty({0}) ? new Double(0) : new Double({0}.replace(",", "."))'
        m = self.sortie([
            ["REMISE", conv.format("ods.REMISE")],
            ["MARGE", conv.format("ods.MARGE_ATELIER").replace(") ?", " ) ?")],   # espace en plus : même calcul
            ["TAUX", conv.format("ods.TAUX")],
            ["D1", 'TalendDate.parseDate("dd-MM-yyyy", ods.D1)'],
            ["D2", 'TalendDate.parseDate("dd-MM-yyyy",ods.D2)'],
            ["D3", 'TalendDate.parseDate("dd-MM-yyyy HH", ods.D3)'],               # autre format : autre calcul
            ["TOTAL", "ods.PRIX * ods.QTE"],                                        # deux sources : jamais regroupé
            ["SEUL", conv.format("lk.SEUL")],                                       # même forme, autre entrée
        ])
        self.assertEqual([(k["numero"], k["calcul"], k["colonnes"]) for k in m["calculs"]], [
            (1, 'common.isNullOrEmpty(X) ? new Double(0) : new Double(X.replace(",", "."))', 4),
            (2, 'TalendDate.parseDate("dd-MM-yyyy", X)', 2)])
        self.assertEqual({c["cible"]: c["calcul"] for c in m["colonnes"]},
                         {"REMISE": 1, "MARGE": 1, "TAUX": 1, "SEUL": 1, "D1": 2, "D2": 2, "D3": None, "TOTAL": None})
        self.assertEqual(m["colonnes"][6]["origine"], "ods.PRIX, ods.QTE")
        self.assertEqual(len(m["colonnes"]), 8)

    def test_sortie_qui_ne_fait_que_recopier(self):
        from collecteurs.deroule_job import bilan_sortie, colonnes_tmap
        xml = "<outputTables name='out'>" + entree("A", "row1.A") + entree("B", "row1.B") + "</outputTables>"
        self.assertEqual(bilan_sortie(colonnes_tmap(etree.fromstring(xml))),
                         "aucune transformation : les 2 colonnes sont recopiées telles quelles")



class TestGestionDesErreurs(unittest.TestCase):
    """Un sous-job à tLogCatcher écoute tout le job : affiché à part (« À tout moment, en cas d'erreur »), sans numéro."""
    def test_tlogcatcher_hors_sequence(self):
        xml = ('<?xml version="1.0" encoding="UTF-8"?><talendfile:ProcessType xmlns:talendfile="platform:/resource/x">'
               + n("tMSSqlInput", "tDBInput_1", y=0, TABLE='"VENTES"', QUERY='"SELECT * FROM ODS.VENTES"')
               + n("tMSSqlOutput", "tDBOutput_1", y=0, TABLE='"DWH.VENTES"', DATA_ACTION="INSERT", TABLE_ACTION="NONE")
               + n("tLogCatcher", "tLogCatcher_1", y=50)
               + n("tMSSqlOutput", "tDBOutput_2", y=50, TABLE='"AUDIT.ERREURS"', DATA_ACTION="INSERT", TABLE_ACTION="NONE")
               + lien("FLOW", "tDBInput_1", "tDBOutput_1") + lien("FLOW", "tLogCatcher_1", "tDBOutput_2", label="logs")
               + "</talendfile:ProcessType>").encode()
        d = analyser_item(xml)["deroule"]
        (ecoute,) = d["ecoute"]
        e = d["etapes"][ecoute[0]["etape"]]
        self.assertEqual((e["type"], e["titre"]), ("erreurs", "Gestion des erreurs"))
        self.assertEqual([t["nom"] for t in e["ecrites"]], ["AUDIT.ERREURS"])
        p = preparer(d)
        self.assertEqual(p["nb_etapes"], 1)                 # seule l'étape de données est numérotée
        self.assertIn("À tout moment, en cas d'erreur</span>", str(p["frise"]))


if __name__ == "__main__":
    unittest.main()
