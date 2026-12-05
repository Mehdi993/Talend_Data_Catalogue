"""tXMLMap : entrée XML (arbre et boucle), lookup, variables, sorties plate et XML, mapping complet et règles.
Job fictif construit ici au format réel du Studio (aucune donnée client)."""

import unittest
from xml.sax.saxutils import quoteattr

from outils_django import preparer as preparer_django

preparer_django()

from collecteurs.contenu_job import analyser_item  # noqa: E402
from jobs.deroule import preparer  # noqa: E402


def n(type_, nom, y=0, **params):
    p = "".join(f'<elementParameter name="{k}" value={quoteattr(v)}/>' for k, v in params.items())
    return (f'<node componentName="{type_}" componentVersion="0.102" posX="0" posY="{y}">'
            f'<elementParameter name="UNIQUE_NAME" value="{nom}"/>{p}</node>')


def lien(source, cible, label, style="0"):
    return (f'<connection connectorName="FLOW" lineStyle="{style}" label="{label}" metaname="{label}" '
            f'source="{source}" target="{cible}"/>')


def x(balise, nom, xpath, expression=None, **attrs):
    a = "".join(f' {k}={quoteattr(v)}' for k, v in attrs.items())
    e = f' expression={quoteattr(expression)}' if expression is not None else ""
    return f'<{balise} name="{nom}" type="id_String" xpath="{xpath}"{e}{a}'


P = "row7.payload:/Feed/Pnr"
XMLMAP = ('<node componentName="tXMLMap" componentVersion="2.1" posX="100" posY="0">'
          '<elementParameter name="UNIQUE_NAME" value="tXMLMap_1"/>'
          '<nodeData xsi:type="TalendXMLMap:XmlMapData" xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance">'
          '<inputTrees name="row7" matchingMode="ALL_ROWS" lookupMode="LOAD_ONCE">'
          '<nodes name="payload" type="id_Document" xpath="row7/payload">'
          + x("children", "Feed", "row7.payload:/Feed") + '>'
          + x("children", "Pnr", P, loop="true") + '>'
          + x("children", "version", P + "/@version", nodeType="ATTRIBUT") + '/>'
          + x("children", "controlNumber", P + "/reservation/controlNumber") + '/>'
          + x("children", "date", P + "/reservation/date") + '/>'
          + x("children", "client", P + "/client") + '/>'
          + '</children></children></nodes></inputTrees>'
          '<inputTrees name="clients" lookup="true" innerJoin="true" matchingMode="UNIQUE_MATCH" lookupMode="LOAD_ONCE">'
          + x("nodes", "ID", "clients/ID", f"[{P}/client]") + '/>'
          + x("nodes", "NOM", "clients/NOM") + '/>'
          + '</inputTrees>'
          '<outputTrees name="vers_dwh" activateExpressionFilter="true" expressionFilter="Var.valide">'
          + x("nodes", "controlNumber", "vers_dwh/controlNumber", f"[{P}/reservation/controlNumber]") + '/>'
          + x("nodes", "VERSION", "vers_dwh/VERSION", f"[{P}/@version]") + '/>'
          + x("nodes", "DATE_PNR", "vers_dwh/DATE_PNR",
              f'TalendDate.parseDate("yyyy-MM-dd", [{P}/reservation/date])') + '/>'
          + x("nodes", "NOM", "vers_dwh/NOM", "clients.NOM", nullable="false") + '/>'
          + x("nodes", "SOURCE", "vers_dwh/SOURCE", '"AMADEUS"') + '/>'
          + x("nodes", "RESERVE", "vers_dwh/RESERVE") + '/>'
          + '</outputTrees>'
          '<outputTrees name="reponse" rejectInnerJoin="true">'
          '<nodes name="body" type="id_Document" xpath="reponse/body">'
          + x("children", "root", "reponse.body:/root", loop="true", main="true") + '>'
          + x("children", "xmlns", "reponse.body:/root/xmlns", "", nodeType="NAME_SPACE") + '/>'
          + x("children", "code", "reponse.body:/root/code", "404") + '/>'
          + x("children", "pnr", "reponse.body:/root/pnr", f"[{P}/reservation/controlNumber]") + '/>'
          + '</children></nodes></outputTrees>'
          '<varTables name="Var">'
          + x("nodes", "valide", "Var/valide", f"[{P}/reservation/controlNumber] != null") + '/>'
          + '</varTables>'
          '</nodeData></node>')

JOB = ('<?xml version="1.0"?><talendfile:ProcessType xmlns:talendfile="platform:/resource/x">'
       + n("tRESTRequest", "tRESTRequest_1", y=0)
       + n("tMSSqlInput", "tDBInput_1", y=10, TABLE='"CLIENT"', QUERY='"SELECT ID, NOM FROM ODS.CLIENT"')
       + XMLMAP
       + n("tMSSqlOutput", "tDBOutput_1", y=0, TABLE='"DWH.PNR"', DATA_ACTION="INSERT")
       + n("tRESTResponse", "tRESTResponse_1", y=10)
       + lien("tRESTRequest_1", "tXMLMap_1", "row7")
       + lien("tDBInput_1", "tXMLMap_1", "clients", "8")
       + lien("tXMLMap_1", "tDBOutput_1", "vers_dwh")
       + lien("tXMLMap_1", "tRESTResponse_1", "reponse")
       + '</talendfile:ProcessType>').encode()


class TestXmlMap(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.c = analyser_item(JOB)
        etape = next(e for e in cls.c["deroule"]["etapes"].values() if "tXMLMap_1" in e["composants"])
        cls.etape = etape
        cls.noeud = next(x for x in etape["noeuds"] if x["id"] == "tXMLMap_1")
        cls.d = dict(cls.noeud["details"])
        cls.m = {so["nom"]: so for so in cls.noeud["mapping"]}

    def test_bloc_et_lookup(self):
        self.assertEqual(self.noeud["titre"], "Mapping XML")
        self.assertIn("1 lookup dont 1 jointure interne", self.noeud["sous_titre"])
        aretes = {(a["de"], a["a"]): a for a in self.etape["liens"]}
        self.assertEqual(aretes[("tDBInput_1", "tXMLMap_1")]["libelle"], "jointure interne sur ID")
        # Sortie filtrée : un bloc « Filtre » ; sortie de rejet : flèche de rejet.
        self.assertIn(("tXMLMap_1:vers_dwh", "tDBOutput_1"), aretes)
        self.assertEqual(aretes[("tXMLMap_1", "tRESTResponse_1")]["genre"], "rejet")

    def test_detail_au_clic(self):
        self.assertEqual(self.d["Flux principal"], "row7 · une ligne par élément payload:/Feed/Pnr")
        self.assertEqual(self.d["Lookup clients"], "jointure interne sur ID; chargé une fois au démarrage; "
                         f"dernière correspondance; clés : ID = [{P}/client]")
        self.assertEqual(self.d["Variables"], f"valide = [{P}/reservation/controlNumber] != null")
        self.assertEqual(self.d["Sortie vers_dwh"], "6 colonnes : 1 calculée, 3 recopiées (dont 1 renommée), "
                         "1 constante, 1 vide; filtre : Var.valide")
        self.assertIn("document XML, un élément body:/root par ligne", self.d["Sortie reponse"])

    def test_mapping_sortie_plate(self):
        self.assertEqual([(c["cible"], c["origine"], c["regle"]) for c in self.m["vers_dwh"]["colonnes"]], [
            ("controlNumber", "row7.payload:…/Pnr/reservation/controlNumber", "recopiée"),
            ("VERSION", "row7.payload:/Feed/Pnr/@version", "renommée"),
            ("DATE_PNR", "row7.payload:…/Pnr/reservation/date", "calculée"),
            ("NOM", "clients.NOM", "recopiée"),
            ("SOURCE", "", "constante"),
            ("RESERVE", "", "vide")])

    def test_mapping_document_xml(self):
        # La déclaration d'espace de noms n'est pas une colonne ; l'élément de boucle non plus (il a des enfants).
        self.assertEqual([(c["cible"], c["regle"]) for c in self.m["reponse"]["colonnes"]],
                         [("body:/root/code", "constante"), ("body:/root/pnr", "renommée")])
        v = preparer(self.c["deroule"])
        self.assertTrue(any("tXMLMap_1" in m for m in v["mappings"].values()))

    def test_meme_calcul_sur_chemins_xml(self):
        from collecteurs.deroule_job import mapping_lignes
        m = mapping_lignes([{"cible": "A", "expression": f"StringHandling.TRIM([{P}/a])"},
                            {"cible": "B", "expression": f"StringHandling.TRIM( [{P}/b] )"}], ["row7"])
        self.assertEqual([c["calcul"] for c in m["colonnes"]], [1, 1])
        self.assertEqual(m["calculs"][0]["calcul"], "StringHandling.TRIM(X)")

    def test_regles_du_mapping(self):
        regles = {c["regle"]: c for c in self.c["constats"]}
        self.assertIn("B10", regles)  # RESERVE écrite en base sans expression
        self.assertIn("vers_dwh.RESERVE", regles["B10"]["detail"])


if __name__ == "__main__":
    unittest.main()
