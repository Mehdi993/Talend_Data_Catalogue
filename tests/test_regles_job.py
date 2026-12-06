"""Tests des règles d'analyse d'un job (collecteurs/regles_job.py) sur des jobs fictifs, résultat attendu exact.

Lancer : python -m unittest discover -s tests
"""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from collecteurs.contenu_job import analyser_item  # noqa: E402
from collecteurs.regles_job import note  # noqa: E402


def n(type_, nom, actif=True, **params):
    p = "".join(f'<elementParameter name="{k.replace("__", ":")}" value="{v}"/>' for k, v in params.items())
    return (f'<node componentName="{type_}" componentVersion="0.1x"><elementParameter name="UNIQUE_NAME" value="{nom}"/>'
            f'<elementParameter name="ACTIVATE" value="{"true" if actif else "false"}"/>{p}</node>')


def lien(type_, source, cible):
    return f'<connection connectorName="{type_}" source="{source}" target="{cible}"/>'


def job(*morceaux, contexte=()):
    ctx = "".join(f'<contextParameter name="{c}" value="x"/>' for c in contexte)
    return ('<P xmlns:t="x">' + "".join(morceaux) + (f'<context name="Default">{ctx}</context>' if ctx else "")
            + "</P>").encode()


Q = "&quot;"
MAUVAIS = job(
    n("tMSSqlConnection", "tDBConnection_1", HOST=f"{Q}srv-sql01{Q}", DBNAME="context.base", PASS="enc:system.key:xyz"),
    n("tMSSqlInput", "tDBInput_1", USE_EXISTING_CONNECTION="true", QUERY=f"{Q}SELECT * FROM T WHERE d = '{Q} + context.d + {Q}'{Q}"),
    n("tLogRow", "tLogRow_1"),
    n("tFlowToIterate", "tFlowToIterate_1"),
    n("tMSSqlOutput", "tDBOutput_1", USE_EXISTING_CONNECTION="true", DIE_ON_ERROR="false", COMMIT_EVERY="100"),
    n("tSortRow", "tSortRow_1"),
    n("tRunJob", "tRunJob_1", DIE_ON_CHILD_ERROR="false"),
    n("tFileInputDelimited", "tFileInputDelimited_1", FILENAME=f"{Q}D:/flux/clients.csv{Q}"),
    n("tJavaRow", "tJavaRow_1", CODE="output_row.D = TalendDate.parseDate(&quot;yyyy&quot;, input_row.D);&#xA;"
      "try { x(); } catch (Exception e) {}&#xA;System.out.println(context.token);"),
    n("tJava", "tJava_9", actif=False),
    lien("FLOW", "tDBInput_1", "tLogRow_1"), lien("FLOW", "tLogRow_1", "tSortRow_1"),
    lien("FLOW", "tSortRow_1", "tFlowToIterate_1"), lien("ITERATE", "tFlowToIterate_1", "tDBOutput_1"),
    contexte=("d", "token", "jamais_lue"))

PROPRE = job(
    n("tPrejob", "tPrejob_1", LABEL="Ouverture"),
    n("tMSSqlConnection", "tDBConnection_1", LABEL="Connexion DWH", **{"PROPERTY__PROPERTY_TYPE": "REPOSITORY"},
      HOST="context.h", PASS="context.p"),
    n("tMSSqlInput", "tDBInput_1", LABEL="Clients", USE_EXISTING_CONNECTION="true", QUERY=f"{Q}SELECT id FROM C{Q}"),
    n("tMSSqlOutput", "tDBOutput_1", LABEL="Dim client", USE_EXISTING_CONNECTION="true", DIE_ON_ERROR="true"),
    n("tMSSqlClose", "tDBClose_1", LABEL="Fermeture"), n("tDie", "tDie_1", LABEL="Arrêt"),
    n("tContextDump", "tContextDump_1", LABEL="Trace du contexte", HIDE_PASSWORD="true"),   # pas un mot de passe
    lien("FLOW", "tDBInput_1", "tDBOutput_1"),
    contexte=("h", "p"))


class TestRegles(unittest.TestCase):
    def test_job_qui_cumule_les_defauts(self):
        c = analyser_item(MAUVAIS)["constats"]
        self.assertEqual([x["regle"] for x in c],
                         ["R01", "S01", "B01", "B02", "P06", "R03", "R04", "R06", "R09", "S02", "S03",
                          "B03", "B06", "B08", "P01", "P03", "P04", "P05", "R05"])
        par = {x["regle"]: x for x in c}
        self.assertEqual(par["P06"]["composants"], ["tDBOutput_1"])               # base dans une boucle
        self.assertEqual(par["P05"]["composants"], ["tLogRow_1"])                 # tLogRow au milieu du flux
        self.assertEqual(par["B02"]["detail"], "filename, host")
        self.assertEqual(par["S01"]["detail"], "1 chiffré(s) « enc: », 0 en clair")
        self.assertEqual(par["B08"]["detail"], "1 sur 3 : jamais_lue")
        self.assertEqual(par["B06"]["detail"], "pas de tPrejob et aucune fermeture (Close ou Commit)")
        # 2 erreurs, 9 alertes, 8 infos : 100 - 16 - 36 - 8 = 40, soit D.
        self.assertEqual(note(c), {"score": 40, "lettre": "D", "plafond": ""})

    def test_job_propre(self):
        c = analyser_item(PROPRE)["constats"]
        self.assertEqual(c, [])
        self.assertEqual(note(c), {"score": 100, "lettre": "A", "plafond": ""})

    def test_un_constat_par_regle_et_par_job(self):
        """Dix composants désactivés = un seul constat R03 (4 points), pas dix."""
        c = analyser_item(job(*[n("tJava", f"tJava_{i}", actif=False) for i in range(10)]))["constats"]
        self.assertEqual([(x["regle"], len(x["composants"])) for x in c], [("R03", 10)])
        self.assertEqual(note(c)["score"], 96)

    def test_bornes_des_lettres(self):
        def avec(*gravites):
            return [{"gravite": g} for g in gravites]
        self.assertEqual(note(avec("erreur", "info", "info"))["lettre"], "A")          # 90
        self.assertEqual(note(avec("erreur", "erreur", "erreur", "info"))["lettre"], "B")  # 75
        self.assertEqual(note(avec(*["erreur"] * 13))["score"], 0)                       # jamais négatif

    def test_erreur_de_securite_plafonne_a_d(self):
        """Un mot de passe dans le job (S01) : D au mieux, même sans autre défaut (décision du 05/12/2026)."""
        s01 = {"regle": "S01", "categorie": "Sécurité", "gravite": "erreur"}
        self.assertEqual(note([s01]), {"score": 59, "lettre": "D",
                                       "plafond": "note plafonnée à D : erreur de sécurité (S01)"})
        # Une alerte de sécurité ne plafonne pas ; une note déjà plus basse reste telle quelle.
        self.assertEqual(note([{"regle": "S02", "categorie": "Sécurité", "gravite": "alerte"}])["lettre"], "A")
        self.assertEqual(note([s01] + [{"gravite": "erreur"}] * 6)["score"], 44)


class TestRejetsEtJavaMuet(unittest.TestCase):
    """R02 : lignes en erreur ignorées sans trace ; D02 : code Java sans aucun commentaire."""

    @staticmethod
    def regles(*morceaux):
        return {c["regle"]: c for c in analyser_item(job(*morceaux))["constats"]}

    def test_lecture_sans_arret_ni_rejet(self):
        r = self.regles(n("tFileInputDelimited", "tFileInputDelimited_1", DIE_ON_ERROR="false"),
                        n("tExtractJSONFields", "tExtractJSONFields_1", DIE_ON_ERROR="false"),
                        n("tLogRow", "tLogRow_1"), lien("REJECT", "tExtractJSONFields_1", "tLogRow_1"),
                        n("tMSSqlRow", "tDBRow_1", DIE_ON_ERROR="false"),
                        n("tMSSqlOutput", "tDBOutput_1", DIE_ON_ERROR="false"),   # sortie base : R04, pas R02
                        n("tFileInputExcel", "tFileInputExcel_1", DIE_ON_ERROR="true"))
        self.assertEqual(r["R02"]["composants"], ["tDBRow_1", "tFileInputDelimited_1"])
        self.assertIn("R04", r)

    def test_sortie_de_rejet_du_tmap_reliee_a_rien(self):
        tmap = ('<node componentName="tMap"><elementParameter name="UNIQUE_NAME" value="tMap_1"/><nodeData>'
                '<inputTables name="row1"/><outputTables name="ok"/><outputTables name="rejets" reject="true"/>'
                '<outputTables name="sans_jointure" rejectInnerJoin="true"/></nodeData></node>')
        r = self.regles(tmap, n("tLogRow", "tLogRow_1"),
                        '<connection connectorName="FLOW" label="rejets" source="tMap_1" target="tLogRow_1"/>')
        self.assertEqual(r["R02"]["detail"], "sortie de rejet reliée à rien : tMap_1.sans_jointure")

    def test_java_sans_explication(self):
        code = "&#xA;".join(f"int a{i} = {i};" for i in range(5))
        r = self.regles(n("tJava", "tJava_1", CODE=code),
                        n("tJava", "tJava_2", CODE="// Calcule les bornes du chargement&#xA;" + code),
                        n("tJava", "tJava_3", CODE="//------------&#xA;" + code),         # trait : pas une explication
                        n("tJava", "tJava_4", CODE="int seul = 1;"))                          # trop court
        self.assertEqual(r["D02"]["composants"], ["tJava_1", "tJava_3"])
        self.assertEqual(r["D02"]["detail"], "tJava_1 (5 lignes), tJava_3 (5 lignes)")


class TestLookupsPourP02(unittest.TestCase):
    def test_lookups_enregistres_a_la_collecte(self):
        tmap = ('<node componentName="tMap"><elementParameter name="UNIQUE_NAME" value="tMap_1"/><nodeData>'
                '<inputTables name="row1"/><inputTables name="clients" lookupMode="LOAD_ONCE"/>'
                '<inputTables name="tarifs" lookupMode="RELOAD"/></nodeData></node>')
        c = analyser_item(job(
            n("tMSSqlInput", "tDBInput_1"), tmap,
            n("tMSSqlInput", "tDBInput_2", QUERY=f"{Q}SELECT * FROM DWH.CLIENT{Q}"),
            n("tMSSqlInput", "tDBInput_3", QUERY=f"{Q}SELECT * FROM DWH.TARIF WHERE actif = 1{Q}"),
            '<connection connectorName="FLOW" label="row1" source="tDBInput_1" target="tMap_1"/>',
            '<connection connectorName="FLOW" label="clients" source="tDBInput_2" target="tMap_1"/>',
            '<connection connectorName="FLOW" label="tarifs" source="tDBInput_3" target="tMap_1"/>'))
        self.assertEqual(c["lookups"], [
            {"mapping": "tMap_1", "entree": "clients", "mode": "LOAD_ONCE", "composant": "tDBInput_2", "where": False},
            {"mapping": "tMap_1", "entree": "tarifs", "mode": "RELOAD", "composant": "tDBInput_3", "where": True}])


class TestJavaDuplique(unittest.TestCase):
    """B05 : le même bloc Java (5 lignes de code au moins, à la mise en forme et aux commentaires près) dans
    plusieurs jobs ; jobs fictifs."""

    INIT = ('String d = new SimpleDateFormat("yyyyMMdd").format(new Date());\n'
            'globalMap.put("d", d);\n'
            'Integer id = Integer.parseInt(d);\n'
            'globalMap.put("id", id);\n'
            'System.out.println("url : http://x");\n')

    @staticmethod
    def job(nom, *codes):
        return {"cle": f"P/{nom}", "nom": nom, "contenu": {"constats": [], "java": [
            {"composant": f"tJava_{i}", "parties": [{"partie": "code", "code": c}]} for i, c in enumerate(codes, 1)]}}

    def test_code_normalise(self):
        from collecteurs.regles_job import code_normalise
        code = 'a  =  1; // commentaire\n/* bloc\n sur deux lignes */\n\nString u = "http://x"; /* fin */'
        self.assertEqual(code_normalise(code), ["a = 1;", 'String u = "http://x";'])

    def test_bloc_copie_dans_plusieurs_jobs(self):
        from collecteurs.regles_job import constats_java_duplique
        copie = "// copie\n" + self.INIT.replace("\n", "\n\n").replace("(d)", "( d )")  # mise en forme différente
        jobs = [self.job("J_A", self.INIT), self.job("J_B", self.INIT.replace("\n", "  \n\n")),
                self.job("J_C", self.INIT, "x = 1;\n" * 2), self.job("J_D", "int seul = 1;\n" * 6)]
        self.assertEqual(constats_java_duplique(jobs), 1)
        b05 = [c for c in jobs[0]["contenu"]["constats"] if c["regle"] == "B05"][0]
        self.assertEqual(b05["composants"], ["tJava_1"])
        self.assertEqual(b05["detail"], "tJava_1 (5 lignes) : même code dans 2 autres jobs (J_B, J_C)")
        self.assertEqual(jobs[3]["contenu"]["constats"], [])  # bloc unique : pas de constat
        # Un espace de plus à l'intérieur d'une instruction change le code : ce n'est plus le même bloc.
        self.assertEqual(constats_java_duplique([self.job("J_A", self.INIT), self.job("J_E", copie)]), 0)

    def test_petit_bloc_ignore(self):
        from collecteurs.regles_job import constats_java_duplique
        petit = "context.a = 1;\ncontext.b = 2;\n"
        self.assertEqual(constats_java_duplique([self.job("J_A", petit), self.job("J_B", petit)]), 0)



def sortie(nom, table, action="INSERT", **params):
    return n("tMSSqlOutput", nom, TABLE=f"{Q}{table}{Q}", DB_SCHEMA=f"{Q}DWH{Q}", DATA_ACTION=action, **params)


class TestReprise(unittest.TestCase):
    """R16 (job non relançable) et R17 (écriture non transactionnelle)."""

    def regles(self, *morceaux):
        return {c["regle"]: c for c in analyser_item(job(*morceaux))["constats"] if c["regle"] in ("R16", "R17")}

    def test_insertion_seule_non_relancable_et_sorties_separees(self):
        r = self.regles(n("tMSSqlInput", "tDBInput_1"), sortie("tDBOutput_1", "VENTE"), sortie("tDBOutput_2", "CLIENT"),
                        lien("FLOW", "tDBInput_1", "tDBOutput_1"), lien("FLOW", "tDBInput_1", "tDBOutput_2"))
        self.assertEqual(r["R16"]["detail"], "DWH.CLIENT, DWH.VENTE")
        self.assertEqual((r["R17"]["gravite"], r["R17"]["detail"]),
                         ("alerte", "sortie avec sa propre connexion : tDBOutput_1, tDBOutput_2"))

    def test_table_videe_avant_ou_journal(self):
        r = self.regles(sortie("tDBOutput_1", "VENTE", TABLE_ACTION="TRUNCATE"),
                        n("tMSSqlRow", "tDBRow_1", QUERY=f"{Q}DELETE FROM DWH.CLIENT WHERE d = 1{Q}"),
                        sortie("tDBOutput_2", "CLIENT"), sortie("tDBOutput_3", "JOB_LOG"),
                        n("tLogCatcher", "tLogCatcher_1"), sortie("tDBOutput_4", "SUIVI"),
                        lien("FLOW", "tLogCatcher_1", "tDBOutput_4"))
        self.assertNotIn("R16", r)
        self.assertEqual(r["R17"]["gravite"], "info")   # relançable : une relance répare l'écriture partielle
        self.assertEqual(r["R17"]["composants"], ["tDBOutput_1", "tDBOutput_2"])   # journaux exclus

    def test_mise_a_jour_puis_insertion_relancable(self):
        r = self.regles(sortie("tDBOutput_1", "VENTE", "UPDATE"), sortie("tDBOutput_2", "VENTE"))
        self.assertNotIn("R16", r)

    def test_procedure_appelee_a_verifier(self):
        r = self.regles(sortie("tDBOutput_1", "VENTE"), n("tMSSqlSP", "tDBSP_1", SP_NAME=f"{Q}PURGE_VENTE{Q}"))
        self.assertEqual(r["R16"]["detail"],
                         "DWH.VENTE ; à vérifier : le job appelle une procédure stockée, qui peut vider la table")

    def test_une_connexion_partagee_sans_auto_commit(self):
        r = self.regles(n("tMSSqlConnection", "tDBConnection_1", AUTO_COMMIT="false"),
                        sortie("tDBOutput_1", "A", "UPDATE", USE_EXISTING_CONNECTION="true", CONNECTION="tDBConnection_1"),
                        sortie("tDBOutput_2", "B", "INSERT_OR_UPDATE", USE_EXISTING_CONNECTION="true",
                               CONNECTION="tDBConnection_1"))
        self.assertEqual(r, {})

    def test_auto_commit(self):
        r = self.regles(n("tMSSqlConnection", "tDBConnection_1", AUTO_COMMIT="true"),
                        sortie("tDBOutput_1", "A", "UPDATE", USE_EXISTING_CONNECTION="true", CONNECTION="tDBConnection_1"),
                        sortie("tDBOutput_2", "B", "UPDATE", USE_EXISTING_CONNECTION="true", CONNECTION="tDBConnection_1"))
        self.assertEqual(r["R17"]["detail"], "connexion en auto-commit : tDBConnection_1")


if __name__ == "__main__":
    unittest.main()


def tmap(nom, *lookups):
    """tMap fictif : un flux principal puis des lookups (mode, jointure)."""
    entrees = '<inputTables name="main"/>' + "".join(
        f'<inputTables name="lk{i}" lookupMode="{m}" matchingMode="{j}"/>' for i, (m, j) in enumerate(lookups))
    return (f'<node componentName="tMap" componentVersion="2.1"><elementParameter name="UNIQUE_NAME" value="{nom}"/>'
            f'<elementParameter name="LABEL" value="Mapping"/><nodeData>{entrees}</nodeData></node>')


LENT = job(
    tmap("tMap_1", ("RELOAD", "UNIQUE_MATCH")),
    tmap("tMap_2", ("LOAD_ONCE", "ALL_ROWS")),
    tmap("tMap_3", *[("LOAD_ONCE", "UNIQUE_MATCH")] * 5),
    n("tMSSqlOutput", "tDBOutput_1", LABEL="Upsert", HOST="context.h", DATA_ACTION="INSERT_OR_UPDATE", DIE_ON_ERROR="true"),
    n("tMSSqlOutput", "tDBOutput_2", LABEL="Maj", HOST="context.h", DATA_ACTION="UPDATE", USE_BATCH_SIZE="false",
      DIE_ON_ERROR="true"),
    n("tDie", "tDie_1", LABEL="Arrêt"))


class TestPerformance(unittest.TestCase):
    def test_regles_de_performance(self):
        c = {x["regle"]: x for x in analyser_item(LENT)["constats"]}
        self.assertEqual(sorted(c), ["B01", "P03", "P07", "P08", "P09", "P10", "P11", "P12", "R17"])
        self.assertEqual(c["P08"]["composants"], ["tMap_1"])                  # lookup relu à chaque ligne
        self.assertEqual(c["P09"]["composants"], ["tMap_2"])                  # produit cartésien
        self.assertEqual(c["P12"]["detail"], "tMap_3 : 5 lookups")
        self.assertEqual(c["P10"]["composants"], ["tDBOutput_1"])
        self.assertEqual((c["P11"]["composants"], c["P11"]["detail"]), (["tDBOutput_2"], "update"))
        self.assertEqual(c["P03"]["detail"], "envoi par lots désactivé (1)")
        self.assertEqual(c["P07"]["detail"], "2 composants ouvrent chacun leur connexion")
        self.assertIn("une requête par ligne", c["P08"]["impact"])           # chaque règle de performance explique son impact


class TestCategories(unittest.TestCase):
    def test_lettre_selon_le_defaut_le_plus_grave(self):
        from collecteurs.regles_job import lettre_categorie, lettre_categorie_projet
        g = lambda *x: [{"gravite": y} for y in x]  # noqa: E731
        self.assertEqual([lettre_categorie(g()), lettre_categorie(g("info", "info")), lettre_categorie(g("info", "alerte")),
                          lettre_categorie(g("erreur")), lettre_categorie(g("erreur", "erreur"))], list("ABCDE"))
        self.assertEqual([lettre_categorie_projet(p) for p in (0, 4, 5, 14, 29, 49, 50)], list("AABBCDE"))


def colonne(nom, expression="", nullable=True):
    return (f'<mapperTableEntries name="{nom}" expression="{expression}" type="id_String" '
            f'nullable="{"true" if nullable else "false"}"/>')


# tMap fictif avec un risque de chaque sorte, et pour chacun un cas voisin qui ne doit pas être signalé.
TMAP_RISQUES = (
    '<node componentName="tMap" componentVersion="2.1"><elementParameter name="UNIQUE_NAME" value="tMap_1"/>'
    '<elementParameter name="LABEL" value="Mapping"/><nodeData>'
    '<inputTables name="ods"/>'
    '<inputTables name="lk" lookupMode="LOAD_ONCE" matchingMode="UNIQUE_MATCH">' + colonne("ID_CLIENT", "ods.ID")
    + '</inputTables>'
    '<inputTables name="lk2" lookupMode="LOAD_ONCE" matchingMode="UNIQUE_MATCH" innerJoin="true">'
    + colonne("EVA_NUMCSS", "ods.DVA_NUMCSS") + colonne("EVA_NUMSER", "ods.DVA_NUMCSS")
    + colonne("CD_CHASSIS", "ods.EVA_NUMCHAS") + '</inputTables>'
    '<varTables name="Var">'
    + colonne("v1", "context.DATE_X = TalendDate.formatDate(&quot;yyyy&quot;, ods.D)")
    + colonne("v2", "context.mode == 1 ? 1 : 0")
    + colonne("v3", "Integer.parseInt(ods.CODE)") + '</varTables>'
    '<outputTables name="out1">'
    + colonne("NOM_LK", "lk.NOM", nullable=False)
    + colonne("NOM_PROTEGE", "lk.NOM == null ? &quot;&quot; : lk.NOM", nullable=False)
    + colonne("NOM_INTERNE", "lk2.NOM", nullable=False)
    + colonne("NOM_LIBRE", "lk.NOM")
    + colonne("MONTANT", "Double.parseDouble(ods.MONTANT)")
    + colonne("MONTANT_OK", "ods.MONTANT == null ? null : Double.parseDouble(ods.MONTANT)")
    + colonne("TAUX", "new BigDecimal(1.2)")
    + colonne("COMMENTAIRE") + '</outputTables>'
    '<outputTables name="out2">' + colonne("VIDE") + '</outputTables>'
    '</nodeData></node>')

RISQUES = job(
    TMAP_RISQUES,
    n("tMSSqlOutput", "tDBOutput_1", LABEL="Cible", DIE_ON_ERROR="true"),
    n("tLogRow", "tLogRow_1", LABEL="Trace"), n("tDie", "tDie_1", LABEL="Arrêt"),
    '<connection connectorName="FLOW" label="out1" source="tMap_1" target="tDBOutput_1"/>',
    '<connection connectorName="FLOW" label="out2" source="tMap_1" target="tLogRow_1"/>')


class TestRisquesDuMapping(unittest.TestCase):
    """R12, R13, R14, R15, B10 : lus dans le mapping des tMap, avec le tMap, la sortie et la colonne en détail."""

    @classmethod
    def setUpClass(cls):
        cls.c = {x["regle"]: x for x in analyser_item(RISQUES)["constats"]}

    def test_colonne_non_nulle_sur_jointure_externe(self):
        self.assertEqual(self.c["R12"]["detail"], "tMap_1 : out1.NOM_LK ← lk.NOM")

    def test_variable_qui_modifie_un_contexte(self):
        self.assertEqual(self.c["R13"]["detail"], "tMap_1 : Var.v1 modifie context.DATE_X")

    def test_conversion_de_nombre_sans_protection(self):
        self.assertEqual(self.c["R14"]["detail"], "tMap_1 : out1.MONTANT ; tMap_1 : Var.v3")

    def test_meme_colonne_pour_deux_cles(self):
        # Un nom différent seul (CD_CHASSIS = EVA_NUMCHAS) n'est pas signalé : courant d'un système à l'autre.
        self.assertEqual(self.c["R15"]["detail"], "tMap_1 : lk2.EVA_NUMCSS et lk2.EVA_NUMSER = ods.DVA_NUMCSS")

    def test_colonne_jamais_alimentee_ecrite_en_base(self):
        self.assertEqual(self.c["B10"]["detail"], "tMap_1 : out1.COMMENTAIRE")
        self.assertEqual(self.c["B10"]["gravite"], "info")


class TestConventionDeNommage(unittest.TestCase):
    """B07 : noms de jobs hors de la convention déclarée par le client, ou convention déduite des noms ; noms fictifs."""

    @staticmethod
    def job(nom, projet="VENTES"):
        return {"cle": f"{projet}/{nom}", "nom": nom, "projet": projet, "contenu": {"constats": []}}

    def test_convention_declaree_par_defaut_et_par_projet(self):
        from collecteurs.regles_job import constats_convention
        jobs = [self.job("J_ODS_CLIENT"), self.job("Copy_of_J_ODS_CLIENT"), self.job("j_ods_produit"),
                self.job("STG_COMMANDE", "STOCK"), self.job("J_STG_COMMANDE", "STOCK")]
        nb = constats_convention(jobs, {"jobs": ["J_*"], "projets": {"STOCK": ["STG_*"]}})
        hors = {j["nom"]: j["contenu"]["constats"][0]["detail"] for j in jobs if j["contenu"]["constats"]}
        # Les majuscules comptent ; le projet STOCK a ses propres motifs.
        self.assertEqual(nb, 3)
        self.assertEqual(hors, {"Copy_of_J_ODS_CLIENT": "motif attendu : J_*", "j_ods_produit": "motif attendu : J_*",
                                "J_STG_COMMANDE": "motif attendu : STG_*"})

    def test_liste_vide_ou_absente_aucun_constat(self):
        from collecteurs.regles_job import constats_convention
        jobs = [self.job("n_importe_quoi")]
        self.assertEqual(constats_convention(jobs, {"jobs": [], "projets": {}}), 0)
        self.assertEqual(constats_convention(jobs, None), 0)
        self.assertEqual(jobs[0]["contenu"]["constats"], [])

    def test_convention_deduite(self):
        from collecteurs.regles_job import convention_deduite, est_copie
        noms = ([f"J_ODS_T{i}" for i in range(8)] + [f"j_dwh_t{i}" for i in range(3)] + [f"JOB_DWH_T{i}" for i in range(5)]
                + ["Copy_of_J_ODS_T1", "J_ODS_T1_old", "test_api", "COPY_TABLE_X", "API"])
        d = convention_deduite(noms)
        self.assertEqual([(p["prefixe"], p["nb"], p["variantes"]) for p in d["prefixes"]],
                         [("J", 11, [("J", 8), ("j", 3)]), ("JOB", 5, [("JOB", 5)])])
        self.assertEqual((d["suivent"], d["total"], d["dominante"]), (16, 21, True))
        self.assertEqual(d["copies"], ["Copy_of_J_ODS_T1", "J_ODS_T1_old", "test_api"])
        self.assertEqual(d["autres"], ["API", "COPY_TABLE_X"])   # « COPY_… » sans « of » n'est pas une copie
        self.assertFalse(est_copie("COPY_TABLE_X"))
        self.assertIsNone(convention_deduite(noms[:9]))          # trop peu de jobs pour conclure

    def test_aucune_convention_dominante(self):
        from collecteurs.regles_job import convention_deduite
        d = convention_deduite([f"N{i}_X" for i in range(10)] + ["AA_1", "AA_2", "AA_3"])
        self.assertEqual([p["prefixe"] for p in d["prefixes"]], ["AA"])
        self.assertFalse(d["dominante"])


class TestLimiteEnDur(unittest.TestCase):
    """R07 : lecture limitée à un nombre de lignes fixe (fichier, requête, tSampleRow, tAggregateSortedRow)."""

    def test_requetes(self):
        from collecteurs.regles_job import limite_sql
        self.assertEqual(limite_sql('"SELECT TOP(100) * FROM T"'), ("TOP(100", 100))
        self.assertEqual(limite_sql('"SELECT * FROM T WHERE rownum<10000"'), ("rownum<10000", 9999))
        self.assertEqual(limite_sql('"SELECT * FROM T WHERE ROWNUM <= 10"'), ("ROWNUM <= 10", 10))
        self.assertEqual(limite_sql('"SELECT * FROM T ORDER BY D DESC FETCH FIRST 1 ROWS ONLY"'), ("FETCH FIRST 1", 1))
        self.assertEqual(limite_sql('"SELECT * FROM T LIMIT 50"'), ("LIMIT 50", 50))
        self.assertIsNone(limite_sql('"SELECT * FROM T -- TOP 10\n WHERE x = 1"'))   # en commentaire
        self.assertIsNone(limite_sql('"SELECT * FROM T LIMIT " + context.n'))          # limite en variable
        self.assertIsNone(limite_sql('"SELECT TOP_VENTE FROM T"'))

    def test_composants(self):
        from collecteurs.regles_job import limites_en_dur

        def c(nom, t, **p):
            return {"nom": nom, "type": t, "actif": True, "params": p}
        res = limites_en_dur([
            c("tFileInputDelimited_1", "tFileInputDelimited", LIMIT="100"),
            c("tFileInputDelimited_2", "tFileInputDelimited", LIMIT="1"),          # une ligne : voulu
            c("tFileInputDelimited_3", "tFileInputDelimited", LIMIT="-1"),
            c("tFileInputExcel_1", "tFileInputExcel", LIMIT="context.limite"),
            c("tDBInput_1", "tDBInput", QUERY='"SELECT TOP 80 * FROM T"'),
            c("tDBInput_2", "tDBInput", QUERY='"SELECT TOP 1 D FROM T ORDER BY D DESC"'),
            c("tSampleRow_1", "tSampleRow", RANGE='"1,5,10..20"'),
            c("tAggregateSortedRow_1", "tAggregateSortedRow", ROW_COUNT="1000")])
        self.assertEqual(res, [("tFileInputDelimited_1", "limite de 100 lignes"),
                               ("tDBInput_1", "requête limitée (TOP 80)"),
                               ("tSampleRow_1", "lignes 1,5,10..20"),
                               ("tAggregateSortedRow_1", "nombre de lignes en entrée fixé à 1000")])


def tmap_dates(nom, *colonnes, variables=(), erreurs_captees=False):
    """tMap fictif à une entrée « ods », une sortie « out » et, si demandé, la sortie ErrorReject du Studio."""
    return (f'<node componentName="tMap" componentVersion="2.1"><elementParameter name="UNIQUE_NAME" value="{nom}"/>'
            '<elementParameter name="LABEL" value="Dates"/><nodeData><inputTables name="ods"/>'
            '<varTables name="Var">' + "".join(colonne(v, ex) for v, ex in variables) + '</varTables>'
            '<outputTables name="out">' + "".join(colonne(c, ex) for c, ex in colonnes) + '</outputTables>'
            + ('<outputTables isErrorRejectTable="true" name="ErrorReject"/>' if erreurs_captees else "")
            + '</nodeData></node>')


class TestDatesDesMappings(unittest.TestCase):
    """R01 étendue aux tMap : date d'une colonne du flux convertie sans aucun test, sans sortie ErrorReject."""

    @staticmethod
    def r01(*morceaux):
        return next((x for x in analyser_item(job(*morceaux))["constats"] if x["regle"] == "R01"), None)

    def test_expressions(self):
        c = self.r01(tmap_dates(
            "tMap_1",
            ("D_FACT", f"TalendDate.parseDate({Q}ddMMyyyy{Q}, ods.D_FACT)"),
            ("D_UTC", f"TalendDate.parseDateInUTC({Q}dd/MM/yyyy{Q}, ods.D_UTC)"),
            ("D_NULL", f"ods.D == null ? null : TalendDate.parseDate({Q}ddMMyyyy{Q}, ods.D)"),          # null testé
            ("D_VIDE", f"!{Q}{Q}.equals(ods.D) ? TalendDate.parseDate({Q}ddMMyyyy{Q}, ods.D) : null"),    # vide testé
            ("D_OK", f"TalendDate.isDate(ods.D, {Q}ddMMyyyy{Q}) ? TalendDate.parseDate({Q}ddMMyyyy{Q}, ods.D) : null"),
            ("D_CTX", f"TalendDate.parseDate({Q}yyyyMMdd{Q}, context.date_traitement)"),                # paramètre
            variables=[("v1", f"TalendDate.parseDate({Q}yyyyMMdd{Q}, ods.JOUR)")]))
        self.assertEqual(c["detail"], "tMap_1 : out.D_FACT ; tMap_1 : out.D_UTC ; tMap_1 : Var.v1")
        self.assertEqual(c["gravite"], "erreur")

    def test_erreurs_captees_par_errorreject(self):
        self.assertIsNone(self.r01(tmap_dates("tMap_1", ("D", f"TalendDate.parseDate({Q}ddMMyyyy{Q}, ods.D)"),
                                              erreurs_captees=True)))

    def test_un_seul_constat_avec_le_java(self):
        c = self.r01(n("tJavaRow", "tJavaRow_1", CODE=f"output_row.d = TalendDate.parseDate({Q}yyyyMMdd{Q}, input_row.d);"),
                     tmap_dates("tMap_1", ("D", f"TalendDate.parseDate({Q}ddMMyyyy{Q}, ods.D)")))
        self.assertEqual(c["composants"], ["tJavaRow_1", "tMap_1"])
        self.assertEqual(c["detail"], "Java : tJavaRow_1 ; tMap_1 : out.D")
