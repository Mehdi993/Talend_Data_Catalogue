"""Composants ELT (tELT…Input, tELT…Map, tELT…Output) : tables lues et écrites, jointures, mapping complet et
requête reconstituée. Job fictif construit ici au format réel du Studio (aucune donnée client)."""

import unittest
from xml.sax.saxutils import quoteattr

from outils_django import preparer as preparer_django

preparer_django()

from collecteurs.contenu_job import analyser_item  # noqa: E402
from collecteurs.deroule_job import lire_eltmap, requete_elt  # noqa: E402
from jobs.deroule import preparer  # noqa: E402
from lxml import etree  # noqa: E402


def n(type_, nom, y=0, **params):
    p = "".join(f'<elementParameter name="{k}" value={quoteattr(v)}/>' for k, v in params.items())
    return (f'<node componentName="{type_}" componentVersion="0.102" posX="0" posY="{y}">'
            f'<elementParameter name="UNIQUE_NAME" value="{nom}"/>{p}</node>')


def table(source, cible, label, meta):
    return (f'<connection connectorName="TABLE" lineStyle="9" label="{label}" metaname="{meta}" '
            f'source="{source}" target="{cible}"/>')


def e(nom, expression="", **attrs):
    a = "".join(f' {k}={quoteattr(v)}' for k, v in attrs.items())
    return f'<DBMapperTableEntries name="{nom}" expression={quoteattr(expression)}{a}/>'


ELTMAP = ('<node componentName="tELTOracleMap" componentVersion="0.102" posX="100" posY="0">'
          '<elementParameter name="UNIQUE_NAME" value="tELTOracleMap_1"/>'
          '<elementParameter name="USE_EXISTING_CONNECTION" value="true"/>'
          '<elementParameter name="CONNECTION" value="tDBConnection_1"/>'
          '<metadata connector="TABLE" name="sortie1">'
          '<column name="CODE" sourceType="VARCHAR2" length="10" type="id_String"/>'
          '<column name="LIBELLE" sourceType="VARCHAR2" length="80" type="id_String"/>'
          '<column name="TOTAL" sourceType="NUMBER" type="id_BigDecimal"/>'
          '<column name="SOURCE" sourceType="VARCHAR2" length="5" type="id_String"/>'
          '<column name="RESERVE" sourceType="VARCHAR2" length="5" type="id_String"/></metadata>'
          '<nodeData xsi:type="TalendDBMap:DBMapData" xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance">'
          '<InputTables joinType="NO_JOIN" name="VENTES" tableName="VENTES">'
          + e("CODE_PRODUIT") + e("MONTANT") + e("ANNEE", "2026", operator=">=") + '</InputTables>'
          '<InputTables joinType="LEFT_OUTER_JOIN" name="PRODUITS" tableName="PRODUITS">'
          + e("CODE", "VENTES.CODE_PRODUIT ", join="true", operator="=") + e("LIBELLE") + '</InputTables>'
          '<OutputTables name="sortie1" tableName="FAIT_VENTES">'
          + e("CODE", "VENTES.CODE_PRODUIT ") + e("LIBELLE", "PRODUITS.LIBELLE")
          + e("TOTAL", "sum( VENTES.MONTANT )") + e("SOURCE", "'ERP'") + e("RESERVE")
          + '<FilterEntries name="f1" expression="VENTES.MONTANT &gt; 0" filterKind="WHERE_FILTER"/>'
          '<FilterEntries name="f2" expression="group by VENTES.CODE_PRODUIT, PRODUITS.LIBELLE" '
          'filterKind="OTHER_FILTER"/>'
          '</OutputTables></nodeData></node>')

JOB = ('<?xml version="1.0"?><talendfile:ProcessType xmlns:talendfile="platform:/resource/x">'
       + n("tOracleConnection", "tDBConnection_1", y=0, SCHEMA_DB='"DWH"')
       + n("tELTOracleInput", "tELTOracleInput_1", y=10, ELT_TABLE_NAME='"VENTES"', ELT_SCHEMA_NAME='"ODS"')
       + n("tELTOracleInput", "tELTOracleInput_2", y=20, ELT_TABLE_NAME='"PRODUITS"', ELT_SCHEMA_NAME='""')
       + ELTMAP
       + n("tELTOracleOutput", "tELTOracleOutput_1", y=10, ELT_TABLE_NAME='"FAIT_VENTES"', ELT_SCHEMA_NAME='""',
           DATA_ACTION="INSERT")
       + '<connection connectorName="SUBJOB_OK" lineStyle="1" label="OnSubjobOk" source="tDBConnection_1" '
         'target="tELTOracleMap_1"/>'
       + table("tELTOracleInput_1", "tELTOracleMap_1", "VENTES", "tELTOracleInput_1")
       + table("tELTOracleInput_2", "tELTOracleMap_1", "PRODUITS", "tELTOracleInput_2")
       + table("tELTOracleMap_1", "tELTOracleOutput_1", "FAIT_VENTES", "sortie1")
       + '</talendfile:ProcessType>').encode()

REQUETE = """INSERT INTO DWH.FAIT_VENTES (CODE, LIBELLE, TOTAL, SOURCE)
SELECT
  VENTES.CODE_PRODUIT,
  PRODUITS.LIBELLE,
  sum( VENTES.MONTANT ),
  'ERP'
FROM VENTES
  LEFT OUTER JOIN PRODUITS ON (PRODUITS.CODE = VENTES.CODE_PRODUIT)
WHERE VENTES.ANNEE >= 2026
  AND VENTES.MONTANT > 0
group by VENTES.CODE_PRODUIT, PRODUITS.LIBELLE"""


class TestElt(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.c = analyser_item(JOB)
        etapes = cls.c["deroule"]["etapes"]
        cls.etape = next(x for x in etapes.values() if "tELTOracleMap_1" in x["composants"])
        cls.noeuds = {x["id"]: x for x in cls.etape["noeuds"]}

    def test_tables_lues_et_ecrites(self):
        # Avant : le nom était cherché dans le paramètre TABLE, absent des composants ELT : tables perdues.
        self.assertEqual(sorted((t["mode"], t["schema"], t["table"]) for t in self.c["tables"]), [
            ("lue", "DWH", "PRODUITS"),   # schéma vide : celui de la connexion de l'ELT Map
            ("lue", "ODS", "VENTES"),
            ("écrite", "DWH", "FAIT_VENTES")])
        ecrite = next(t for t in self.c["tables"] if t["mode"] == "écrite")
        self.assertEqual(ecrite["action"], "INSERT")
        self.assertIn("tELTOracleInput_1", ecrite["amont"])

    def test_etape_de_donnees_et_graphe(self):
        self.assertEqual(self.etape["type"], "donnees")
        self.assertEqual(self.etape["titre"], "Charge DWH.FAIT_VENTES")
        self.assertEqual(self.noeuds["tELTOracleInput_1"]["titre"], "ODS.VENTES")
        self.assertEqual(self.noeuds["tELTOracleMap_1"]["titre"], "Mapping SQL (ELT)")
        self.assertIn("jointure externe (left) sur CODE", self.noeuds["tELTOracleMap_1"]["sous_titre"])
        aretes = {(a["de"], a["a"]): a["libelle"] for a in self.etape["liens"]}
        self.assertEqual(aretes[("tELTOracleInput_2", "tELTOracleMap_1")], "jointure externe (left) sur CODE")
        # Le WHERE de la sortie devient un bloc « Filtre » entre l'ELT Map et la table écrite.
        self.assertIn(("tELTOracleMap_1:sortie1", "tELTOracleOutput_1"), aretes)

    def test_mapping_complet(self):
        so = self.noeuds["tELTOracleMap_1"]["mapping"][0]
        self.assertEqual(so["nom"], "DWH.FAIT_VENTES")
        self.assertEqual(so["filtre"], "VENTES.MONTANT > 0")
        self.assertEqual([(c["cible"], c["type"], c["origine"], c["regle"]) for c in so["colonnes"]], [
            ("CODE", "VARCHAR2(10)", "VENTES.CODE_PRODUIT", "renommée"),
            ("LIBELLE", "VARCHAR2(80)", "PRODUITS.LIBELLE", "recopiée"),
            ("TOTAL", "NUMBER", "VENTES.MONTANT", "calculée"),
            ("SOURCE", "VARCHAR2(5)", "", "constante"),
            ("RESERVE", "VARCHAR2(5)", "", "vide")])
        v = preparer(self.c["deroule"])
        self.assertTrue(any("tELTOracleMap_1" in m for m in v["mappings"].values()))

    def test_requete_reconstituee(self):
        d = dict(self.noeuds["tELTOracleMap_1"]["details"])
        self.assertEqual(d["Requête générée par Talend (DWH.FAIT_VENTES), reconstituée"], REQUETE)
        self.assertEqual(d["Jointure PRODUITS"],
                         "jointure externe (left) sur CODE; conditions : PRODUITS.CODE = VENTES.CODE_PRODUIT")
        self.assertIn("aucune ligne ne passe par Talend", d["Exécution"])

    def test_alias_et_mise_a_jour(self):
        node = etree.fromstring(
            '<node componentName="tELTMap"><nodeData>'
            '<InputTables joinType="NO_JOIN" name="c" alias="c" tableName="CLIENT"/>'
            '<InputTables joinType="INNER_JOIN" name="a" alias="a" tableName="ADRESSE">'
            + e("ID_CLIENT", "c.ID", join="true", operator="=") + '</InputTables>'
            '<OutputTables name="s" tableName="CIBLE">' + e("VILLE", "a.VILLE") + '</OutputTables>'
            '</nodeData></node>')
        info = lire_eltmap(node)
        self.assertEqual(info["sorties"][0]["mapping"]["colonnes"][0]["origine"], "a.VILLE")
        self.assertEqual(requete_elt(info, info["sorties"][0], "DWH.CIBLE", "UPDATE"),
                         "-- mise à jour de DWH.CIBLE, à partir de :\nSELECT\n  a.VILLE\nFROM CLIENT c\n"
                         "  INNER JOIN ADRESSE a ON (a.ID_CLIENT = c.ID)")


if __name__ == "__main__":
    unittest.main()
