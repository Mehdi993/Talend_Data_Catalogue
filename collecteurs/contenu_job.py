"""Contenu d'un job Talend (.item) : ce qu'il appelle et ce qu'il touche. Python déterministe, sans IA.

Lecture statique du XML, rien n'est exécuté. Pour la fiche job, onglet Résumé :
- composants (total, désactivés, par type) ;
- joblets (composants qui portent le nom d'une joblet du projet, ou d'un projet de référence) ;
- sous-jobs appelés par tRunJob (identifiant Talend du job, projet de référence, appel dynamique) ;
- procédures stockées (tXxxSP, paramètre SP_NAME) ;
- tables lues et écrites d'après le paramètre TABLE des composants de base de données, avec leur schéma :
  celui du composant (DB_SCHEMA) ou de sa connexion (SCHEMA_DB), résolu avec les valeurs de contexte du job ;
- tables lues et écrites par les requêtes SQL saisies (collecteurs/sql_job.py, sqlglot), nombre de requêtes.
Les composants désactivés (ACTIVATE=false) sont comptés mais n'appellent ni ne touchent rien.
"""

import re
import xml.etree.ElementTree as ET
from collections import Counter

from .contexte_job import (chargement_implicite, chargements_explicites, parametres_du_job, variables_du_contexte,
                           variables_utilisees)
from .deroule_job import ECOUTEURS_ERREUR, derouler, lire_tmap, lire_xmlmap
from .java_talend import annoter
from .nom_calcule import codes_java, completer_motifs, valeurs_possibles, variables
from .regles_job import appliquer, constats_reprise, trier
from .ressources_job import Ressources
from .routines import appels
from .sql_job import tables_du_composant

# Code saisi par le développeur, par composant : (paramètre, nom de la partie).
CODE_JAVA = {"tJava": [("CODE", "code")], "tJavaRow": [("CODE", "code par ligne")],
             "tJavaFlex": [("CODE_START", "début"), ("CODE_MAIN", "par ligne"), ("CODE_END", "fin")]}

COMPOSANT_TALEND = re.compile(r"^t[A-Z]")
VERSION_JOBLET = re.compile(r"^\d+\.\d+$")
# Composants de base de données qui écrivent (les autres « …Input » lisent).
ECRITURE = re.compile(r"(Output|OutputBulk|OutputBulkExec|BulkExec|SCD|SCDELT)$")
LECTURE = re.compile(r"Input$")
ELT_TABLE = re.compile(r"^tELT\w*(Input|Output)$")  # entrée ou sortie ELT : nomme une table (ELT_TABLE_NAME)
BASE = re.compile(r"^t(DB|MSSql|Oracle|Mysql|PostgresPlus|Postgresql|Snowflake|Teradata|DB2|Sybase|Redshift|BigQuery|"
                  r"Hive|Vertica|Netezza|Exasol|Informix|AS400|SAPHana|Greenplum|Access|SQLite|Ingres|Firebird|JDBC|"
                  r"Azure\w*|Synapse)\w*")


DIALECTES = (("tOracle", "oracle"), ("tPostgres", "postgres"), ("tMysql", "mysql"), ("tSnowflake", "snowflake"),
             ("tTeradata", "teradata"), ("tRedshift", "redshift"), ("tBigQuery", "bigquery"), ("tHive", "hive"))


def dialecte_de(composant):
    """Dialecte SQL d'un composant ; SQL Server (T-SQL) par défaut, y compris pour les tDB génériques."""
    return next((d for prefixe, d in DIALECTES if composant.startswith(prefixe)), "tsql")


def texte_java(v):
    """« "SCHEMA.TABLE" » → SCHEMA.TABLE ; une expression (context.x + "…") est gardée telle quelle."""
    v = (v or "").strip()
    if len(v) >= 2 and v[0] == v[-1] == '"' and '"' not in v[1:-1]:
        return v[1:-1]
    return v


JETON = r'"(?:[^"\\]|\\.)*"|context\.\w+'
EXPRESSION_SIMPLE = re.compile(rf"\s*(?:{JETON})(?:\s*\+\s*(?:{JETON}))*\s*")


def evaluer(expr, valeurs):
    """Expression Java d'un paramètre : littéraux « "…" » et context.x joints par « + ».
    Renvoie (texte, confiance) : « certain » (littéral), « résolu » (avec le contexte), sinon (None, « non résolu »)."""
    expr = (expr or "").strip()
    if not expr:
        return "", "certain"
    if not EXPRESSION_SIMPLE.fullmatch(expr):
        return None, "non résolu"  # globalMap, appel de méthode, variable Java…
    morceaux, contexte = [], False
    for j in re.findall(JETON, expr):
        if j.startswith('"'):
            morceaux.append(j[1:-1].replace('\\"', '"'))
        elif j[8:] in valeurs:
            morceaux.append(valeurs[j[8:]])
            contexte = True
        else:
            return None, "non résolu"
    return "".join(morceaux), "résolu" if contexte else "certain"


def decouper_nom(texte):
    """« [ODS].[T] », « ODS.T », « BASE.ODS.T » → (schéma, table), sans crochets ni guillemets."""
    parties = [x.strip().strip("[]").strip('"`') for x in re.findall(r"\[[^\]]*\]|[^.]+", texte.strip())]
    parties = [x for x in parties if x]
    if not parties:
        return "", ""
    return (parties[-2] if len(parties) > 1 else ""), parties[-1]


CONTEXTES_REFERENCE = ("PROD",)


def valeurs_contexte(racine, noms=CONTEXTES_REFERENCE):
    """Valeurs du contexte de référence du job : le premier des noms donnés qui existe (« PROD » par défaut, réglable
    par client : PRD, PRODUCTION…), sinon le contexte par défaut du job."""
    contextes = {e.get("name"): e for e in racine if e.tag.rsplit("}", 1)[-1] == "context"}
    if not contextes:
        return "", {}
    voulus = [x.upper() for x in noms]
    nom = next((n for v in voulus for n in contextes if (n or "").upper() == v), None) or racine.get("defaultContext")
    nom = nom if nom in contextes else next(iter(contextes))
    return nom, {cp.get("name"): cp.get("value") or "" for cp in contextes[nom]
                 if cp.tag.rsplit("}", 1)[-1] == "contextParameter" and cp.get("name")}


def schema_de_table(t, connexions, valeurs, codes=()):
    """Complète une table citée : schéma et nom nettoyés, d'où vient le schéma, confiance de la résolution.
    codes : blocs Java du job, pour les valeurs possibles d'un nom calculé (collecteurs/nom_calcule.py)."""
    expr_table, expr_schema, cnx = t.pop("_table_expr"), t.pop("_schema_expr"), t.pop("_connexion")
    dialecte = t.pop("_dialecte", "tsql")
    # Variables de contexte dont dépend le nom : une task TMC peut les remplacer à l'exécution (jobs/contexte.py).
    t["variables"] = variables_utilisees(expr_table, expr_schema, connexions.get(cnx, "") if cnx else "")
    nom, conf_nom = evaluer(expr_table, valeurs)
    if nom is None:
        t.update(schema="", table="", origine_schema="", confiance="non résolu")
        t["expression"] = variables(expr_table)
        possibles, sources = valeurs_possibles(expr_table, valeurs, codes)
        if possibles:
            # Schéma : celui de la connexion ou du composant, comme pour un nom écrit en dur.
            expr = connexions.get(cnx, "") if cnx else expr_schema
            schema = (evaluer(expr, valeurs)[0] or "").strip().strip("[]")
            t["candidats"] = [f"{schema}.{v}" if schema and "." not in v else v for v in possibles]
            t["valeurs_par"] = sources
        return t
    schema, table = decouper_nom(nom)
    origine, conf = "nom de la table", conf_nom
    if not schema:
        if cnx and cnx not in connexions:
            # Connexion d'un autre job (connexion partagée) ou d'une joblet : schéma inconnu ici.
            t.update(schema="", table=table, origine_schema=f"connexion {cnx} introuvable", confiance="non résolu")
            return t
        expr, origine = (connexions[cnx], f"connexion {cnx}") if cnx else (expr_schema, "composant")
        schema, conf_schema = evaluer(expr, valeurs)
        conf = "non résolu" if schema is None else ("résolu" if "résolu" in (conf_nom, conf_schema) else "certain")
        schema = (schema or "").strip().strip("[]")
        if not schema and conf != "non résolu":
            # SQL Server : schéma par défaut de l'utilisateur, souvent dbo ; Oracle, Postgres… : celui de l'utilisateur.
            origine = "schéma par défaut (dbo ?)" if dialecte == "tsql" else "schéma de l'utilisateur de connexion"
    t.update(schema=schema, table=table, origine_schema=origine, confiance=conf)
    return t


def _params(node):
    return {p.get("name"): p.get("value") or "" for p in node if p.tag.rsplit("}", 1)[-1] == "elementParameter"}


def bloc_java(t, nom, p, routines):
    """Le code saisi dans un tJava, tJavaRow ou tJavaFlex, avec ses annotations (collecteurs/java_talend.py)."""
    parties = []
    for param, partie in CODE_JAVA[t]:
        code = (p.get(param) or "").replace("\r\n", "\n").strip("\n")
        if code.strip():
            notes, resume = annoter(code, routines)
            parties.append({"partie": partie, "code": code, "notes": notes, "resume": resume})
    if not parties:
        return None
    # Imports ajoutés par le développeur (Talend propose « //import java.util.List; » en commentaire).
    imports = [l.strip() for l in (p.get("IMPORT") or "").splitlines() if l.strip() and not l.strip().startswith("//")]
    return {"composant": nom, "type": t, "libelle": p.get("LABEL", ""), "parties": parties, "imports": imports}


# Liens qui déclenchent un traitement sans lui passer de lignes : ils ne portent pas de données.
DECLENCHEURS = {"SUBJOB_OK", "SUBJOB_ERROR", "COMPONENT_OK", "COMPONENT_ERROR", "RUN_IF", "ON_SUBJOB_OK",
                "ON_SUBJOB_ERROR", "ON_COMPONENT_OK", "ON_COMPONENT_ERROR", "SYNCHRONIZE", "PARALLELIZE", "ITERATE"}


def composants_en_amont(liens, composants):
    """{composant: {composants qui l'alimentent}}, en suivant les liens de données (main, lookup, filter, reject…)
    et les mémoires partagées tHashOutput → tHashInput (paramètre LINK_WITH). Les déclencheurs (OnSubjobOk,
    RunIf, Iterate…) ne transmettent pas de lignes : ils sont ignorés."""
    pred = {}
    for l in liens:
        if l["type"].upper() not in DECLENCHEURS and l["source"] and l["cible"]:
            pred.setdefault(l["cible"], set()).add(l["source"])
    for c in composants:
        # LINK_WITH vaut « true » ; le tHashOutput lié est dans LIST (ancien format : nom dans LINK_WITH).
        lie = c["params"].get("LIST") or c["params"].get("LINK_WITH", "")
        if c["type"].startswith("tHashInput") and lie and lie != "true":
            pred.setdefault(c["nom"], set()).add(texte_java(lie))
    resultat = {}

    def remonter(c):
        if c not in resultat:
            resultat[c] = set()
            for s in pred.get(c, ()):
                resultat[c] |= {s} | remonter(s)
        return resultat[c]
    for c in pred:
        remonter(c)
    return resultat


def lookups_des_mappings(composants, liens):
    """Lookups des tMap et tXMLMap actifs : [{mapping, entree, mode, composant, where}]. composant : celui qui
    alimente le lookup (lien dont le libellé est le nom de l'entrée) ; where : sa requête a un WHERE (lecture
    filtrée). Pour la règle P02, qui croise avec la volumétrie de la base à l'affichage."""
    par_nom = {c["nom"]: c for c in composants}
    res = []
    for c in composants:
        if not c["actif"] or c["type"] not in ("tMap", "tXMLMap") or not c.get("tmap"):
            continue
        entrees = c["tmap"]["entrees"]
        lookups = entrees[1:] if c["type"] == "tMap" else [e for e in entrees if not e.get("principal")]
        for e in lookups:
            source = next((l["source"] for l in liens if l["cible"] == c["nom"] and l.get("label") == e["nom"]), "")
            requete = par_nom.get(source, {}).get("params", {}).get("QUERY", "")
            res.append({"mapping": c["nom"], "entree": e["nom"], "mode": e.get("mode") or "LOAD_ONCE",
                        "composant": source, "where": bool(re.search(r"\bwhere\b", requete, re.I))})
    return res


def ecoute_les_erreurs(contenu):
    """Vrai si le .item (d'une joblet, en pratique) contient un écouteur d'erreurs actif (tLogCatcher)."""
    if not contenu:
        return False
    try:
        racine = ET.fromstring(contenu)
    except ET.ParseError:
        return False
    for node in racine.iter():
        if node.tag.rsplit("}", 1)[-1] == "node" and node.get("componentName") in ECOUTEURS_ERREUR:
            if _params(node).get("ACTIVATE", "true") != "false":
                return True
    return False


def analyser_item(contenu, joblets=(), routines=(), contextes_reference=CONTEXTES_REFERENCE, joblets_erreur=()):
    """contenu : octets du .item ; joblets, routines : noms connus du projet ; joblets_erreur : celles qui écoutent
    les erreurs du job (ecoute_les_erreurs). Renvoie un dict sérialisable."""
    try:
        racine = ET.fromstring(contenu)
    except ET.ParseError as e:
        return {"erreur": f"XML illisible : {e}"}
    joblets = set(joblets)
    types, actifs, desactives = Counter(), Counter(), 0
    appels_joblets, sous_jobs, procedures, tables = Counter(), [], [], []
    requetes, java, tmaps_noms, analyses_sql, dynamiques = 0, [], [], [], []
    textes_routines = []
    # Pour les règles d'analyse (collecteurs/regles_job.py) : composants, liens, sous-jobs, contextes déclarés.
    composants, liens, nb_sous_jobs, contextes = [], [], 0, []
    connexions = {}  # composant de connexion → expression de son schéma
    contexte_ref, valeurs = valeurs_contexte(racine, contextes_reference)
    ressources = Ressources(valeurs)  # fichiers et API (collecteurs/ressources_job.py)
    for e in racine:
        balise = e.tag.rsplit("}", 1)[-1]
        if balise == "connection":
            liens.append({"type": e.get("connectorName", ""), "source": e.get("source", ""), "cible": e.get("target", ""),
                          "label": e.get("label", "")})
        elif balise == "subjob":
            nb_sous_jobs += 1
        elif balise == "context" and not contextes:
            contextes = [cp.get("name") for cp in e if cp.tag.rsplit("}", 1)[-1] == "contextParameter" and cp.get("name")]
    for node in racine.iter():
        if node.tag.rsplit("}", 1)[-1] != "node":
            continue
        t = node.get("componentName") or ""
        p = _params(node)
        types[t] += 1
        composant = {"nom": p.get("UNIQUE_NAME", ""), "type": t, "actif": p.get("ACTIVATE", "true") != "false",
                     "params": p}
        if t == "tMap":
            # Lookups du tMap : toutes les tables d'entrée sauf la première (le flux principal).
            entrees = [e for d in node if d.tag.rsplit("}", 1)[-1] == "nodeData"
                       for e in d if e.tag.rsplit("}", 1)[-1] == "inputTables"]
            composant["lookups"] = [{"nom": e.get("name", ""), "mode": e.get("lookupMode", "LOAD_ONCE"),
                                     "jointure": e.get("matchingMode", "")} for e in entrees[1:]]
            composant["tmap"] = lire_tmap(node)
        elif t == "tXMLMap":
            composant["tmap"] = lire_xmlmap(node)  # mêmes règles de mapping (R12 à R15, B10)
        composants.append(composant)
        if p.get("ACTIVATE", "true") == "false":
            desactives += 1
            continue
        actifs[t] += 1
        nom = p.get("UNIQUE_NAME", "")
        # Routines du projet : appels cherchés dans tous les textes du composant (paramètres, Java, expressions tMap).
        if routines:
            textes_routines.append((nom, [v for x in node.iter() for v in x.attrib.values()]))
        # Schéma Dynamic : les colonnes ne sont connues qu'à l'exécution (job modèle qui traite N fichiers ou tables).
        if any(x.tag.rsplit("}", 1)[-1] == "column" and x.get("type") == "id_Dynamic" for x in node.iter()):
            dynamiques.append(nom)
        if t == "tMap":
            tmaps_noms.append(nom)
        # Joblet : connue dans <PROJET>/joblets/, ou (projet de référence) nom sans « t » + majuscule et version
        # de job « 0.1 ». Les composants du nouveau framework (SalesforceInput…) ont une version « 1 ».
        if t in joblets or (not COMPOSANT_TALEND.match(t) and VERSION_JOBLET.match(node.get("componentVersion") or "")):
            appels_joblets[t] += 1
        elif t == "tRunJob":
            ref = p.get("PROCESS:PROCESS_TYPE_PROCESS", "")
            projet, _, ident = ref.rpartition(":")
            sous_jobs.append({"nom": texte_java(p.get("PROCESS", "")), "id": ident, "projet": projet,
                              "dynamique": p.get("USE_DYNAMIC_JOB") == "true", "composant": nom})
        elif t in CODE_JAVA:
            b = bloc_java(t, nom, p, routines)
            if b:
                java.append(b)
        elif t.endswith("SP") and "SP_NAME" in p:
            procedures.append({"nom": texte_java(p["SP_NAME"]), "composant": nom})
        ressources.noeud(node, t, nom, p)
        if ELT_TABLE.match(t):
            # ELT : la table est nommée par ELT_TABLE_NAME (ou DIFFERENT_TABLE_NAME pour une sortie qui écrit
            # ailleurs que dans le schéma décrit) ; le schéma par ELT_SCHEMA_NAME, sinon par la connexion de l'ELT Map.
            ecrit = t.endswith("Output")
            expr = p.get("DIFFERENT_TABLE_NAME", "") if ecrit and p.get("USE_DIFFERENT_TABLE") == "true" \
                else p.get("ELT_TABLE_NAME", "")
            if texte_java(expr):
                tables.append({"nom": texte_java(expr), "mode": "écrite" if ecrit else "lue", "composant": nom,
                               "action": p.get("DATA_ACTION", "") if ecrit else "", "_table_expr": expr,
                               "_schema_expr": p.get("ELT_SCHEMA_NAME", ""), "_connexion": "", "_elt": True,
                               "_dialecte": dialecte_de(t.replace("tELT", "t", 1))})
        if BASE.match(t) and t.endswith("Connection"):
            connexions[nom] = p.get("SCHEMA_DB", p.get("DB_SCHEMA", ""))
        if BASE.match(t):
            requete = p.get("QUERY", "") if texte_java(p.get("QUERY", "")) else ""
            table = texte_java(p.get("TABLE", ""))
            # Un composant d'entrée exécute sa requête : son paramètre Table (souvent périmé) n'est pas lu.
            if table and (ECRITURE.search(t) or (LECTURE.search(t) and not requete)):
                existante = p.get("USE_EXISTING_CONNECTION") == "true"
                tables.append({"nom": table, "mode": "écrite" if ECRITURE.search(t) else "lue", "composant": nom,
                               "action": p.get("DATA_ACTION", ""), "_table_expr": p.get("TABLE", ""),
                               "_schema_expr": p.get("DB_SCHEMA", ""),
                               "_connexion": p.get("CONNECTION", "") if existante else "",
                               "_dialecte": dialecte_de(t)})
            if requete:
                requetes += 1
                tables_sql, bilan = tables_du_composant(requete, valeurs, nom, dialecte_de(t))
                tables += tables_sql
                if bilan:
                    analyses_sql.append(bilan)
    # ELT sans schéma écrit : celui de la connexion utilisée par l'ELT Map relié (lien « TABLE »).
    par_nom = {c["nom"]: c for c in composants}
    for x in tables:
        if x.pop("_elt", False) and not texte_java(x["_schema_expr"]):
            for l in liens:
                voisin = par_nom.get(l["cible"] if l["source"] == x["composant"] else l["source"])                     if x["composant"] in (l["source"], l["cible"]) and l["type"] == "TABLE" else None
                if voisin and voisin["params"].get("USE_EXISTING_CONNECTION") == "true":
                    x["_connexion"] = voisin["params"].get("CONNECTION", "")
                    break
    codes = codes_java(java)
    tables = completer_motifs([schema_de_table(x, connexions, valeurs, codes) if "_table_expr" in x else x
                               for x in tables])
    lookups = lookups_des_mappings(composants, liens)
    # Flux du job : pour chaque table écrite, les composants qui l'alimentent en suivant les liens de données.
    amont = composants_en_amont(liens, composants)
    fichiers_api = ressources.resultat()
    for x in tables + fichiers_api:
        if x["mode"] == "écrite":
            x["amont"] = sorted(amont.get(x["composant"], ()))
    joblets_erreur = set(joblets_erreur)
    deroule = derouler(racine, joblets, tables, fichiers_api, joblets_erreur)
    return {
        "deroule": deroule,
        "flux": True,  # les tables écrites portent « amont » (lineage par le flux du job)
        "contexte_reference": contexte_ref,
        # Valeurs du contexte de référence (secrets masqués) et ce qui les remplace à l'exécution dans le job.
        "contexte": variables_du_contexte(racine, contexte_ref),
        "chargement_implicite": chargement_implicite(parametres_du_job(racine)),
        "chargements_contexte": chargements_explicites(composants, liens),
        "composants": sum(types.values()), "desactives": desactives,
        "types": dict(types.most_common()), "actifs": dict(actifs.most_common()),
        "blocs_java": types.get("tJava", 0) + types.get("tJavaRow", 0) + types.get("tJavaFlex", 0),
        "tmaps": types.get("tMap", 0),
        "joblets": sorted(appels_joblets), "joblets_erreur": sorted(set(appels_joblets) & joblets_erreur),
        "sous_jobs": sous_jobs, "procedures": procedures,
        "tables": sorted(tables, key=lambda x: (x["mode"], x["nom"])), "requetes": requetes,
        "ressources": fichiers_api,
        "requetes_non_analysees": [a for a in analyses_sql if not a["analysee"]],
        "procedures_sql": sorted({x for a in analyses_sql for x in a["procedures"]}),
        "routines": appels(textes_routines, routines),
        "java": java, "tmaps_noms": tmaps_noms, "lookups": lookups, "schema_dynamique": dynamiques,
        "sous_jobs_studio": nb_sous_jobs,
        "constats": trier(appliquer(composants, liens, nb_sous_jobs, contextes,
                                    contenu.decode("utf-8", "replace") if isinstance(contenu, bytes) else contenu, java,
                                    ecouteurs=ECOUTEURS_ERREUR | joblets_erreur)
                          + constats_reprise(tables, composants, liens, procedures)),
    }
