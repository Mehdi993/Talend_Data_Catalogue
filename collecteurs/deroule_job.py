"""Déroulé d'un job Talend : ses étapes dans l'ordre d'exécution, et le graphe de données de chaque étape.
Python déterministe, sans IA, lecture statique du .item (rien n'est exécuté).

1. Les étapes sont les sous-jobs du Studio : des composants reliés par des liens de données (Main, Lookup, Reject,
   Iterate…). Les déclencheurs (OnSubjobOk, OnComponentOk, RunIf, Parallelize, Synchronize, OnSubjobError…)
   relient les étapes entre elles et donnent l'ordre : pré-job, étapes racines dans l'ordre du job, post-job.
2. Chaque étape est classée : données (lit ou écrit), SQL, appel (sous-job, joblet, procédure), code Java,
   ou technique (journalisation, chronomètre, connexions, validation) que la fiche replie par défaut.
3. Le graphe d'une étape de données : sources, lookups (avec jointure et clés), transformations, filtres (tMap et
   tFilterRow), cibles et rejets, avec le détail que l'on montre au clic.
Les composants désactivés n'existent pas à l'exécution : ils sont ignorés (et comptés).
"""

import re

# lineStyle des liens Talend (fichier .item) : 0 main, 8 lookup, 10 fusion (tUnite), 7 itération ;
# déclencheurs : 1 OnSubjobOk, 3 OnComponentOk, 4 OnSubjobError, 5 OnComponentError, 6 RunIf,
# 12 Synchronize, 13 Parallelize.
DECLENCHEURS = {"1": "ok", "3": "ok", "4": "erreur", "5": "erreur", "6": "si", "12": "synchro", "13": "parallele"}
NOMS_DECLENCHEURS = {"SUBJOB_OK": "1", "COMPONENT_OK": "3", "SUBJOB_ERROR": "4", "COMPONENT_ERROR": "5",
                     "RUN_IF": "6", "SYNCHRONIZE": "12", "PARALLELIZE": "13", "ON_SUBJOB_OK": "1",
                     "ON_COMPONENT_OK": "3", "ON_SUBJOB_ERROR": "4", "ON_COMPONENT_ERROR": "5"}

BASE = re.compile(r"^t(DB|MSSql|Oracle|Mysql|PostgresPlus|Postgresql|Snowflake|Teradata|DB2|Sybase|Redshift|BigQuery|"
                  r"Hive|Vertica|Netezza|Exasol|Informix|AS400|SAPHana|Greenplum|Access|SQLite|Ingres|Firebird|JDBC|"
                  r"Azure\w*|Synapse)")
ECRITURE = re.compile(r"(Output|OutputBulk|OutputBulkExec|BulkExec|SCD|SCDELT)$")
# Composants ELT (tELTInput, tELTOracleMap, tELTMSSqlOutput…) : la requête est exécutée par la base, aucune ligne
# ne passe par Talend. Les entrées et sorties ne lisent rien elles-mêmes : elles nomment une table (ELT_TABLE_NAME).
ELT_TABLE = re.compile(r"^tELT\w*(Input|Output)$")
ELT_MAP = re.compile(r"^tELT\w*Map$")
JOINTURES_ELT = {"INNER_JOIN": ("INNER JOIN", "jointure interne"),
                 "LEFT_OUTER_JOIN": ("LEFT OUTER JOIN", "jointure externe (left)"),
                 "RIGHT_OUTER_JOIN": ("RIGHT OUTER JOIN", "jointure externe (right)"),
                 "FULL_OUTER_JOIN": ("FULL OUTER JOIN", "jointure externe complète (full)"),
                 "CROSS_JOIN": ("CROSS JOIN", "produit cartésien (cross join)")}
# Colonnes d'une table de mapping : tMap (mapperTableEntries) et ELT Map (DBMapperTableEntries).
ENTREES_MAPPING = {"mapperTableEntries", "DBMapperTableEntries"}
# Composants qui ne font que de la plomberie : une étape faite uniquement d'eux est « technique ».
TECHNIQUES = {"tFixedFlowInput", "tLogRow", "tFlowToIterate", "tIterateToFlow", "tFilterColumns", "tDie", "tWarn",
              "tChronometerStart", "tChronometerStop", "tContextDump", "tSleep", "tSetGlobalVar", "tJava", "tLoop",
              "tForeach", "tPrejob", "tPostjob", "tParallelize", "tContextLoad", "tStatCatcher", "tLogCatcher",
              "tFlowMeter", "tFlowMeterCatcher", "tAssert", "tAssertCatcher", "tSendMail", "tMsgBox", "tReplicate"}
CONNEXION = re.compile(r"(Connection|Close|Commit|Rollback)$")
# Composants qui écoutent les erreurs de tout le job : le sous-job qui en contient un (directement, ou par une joblet
# qui en contient un) est la gestion d'erreur du job, hors de la séquence des étapes.
ECOUTEURS_ERREUR = {"tLogCatcher"}
MAPPERS = {"tMap", "tXMLMap"}
TRANSFORMATIONS = {"tMap": "Mapping", "tXMLMap": "Mapping XML", "tJoin": "Jointure", "tAggregateRow": "Agrégation", "tSortRow": "Tri",
                   "tUniqRow": "Dédoublonnage", "tFilterRow": "Filtre", "tNormalize": "Éclatement",
                   "tDenormalize": "Regroupement", "tUnite": "Union", "tJavaRow": "Code Java par ligne",
                   "tJavaFlex": "Code Java", "tConvertType": "Conversion de types", "tReplace": "Remplacement",
                   "tPivotToColumnsDelimited": "Pivot", "tUnpivotRow": "Dépivot", "tSplitRow": "Découpage",
                   "tExtractJSONFields": "Lecture JSON", "tExtractXMLField": "Lecture XML",
                   "tExtractDelimitedFields": "Découpage de champ", "tSchemaComplianceCheck": "Contrôle de schéma",
                   "tReplicate": "Duplication du flux", "tSampleRow": "Échantillon", "tAggregateSortedRow": "Agrégation"}
MODES_LOOKUP = {"LOAD_ONCE": "chargé une fois au démarrage", "RELOAD": "rechargé à chaque ligne",
                "RELOAD_AT_EACH_ROW": "rechargé à chaque ligne",
                "RELOAD_AT_EACH_ROW_CACHE": "rechargé à chaque ligne (avec cache)"}
CORRESPONDANCES = {"UNIQUE_MATCH": "dernière correspondance", "FIRST_MATCH": "première correspondance",
                   "ALL_MATCHES": "toutes les correspondances", "ALL_ROWS": "toutes les lignes (produit cartésien)"}
ACTIONS_TABLE = {"TRUNCATE": "vidée", "CLEAR": "vidée (DELETE)", "DROP_CREATE": "supprimée puis recréée",
                 "CREATE": "créée", "CREATE_IF_NOT_EXISTS": "créée si absente",
                 "DROP_IF_EXISTS_AND_CREATE": "supprimée puis recréée", "TRUNCATE_REUSE_STORAGE": "vidée"}
ACTIONS_DONNEES = {"INSERT": "insertion", "UPDATE": "mise à jour", "DELETE": "suppression",
                   "INSERT_OR_UPDATE": "insertion ou mise à jour", "UPDATE_OR_INSERT": "mise à jour ou insertion",
                   "UPSERT": "insertion ou mise à jour", "INSERT_IGNORE": "insertion", "REPLACE": "remplacement",
                   "INSERT_IF_NOT_EXIST": "insertion si absente"}


def _local(e):
    return e.tag.rsplit("}", 1)[-1]


def _params(node):
    return {p.get("name"): p.get("value") or "" for p in node if _local(p) == "elementParameter"}


def _table_param(node, nom):
    """Lignes d'un paramètre en tableau (CONDITIONS, GROUPBYS…) : [{colonne: valeur}]."""
    for p in node:
        if _local(p) == "elementParameter" and p.get("name") == nom:
            lignes, ligne = [], {}
            for v in p:
                cle = v.get("elementRef")
                if cle in ligne:
                    lignes.append(ligne)
                    ligne = {}
                ligne[cle] = v.get("value") or ""
            if ligne:
                lignes.append(ligne)
            return lignes
    return []


def texte(v, maximum=None):
    """Expression Java d'un paramètre → texte lisible : « "a" + "b" » sans guillemets ni échappements."""
    v = (v or "").strip()
    if len(v) >= 2 and v[0] == v[-1] == '"' and '"' not in v[1:-1].replace('\\"', ""):
        v = v[1:-1]
    v = v.replace("\\r\\n", "\n").replace("\\n", "\n").replace("\\t", " ").replace('\\"', '"').replace("\r\n", "\n")
    v = "\n".join(l.rstrip() for l in v.split("\n") if l.strip())
    if maximum and len(v) > maximum:
        v = v[:maximum].rstrip() + " …"
    return v


def brut(v):
    """Valeur d'un paramètre telle qu'écrite dans le Studio : rien n'est retiré ni coupé (seuls les fins de ligne
    Windows deviennent des fins de ligne simples)."""
    return (v or "").replace(chr(13) + chr(10), chr(10))


# Composants qui ont leur propre détail (ci-dessus) ; les autres reçoivent la règle générique.
SPECIFIQUES = {"tMap", "tXMLMap", "tFilterRow", "tAggregateRow", "tAggregateSortedRow", "tUniqRow", "tSortRow", "tJavaRow",
               "tJava", "tJavaFlex", "tRunJob"}
# Paramètres d'affichage ou de mécanique interne du Studio : sans intérêt pour comprendre ce que fait le composant.
PARAMETRES_STUDIO = {"UNIQUE_NAME", "ACTIVATE", "LABEL", "HINT", "SHOW_HINT", "CONNECTION_FORMAT", "INFORMATION",
                     "COMMENT", "UPDATE_COMPONENTS", "START", "STARTABLE", "SUBTREE_START", "END_OF_FLOW",
                     "TSTATCATCHER_STATS", "PARALLELIZE", "PARALLELIZE_NUMBER", "PARALLELIZE_KEEP_EMPTY",
                     "PROPERTY:PROPERTY_TYPE", "PROPERTY:REPOSITORY_PROPERTY_TYPE", "SCHEMA:SCHEMA_TYPE",
                     "SCHEMA:REPOSITORY_SCHEMA_TYPE", "SCHEMA_REJECT:SCHEMA_TYPE", "REPOSITORY_ALLOW_AUTO_SWITCH",
                     "FAMILY", "VERSION", "PROCESS_TYPE_VERSION", "IREPORT_PATH", "JAVA_LIBRARY_PATH",
                     "SCREEN_OFFSET_X", "SCREEN_OFFSET_Y", "ENCODING:ENCODING_TYPE"}
CHAMPS_AFFICHES = {"TEXT", "FILE", "DIRECTORY", "MEMO", "MEMO_SQL", "MEMO_JAVA", "MEMO_MESSAGE", "CLOSED_LIST",
                   "OPENED_LIST", "CHECK", "TABLE", "COMPONENT_LIST", "PREV_COLUMN_LIST", "COLUMN_LIST",
                   "ENCODING_TYPE", "PASSWORD", "CONTEXT_PARAM_NAME_LIST", "PROCESS_TYPE"}
SECRET = re.compile(r"PASS|PWD|SECRET|TOKEN|CREDENTIAL|PRIVATE_KEY|API_?KEY", re.I)
MAX_PARAMETRES = 30


RECOPIE = re.compile(r"^([A-Za-z_]\w*)\.([A-Za-z_]\w*)$")
# Référence à un élément XML dans une expression de tXMLMap : « [row7.payload:/BatchFeed/ForPnrHandling/@version] ».
REF_XML = re.compile(r"\[\s*([A-Za-z_]\w*)\.([A-Za-z_]\w*)\s*:\s*(/[^\]]*?)\s*\]")
CONSTANTE = re.compile(r'^(null|NULL|true|false|-?\d+(\.\d+)?[LlDdFf]?|"([^"\\]|\\.)*"|' + r"'(?:[^']|'')*')$")


def colonnes_tmap(table):
    """Colonnes d'une sortie (ou variables) d'un tMap, rangées par ce qu'elles font : calculées (expression gardée
    telle qu'écrite, espaces repliés), recopiées (même nom), renommées (source → cible), constantes, vides."""
    r = {"calculees": [], "recopiees": [], "renommees": [], "constantes": [], "vides": []}
    for e in table:
        if _local(e) not in ENTREES_MAPPING:
            continue
        nom, ex = e.get("name") or "", " ".join((e.get("expression") or "").split())
        m = RECOPIE.match(ex)
        if not ex:
            r["vides"].append(nom)
        elif m and m.group(1) != "context":
            (r["recopiees"] if m.group(2) == nom else r["renommees"]).append(nom if m.group(2) == nom else f"{ex} → {nom}")
        elif CONSTANTE.match(ex):
            r["constantes"].append(f"{nom} = {ex}")
        else:
            r["calculees"].append([nom, ex])
    return r


def bilan_colonnes(c):
    """« 42 colonnes : 4 calculées, 36 recopiées (dont 3 renommées), 2 vides »."""
    total = sum(len(v) for v in c.values())
    copies = len(c["recopiees"]) + len(c["renommees"])
    parts = [f"{len(c['calculees'])} calculée{'s' if len(c['calculees']) > 1 else ''}" if c["calculees"] else "",
             (f"{copies} recopiée{'s' if copies > 1 else ''}"
              + (f" (dont {len(c['renommees'])} renommée{'s' if len(c['renommees']) > 1 else ''})" if c["renommees"] else ""))
             if copies else "",
             f"{len(c['constantes'])} constante{'s' if len(c['constantes']) > 1 else ''}" if c["constantes"] else "",
             f"{len(c['vides'])} vide{'s' if len(c['vides']) > 1 else ''}" if c["vides"] else ""]
    return f"{total} colonne{'s' if total > 1 else ''}" + (" : " + ", ".join(x for x in parts if x) if total else "")


def _cle_calcul(motif):
    """Forme comparable d'un calcul : espaces retirés autour de la ponctuation, hors des chaînes "…"
    (« "dd-MM-yyyy HH:mm" » garde les siens)."""
    return "".join(m if i % 2 else re.sub(r"\s*([(),.?:+\-*/=!<>&|;])\s*", r"\1", m)
                   for i, m in enumerate(re.split(r'("(?:[^"\\]|\\.)*")', motif)))


def bilan_sortie(c):
    """Bilan d'une sortie ; une sortie qui ne fait que recopier le dit en clair."""
    total = sum(len(v) for v in c.values())
    if total and len(c["recopiees"]) == total:
        return f"aucune transformation : les {total} colonnes sont recopiées telles quelles"
    return bilan_colonnes(c)


def chemin_court(flux, colonne, chemin, niveaux=3):
    """Référence XML lisible : « row7.payload:/BatchFeed/A/B/C/D » → « row7.payload:…/B/C/D »."""
    morceaux = [m for m in chemin.split("/") if m]
    return f"{flux}.{colonne}:" + ("…/" if len(morceaux) > niveaux else "/") + "/".join(morceaux[-niveaux:])


def mapping_sortie(table, flux):
    """Mapping complet d'une sortie de tMap ou d'ELT Map (colonnes mapperTableEntries ou DBMapperTableEntries)."""
    return mapping_lignes([{"cible": e.get("name") or "", "type": (e.get("type") or "").removeprefix("id_"),
                            "nullable": e.get("nullable") != "false", "expression": e.get("expression")}
                           for e in table if _local(e) in ENTREES_MAPPING], flux)


def mapping_lignes(lignes, flux):
    """Mapping complet d'une sortie, dans l'ordre du Studio : une ligne par colonne avec son type, son origine
    et sa règle (recopiée, renommée, constante, vide, calculée). Une origine est « flux.COLONNE » (flux = une entrée
    du mapping ou Var) ou, dans un tXMLMap, un chemin XML « [row7.payload:/a/b/c] » (écrit en court). Deux colonnes
    calculées ont « le même calcul » si leur expression est identique une fois leur unique source remplacée par X ;
    un calcul répété est numéroté (calcul n°1 = le plus fréquent) et écrit une seule fois.
    Aucune colonne n'est perdue ni tronquée."""
    ref = re.compile(r"\b(" + "|".join(re.escape(f) for f in sorted(flux, key=len, reverse=True))
                     + r")\s*\.\s*([A-Za-z_]\w*)\b(?!\s*\()") if flux else None
    colonnes, motifs = [], {}
    for ligne in lignes:
        nom, ex = ligne["cible"], " ".join((ligne.get("expression") or "").split())
        c = {"cible": nom, "type": ligne.get("type", ""), "nullable": ligne.get("nullable", True),
             "origine": "", "regle": "", "expression": ex}
        m, xm = RECOPIE.match(ex), REF_XML.fullmatch(ex)
        if not ex:
            c["regle"] = "vide"
        elif xm:
            feuille = [x for x in xm.group(3).split("/") if x][-1:] or [""]
            c["regle"] = "recopiée" if feuille[0].lstrip("@") == re.split(r"[/:]", nom)[-1].lstrip("@") else "renommée"
            c["origine"] = chemin_court(*xm.groups())
        elif m and m.group(1) != "context":
            c["regle"], c["origine"] = ("recopiée" if m.group(2) == nom else "renommée"), ex
        elif CONSTANTE.match(ex):
            c["regle"] = "constante"
        else:
            c["regle"] = "calculée"
            # Sources : chemins XML d'abord, puis flux.COLONNE hors de ces chemins.
            refs = [(x.span(), chemin_court(*x.groups())) for x in REF_XML.finditer(ex)]
            dans_xml = [r[0] for r in refs]
            if ref:
                refs += [(x.span(), f"{x.group(1)}.{x.group(2)}") for x in ref.finditer(ex)
                         if not any(a <= x.start() < b for a, b in dans_xml)]
            refs.sort()
            sources = list(dict.fromkeys(k for _, k in refs))
            # Sans colonne source : la valeur vient d'un contexte ou d'une variable globale, à dire aussi.
            autres = sources or list(dict.fromkeys(
                [f"context.{v}" for v in re.findall(r"\bcontext\.(\w+)", ex)]
                + [f'globalMap « {v} »' for v in re.findall(r'globalMap\.get\(\s*"([^"]+)"', ex)]))
            c["origine"] = ", ".join(autres)
            if len(sources) == 1:
                motif, fin = "", 0
                for (a, b), _ in refs:
                    motif, fin = motif + ex[fin:a] + "X", b
                motif += ex[fin:]
                c["cle"] = _cle_calcul(motif)
                motifs.setdefault(c["cle"], [motif, 0])[1] += 1
        colonnes.append(c)
    repetes = sorted((k for k, (_, n) in motifs.items() if n > 1), key=lambda k: -motifs[k][1])
    numero = {k: i for i, k in enumerate(repetes, 1)}
    for c in colonnes:
        k = c.pop("cle", None)
        c["calcul"] = numero.get(k)
    return {"colonnes": colonnes,
            "calculs": [{"numero": numero[k], "calcul": motifs[k][0], "colonnes": motifs[k][1]} for k in repetes]}


def categories(colonnes):
    """Colonnes d'un mapping rangées comme colonnes_tmap (pour bilan_sortie)."""
    r = {"calculees": [], "recopiees": [], "renommees": [], "constantes": [], "vides": []}
    cle = {"calculée": "calculees", "recopiée": "recopiees", "renommée": "renommees", "constante": "constantes",
           "vide": "vides"}
    for c in colonnes:
        r[cle[c["regle"]]].append(c["cible"])
    return r


def lire_tmap(node):
    """Contenu d'un tMap pour les règles d'analyse : entrées (la première est le flux principal ; « externe » pour une
    jointure left), clés de jointure, variables et mapping complet de chaque sortie (mapping_sortie)."""
    entrees, variables, sorties = [], [], []
    for d in node:
        if _local(d) != "nodeData":
            continue
        for t in d:
            genre = _local(t)
            lignes = [(e.get("name") or "", " ".join((e.get("expression") or "").split()))
                      for e in t if _local(e) == "mapperTableEntries"]
            if genre == "inputTables":
                entrees.append({"nom": t.get("name", ""), "externe": t.get("innerJoin") != "true",
                                "mode": t.get("lookupMode") or "LOAD_ONCE",
                                "cles": [(n, ex) for n, ex in lignes if ex]})
            elif genre == "varTables":
                variables += lignes
            elif genre == "outputTables":
                sorties.append((t.get("name", ""), t))
    flux = [e["nom"] for e in entrees] + ["Var"]
    return {"entrees": entrees, "variables": variables,
            # « Die on error » décoché : une sortie ErrorReject reçoit les lignes dont une expression échoue.
            "erreurs_captees": any(t.get("isErrorRejectTable") == "true" for _, t in sorties),
            "sorties": [{"nom": n, "rejet": t.get("reject") == "true" or t.get("rejectInnerJoin") == "true",
                         **mapping_sortie(t, flux)} for n, t in sorties]}


def _sous_noeuds(n):
    return [c for c in n if _local(c) == "children"]


def _feuilles(n):
    """Éléments sans enfant d'un arbre de tXMLMap (une colonne plate est sa propre feuille)."""
    enfants = _sous_noeuds(n)
    if not enfants:
        return [n]
    return [f for c in enfants for f in _feuilles(c)]


def _chemin_xml(arbre, x):
    """« sortie.body:/root/code » → « body:/root/code » ; une colonne plate garde son nom."""
    xpath = x.get("xpath") or ""
    return xpath[len(arbre) + 1:] if xpath.startswith(arbre + ".") and ":" in xpath else (x.get("name") or "")


def lire_xmlmap(node):
    """Contenu d'un tXMLMap (TalendXMLMap:XmlMapData), dans la forme de lire_tmap pour les règles, plus :
    - entrées : flux principal puis lookups (lookup="true"), jointure interne (innerJoin), clés (nœuds de l'arbre du
      lookup qui portent une expression), mode de chargement, filtre, éléments de boucle des documents XML ;
    - variables (varTables) ;
    - sorties : une ligne de mapping par colonne plate ou par élément ou attribut d'un document XML écrit
      (les déclarations d'espace de noms sont ignorées), filtre, rejets, élément de boucle."""
    entrees, variables, sorties = [], [], []
    for d in node:
        if _local(d) != "nodeData":
            continue
        for t in d:
            genre, nom = _local(t), t.get("name", "")
            if genre == "inputTrees":
                tous = [x for n in t if _local(n) == "nodes" for x in n.iter() if _local(x) in ("nodes", "children")]
                cles = [(_chemin_xml(nom, x), _une_ligne(x.get("expression"))) for x in tous
                        if _une_ligne(x.get("expression"))]
                entrees.append({"nom": nom, "principal": t.get("lookup") != "true",
                                "externe": t.get("innerJoin") != "true", "cles": cles,
                                "mode": t.get("lookupMode", ""), "correspondance": t.get("matchingMode", ""),
                                "filtre": _une_ligne(t.get("expressionFilter"))
                                if t.get("activateExpressionFilter") == "true" else "",
                                "boucles": [_chemin_xml(nom, x) for x in tous if x.get("loop") == "true"]})
            elif genre == "varTables":
                variables += [(x.get("name") or "", _une_ligne(x.get("expression"))) for x in t if _local(x) == "nodes"]
            elif genre == "outputTrees":
                lignes, boucles = [], []
                for n in t:
                    if _local(n) != "nodes":
                        continue
                    boucles += [_chemin_xml(nom, x) for x in n.iter() if x.get("loop") == "true"]
                    for f in _feuilles(n):
                        if f.get("nodeType") == "NAME_SPACE":
                            continue
                        lignes.append({"cible": _chemin_xml(nom, f), "type": (f.get("type") or "").removeprefix("id_"),
                                       "nullable": f.get("nullable") != "false", "expression": f.get("expression")})
                sorties.append({"nom": nom, "lignes": lignes, "boucles": boucles,
                                "filtre": _une_ligne(t.get("expressionFilter"))
                                if t.get("activateExpressionFilter") == "true" else "",
                                "rejet": t.get("reject") == "true" or t.get("rejectInnerJoin") == "true"
                                or t.get("errorReject") == "true",
                                "rejet_jointure": t.get("rejectInnerJoin") == "true",
                                "rejet_erreur": t.get("errorReject") == "true"})
    flux = [e["nom"] for e in entrees] + ["Var"]
    for s in sorties:
        s.update(mapping_lignes(s.pop("lignes"), flux))
    return {"entrees": entrees, "variables": variables, "sorties": sorties,
            "erreurs_captees": any(s["rejet_erreur"] for s in sorties)}


def _une_ligne(v):
    return " ".join((v or "").split())


def lire_eltmap(node):
    """Contenu d'un ELT Map (tELTMap, tELTOracleMap, tELTMSSqlMap…), même format pour toutes les bases :
    - entrées : table (et alias), jointure (INNER_JOIN, LEFT_OUTER_JOIN…, NO_JOIN pour la première et pour une
      table simplement citée), conditions « table.COLONNE opérateur expression » (ON d'une jointure, sinon WHERE) ;
    - sorties : mapping complet (mapping_sortie, expressions SQL), conditions WHERE et clauses libres
      (GROUP BY, ORDER BY… : FilterEntries de type OTHER_FILTER), type des colonnes lu dans le schéma de sortie."""
    entrees, sorties, schemas = [], [], {}
    for m in node:
        if _local(m) == "metadata":
            schemas[m.get("name", "")] = {c.get("name"): (c.get("sourceType") or (c.get("type") or "").removeprefix("id_"))
                                          + (f"({c.get('length')})" if c.get("sourceType") in ("VARCHAR", "VARCHAR2", "CHAR", "NVARCHAR", "NVARCHAR2")
                                             and c.get("length") not in (None, "", "-1", "0") else "")
                                          for c in m if _local(c) == "column"}
    for d in node:
        if _local(d) != "nodeData":
            continue
        for t in d:
            genre = _local(t)
            if genre == "InputTables":
                nom = t.get("alias") or t.get("name", "")
                conditions = [f"{nom}.{e.get('name')} {e.get('operator') or '='} {_une_ligne(e.get('expression'))}"
                              for e in t if _local(e) in ENTREES_MAPPING and _une_ligne(e.get("expression"))]
                entrees.append({"nom": nom, "table": t.get("tableName") or t.get("name", ""),
                                "alias": t.get("alias") or "", "jointure": t.get("joinType") or "NO_JOIN",
                                "conditions": conditions})
            elif genre == "OutputTables":
                filtres = [(f.get("filterKind") or "WHERE_FILTER", _une_ligne(f.get("expression")))
                           for f in t if _local(f) == "FilterEntries"]
                sorties.append({"nom": t.get("name", ""), "table": t.get("tableName") or t.get("name", ""), "_t": t,
                                "where": [x for k, x in filtres if x and k != "OTHER_FILTER"],
                                "autres": [x for k, x in filtres if x and k == "OTHER_FILTER"]})
    flux = list(dict.fromkeys([e["nom"] for e in entrees] + [e["table"] for e in entrees]))
    for s in sorties:
        t = s.pop("_t")
        s["mapping"] = mapping_sortie(t, flux)
        s["bilan"] = bilan_sortie(colonnes_tmap(t))
        types = schemas.get(s["nom"], {})
        for c in s["mapping"]["colonnes"]:
            c["type"] = c["type"] or types.get(c["cible"], "")
    return {"entrees": entrees, "sorties": sorties}


def jointure_elt(e):
    """« jointure interne sur COUNTRYCODE » ; rien pour la table principale ou une table simplement citée."""
    if e["jointure"] not in JOINTURES_ELT:
        return ""
    cles = [c.split(" ", 1)[0].split(".", 1)[-1] for c in e["conditions"]]
    return JOINTURES_ELT[e["jointure"]][1] + (" sur " + ", ".join(cles) if cles else
                                               "" if e["jointure"] == "CROSS_JOIN" else " sans condition")


def requete_elt(info, sortie, cible="", action="INSERT"):
    """Requête que Talend envoie à la base pour une sortie d'ELT Map, reconstituée comme le fait le Studio :
    INSERT INTO cible (colonnes) SELECT expressions FROM … JOIN … ON (…) WHERE … puis les clauses libres.
    Les colonnes sans expression ne sont pas écrites. Pour UPDATE ou DELETE, Talend construit sa requête autour de
    cette sélection : on la montre précédée d'un commentaire, sans inventer la forme exacte."""
    colonnes = [c for c in sortie["mapping"]["colonnes"] if c["expression"]]
    cible = cible or sortie["table"]
    lignes = []
    if action in ("", "INSERT"):
        lignes.append(f"INSERT INTO {cible} ({', '.join(c['cible'] for c in colonnes)})")
    else:
        lignes.append(f"-- {ACTIONS_DONNEES.get(action, action.lower())} de {cible}, à partir de :")
    lignes.append("SELECT")
    lignes += [f"  {c['expression']}{',' if i < len(colonnes) - 1 else ''}" for i, c in enumerate(colonnes)]
    citees, jointures, where = [], [], []
    for i, e in enumerate(info["entrees"]):
        table = e["table"] + (f" {e['alias']}" if e["alias"] else "")
        if i and e["jointure"] in JOINTURES_ELT:
            on = f" ON ({' AND '.join(e['conditions'])})" if e["conditions"] and e["jointure"] != "CROSS_JOIN" else ""
            jointures.append(f"  {JOINTURES_ELT[e['jointure']][0]} {table}{on}")
        else:  # table principale, ou table simplement citée : ses conditions vont dans le WHERE
            citees.append(table)
            where += e["conditions"]
    if citees:
        lignes.append("FROM " + ", ".join(citees))
    lignes += jointures
    where += sortie["where"]
    if where:
        lignes.append("WHERE " + "\n  AND ".join(where))
    lignes += sortie["autres"]
    return "\n".join(lignes)


def parametres_utiles(node):
    """Règle générique (tFileCopy, tFileList, tFileDelete, tREST…) : les paramètres renseignés, tels qu'écrits.
    Retirés : affichage du Studio, valeurs vides ou « false ». Un mot de passe (champ PASSWORD ou nom qui y fait
    penser) n'est jamais affiché : « (masqué) »."""
    res = []
    for e in node:
        if _local(e) != "elementParameter":
            continue
        nom, champ, valeur = e.get("name") or "", e.get("field") or "", e.get("value")
        if nom in PARAMETRES_STUDIO or champ not in CHAMPS_AFFICHES or e.get("show") == "false":
            continue
        if champ == "TABLE":
            lignes, ligne = [], []
            for v in e:
                if ligne and v.get("elementRef") in {x[0] for x in ligne}:
                    lignes.append(ligne)
                    ligne = []
                ligne.append((v.get("elementRef") or "", v.get("value") or ""))
            if ligne:
                lignes.append(ligne)
            texte_table = chr(10).join(", ".join(f"{k} = {'(masqué)' if SECRET.search(k) else v}" for k, v in l if v)
                                     for l in lignes)
            if texte_table.strip():
                res.append([nom, texte_table])
            continue
        if valeur is None or valeur.strip() in ("", '""', "false"):
            continue
        if champ == "PASSWORD" or SECRET.search(nom):
            valeur = "(masqué)"
        res.append([nom, brut(valeur)])
    if len(res) > MAX_PARAMETRES:
        res = res[:MAX_PARAMETRES] + [["…", f"{len(res) - MAX_PARAMETRES} autres paramètres"]]
    return res


def _court(v, n=34):
    v = " ".join((v or "").split())
    return v if len(v) <= n else v[:n - 1] + "…"


def _base_nom(chemin):
    """« F:/in/" + context.x + "/fic_*.csv » → « fic_*.csv »."""
    chemin = (chemin or "").replace("\\", "/")
    return chemin.rsplit("/", 1)[-1] or chemin


def role_de(t, sortants_lookup):
    if t in TRANSFORMATIONS and t != "tReplicate":
        return "filtre" if t == "tFilterRow" else "transfo"
    if t.startswith("tFileInput") or t in ("tHashInput", "tFixedFlowInput", "tRowGenerator", "tFileList") or \
            (BASE.match(t) and t.endswith("Input")) or re.search(r"(Input|GetUpdated|GetDeleted|Client|REST|SOAP)$", t):
        return "lookup" if sortants_lookup else "source"
    if t.startswith("tFileOutput") or t in ("tHashOutput", "tBufferOutput") or ECRITURE.search(t):
        return "cible"
    if BASE.match(t) and t.endswith("Row"):
        return "sql"
    if t.endswith("SP") or t == "tRunJob":
        return "appel"
    if t in TECHNIQUES or CONNEXION.search(t):
        return "technique"
    return "transfo"


class Deroule:
    def __init__(self, racine, joblets=(), tables=(), ressources=(), joblets_erreur=()):
        self.racine = racine
        self.joblets = set(joblets)
        self.joblets_erreur = set(joblets_erreur)
        self.noeuds, self.ordre, self.desactives = {}, [], 0
        for node in racine.iter():
            if _local(node) != "node":
                continue
            p = _params(node)
            nom = p.get("UNIQUE_NAME", "")
            if p.get("ACTIVATE", "true") == "false":
                self.desactives += 1
                continue
            self.noeuds[nom] = {"node": node, "type": node.get("componentName") or "", "p": p,
                                "pos": (int(node.get("posY") or 0), int(node.get("posX") or 0))}
            self.ordre.append(nom)
        self.liens = []
        for c in racine:
            if _local(c) != "connection":
                continue
            p = _params(c)
            if p.get("ACTIVATE", "true") == "false" or c.get("source") not in self.noeuds \
                    or c.get("target") not in self.noeuds:
                continue
            nom = c.get("connectorName", "")
            style = NOMS_DECLENCHEURS.get(nom, c.get("lineStyle", "0"))
            if nom.startswith("TRIGGER_OUTPUT"):
                style = "1"
            self.liens.append({"de": c.get("source"), "a": c.get("target"), "nom": nom, "style": style,
                               "libelle": c.get("label", ""), "meta": c.get("metaname", ""),
                               "condition": p.get("CONDITION", "")})
        self.tables = {}
        for t in tables:
            self.tables.setdefault(t["composant"], []).append(t)
        self.ressources = {}
        for r in ressources:
            self.ressources.setdefault(r.get("composant", ""), []).append(r)
        self.memoires = self._memoires()

    def _memoires(self):
        """Mémoires tampons (tHashOutput → tHashInput) : {composant: « mémoire DWH.T »}, nommées d'après la source
        qui les remplit, pour qu'un lookup « tHashInput_3 » se lise « mémoire DWH.PVO_DIM_CLIENT »."""
        pred = {}
        for l in self.liens:
            if l["style"] not in DECLENCHEURS:
                pred.setdefault(l["a"], []).append(l["de"])
        noms = {}
        for n, x in self.noeuds.items():
            if x["type"] in ("tHashOutput", "tBufferOutput"):
                vus, pile, sources = set(), list(pred.get(n, [])), []
                while pile:
                    m = pile.pop()
                    if m in vus:
                        continue
                    vus.add(m)
                    if not pred.get(m):
                        titre = self._titre_noeud(m, False)[0]
                        if titre != m:
                            sources.append(titre)
                    pile.extend(pred.get(m, []))
                noms[n] = "mémoire " + (self._enum(sorted(set(sources)), 1) if sources else n)
        for n, x in self.noeuds.items():
            if x["type"] == "tHashInput":
                # LINK_WITH vaut « true » : le tHashOutput lié est dans LIST.
                lie = texte(x["p"].get("LIST", ""))
                if lie in noms:
                    noms[n] = noms[lie]
        return noms

    # --- Étapes (sous-jobs) -----------------------------------------------------------------------------------
    def etapes(self):
        parent = {n: n for n in self.noeuds}

        def trouver(n):
            while parent[n] != n:
                parent[n] = parent[parent[n]]
                n = parent[n]
            return n
        for l in self.liens:
            if l["style"] not in DECLENCHEURS:
                a, b = trouver(l["de"]), trouver(l["a"])
                if a != b:
                    parent[b] = a
        groupes = {}
        for n in self.ordre:
            groupes.setdefault(trouver(n), []).append(n)
        rang = {n: i for i, n in enumerate(self.ordre)}
        return {g[0]: g for g in sorted(groupes.values(), key=lambda g: rang[g[0]])}

    def resultat(self):
        groupes = self.etapes()
        de = {n: cle for cle, g in groupes.items() for n in g}
        suites = {cle: {"ok": [], "erreur": [], "si": [], "synchro": [], "parallele": []} for cle in groupes}
        entrants = set()
        for l in self.liens:
            genre = DECLENCHEURS.get(l["style"])
            if not genre:
                continue
            a, b = de[l["de"]], de[l["a"]]
            if a == b:
                continue
            suite = (b, _court(texte(l["condition"]), 120)) if genre == "si" else b
            if suite not in suites[a][genre]:
                suites[a][genre].append(suite)
            entrants.add(b)
        etapes = {cle: self.etape(cle, g) for cle, g in groupes.items()}
        for cle, s in suites.items():
            etapes[cle]["erreur"] = s["erreur"]
        vus = set()

        def chaine(cle):
            items = []
            while cle:
                if cle in vus:
                    items.append({"renvoi": cle})
                    break
                vus.add(cle)
                s = suites[cle]
                if etapes[cle]["type"] == "parallele":
                    items.append({"parallele": [chaine(b) for b in s["parallele"]], "etape": cle})
                else:
                    items.append({"etape": cle})
                for b, condition in s["si"]:
                    items.append({"si": condition, "suite": chaine(b)})
                suivantes = s["ok"] + s["synchro"]
                for b in suivantes[:-1]:
                    items.extend(chaine(b))
                cle = suivantes[-1] if suivantes else None
            return items
        racines = [c for c in groupes if c not in entrants]
        # Gestion d'erreur (tLogCatcher, joblet qui en contient un) : elle écoute tout le job, hors séquence.
        ecoute = [c for c in racines if etapes[c]["type"] == "erreurs"]
        racines = [c for c in racines if c not in ecoute]
        debut = [c for c in racines if etapes[c]["type"] == "prejob"]
        fin = [c for c in racines if etapes[c]["type"] == "postjob"]
        sequence = []
        for c in debut + [c for c in racines if c not in debut and c not in fin] + fin:
            items = chaine(c)
            if etapes[c]["type"] in ("prejob", "postjob"):
                # Tout ce que le pré-job (ou le post-job) enchaîne lui appartient : un seul bloc.
                sequence.append({"etape": c, "bloc": etapes[c]["type"], "suite": items[1:]})
            else:
                sequence.extend(items)
        # Étapes lancées seulement en cas d'erreur : jamais dans la séquence principale.
        for cle, s in suites.items():
            for b in s["erreur"]:
                if b not in vus:
                    vus.add(b)
                    for x in self._chaine_erreur(b, suites, vus):
                        etapes[x]["sur_erreur"] = True
        return {"etapes": etapes, "sequence": sequence, "ecoute": [chaine(c) for c in ecoute],
                "desactives": self.desactives}

    @staticmethod
    def _chaine_erreur(cle, suites, vus):
        """L'étape lancée sur erreur et tout ce qu'elle déclenche à son tour."""
        res, pile = [cle], [cle]
        while pile:
            courante = pile.pop()
            s = suites[courante]
            for b in s["ok"] + s["synchro"] + s["parallele"] + s["erreur"] + [x[0] for x in s["si"]]:
                if b not in vus:
                    vus.add(b)
                    res.append(b)
                    pile.append(b)
        return res

    # --- Une étape ----------------------------------------------------------------------------------------------
    def etape(self, cle, composants):
        types = [self.noeuds[n]["type"] for n in composants]
        rien_que = lambda ens: all(t in ens or CONNEXION.search(t) for t in types)
        joblets = [t for t in types if t in self.joblets or (not re.match(r"^t[A-Z]", t))]
        if any(t in ECOUTEURS_ERREUR or t in self.joblets_erreur for t in types):
            genre = "erreurs"
        elif "tPrejob" in types:
            genre = "prejob"
        elif "tPostjob" in types:
            genre = "postjob"
        elif types == ["tParallelize"]:
            genre = "parallele"
        elif joblets and all(t in joblets or t in TECHNIQUES or CONNEXION.search(t) for t in types):
            genre = "appel"
        elif any(role_de(t, False) in ("source", "lookup", "cible", "transfo", "filtre") and
                 t not in TECHNIQUES for t in types):
            genre = "donnees"
        elif any(BASE.match(t) and t.endswith("Row") for t in types):
            genre = "sql"
        elif "tRunJob" in types or joblets:
            genre = "appel"
        elif any(t.endswith("SP") for t in types) and not self._journalisation(composants):
            genre = "appel"
        else:
            genre = "technique"  # journalisation, chronomètre, connexions, commit, tJava seul…
        e = {"id": cle, "type": genre, "composants": composants, "erreur": [], "sur_erreur": False}
        e.update(self._titre(genre, composants))
        e["noeuds"], e["liens"] = self.graphe(composants)
        # Tables et fichiers touchés par l'étape (vue d'ensemble du job).
        lues, ecrites = [], []
        for n in composants:
            for t in self.tables.get(n, []):
                # Nom calculé à l'exécution : une entrée par table possible (collecteurs/nom_calcule.py).
                for nom, possible in ([(x, True) for x in t["candidats"]] if t.get("candidats")
                                      else [(self._nom_table(t), False)]):
                    (ecrites if t["mode"] == "écrite" else lues).append(
                        {"nom": nom, "action": (t.get("action") or "").lower(), "composant": n,
                         "lookup": any(l["de"] == n and l["style"] == "8" for l in self.liens),
                         **({"possible": True} if possible else {})})
            for r in self.ressources.get(n, []):
                if r.get("format") == "copie":
                    continue
                (ecrites if r.get("mode") == "écrite" else lues).append(
                    {"nom": _base_nom(r.get("motif", "")), "action": "", "composant": n, "fichier": True,
                     "lookup": False})
            if n in self.memoires:  # mémoire tampon : relie l'étape qui la remplit à celles qui la lisent
                (ecrites if self.noeuds[n]["type"] in ("tHashOutput", "tBufferOutput") else lues).append(
                    {"nom": self.memoires[n], "action": "", "composant": n, "memoire": True,
                     "lookup": any(l["de"] == n and l["style"] == "8" for l in self.liens)})
            if self.noeuds[n]["type"].endswith("Output") and self.noeuds[n]["p"].get("TABLE_ACTION") not in (None, "", "NONE"):
                for t in ecrites:
                    if t["composant"] == n:
                        t["action"] = ACTIONS_TABLE.get(self.noeuds[n]["p"]["TABLE_ACTION"], "") + " puis " + \
                            ACTIONS_DONNEES.get(self.noeuds[n]["p"].get("DATA_ACTION", ""), t["action"])
        e["lues"], e["ecrites"] = lues, ecrites
        return e

    def _journalisation(self, composants):
        """Appel de procédure alimenté par des valeurs fixes (tFixedFlowInput) : journalisation."""
        types = {self.noeuds[n]["type"] for n in composants}
        return "tFixedFlowInput" in types and all(t in TECHNIQUES or t.endswith("SP") or CONNEXION.search(t)
                                                  for t in types)

    def _titre(self, genre, composants):
        noeuds = [self.noeuds[n] for n in composants]
        types = [x["type"] for x in noeuds]
        if genre == "prejob":
            return {"titre": "Pré-job", "resume": "Préparation : " + self._resume_technique(types)}
        if genre == "postjob":
            return {"titre": "Post-job", "resume": "Clôture : " + self._resume_technique(types)}
        if genre == "parallele":
            return {"titre": "Lancement en parallèle", "resume": ""}
        if genre == "erreurs":
            jl = [t for t in types if t in self.joblets_erreur]
            par = f"joblet {self._enum(jl)}" if jl else "tLogCatcher"
            return {"titre": "Gestion des erreurs", "resume": f"{par} : se déclenche à toute erreur du job"}
        if genre == "technique":
            return {"titre": self._libelle_technique(composants), "resume": self._resume_technique(types)}
        if genre == "sql":
            ops = [t for n in composants for t in self.tables.get(n, []) if t["mode"] == "écrite"]
            if ops:
                actions = sorted({(t.get("action") or "écriture").lower() for t in ops})
                verbe = {"truncate": "Vide", "delete": "Supprime dans", "insert": "Insère dans",
                         "update": "Met à jour", "merge": "Fusionne dans"}.get(actions[0], "Modifie")
                return {"titre": f"{verbe} {self._enum([self._nom_table(t) for t in ops])}",
                        "resume": "Requête SQL saisie dans " + ", ".join(n for n in composants if n in self.tables)}
            return {"titre": "Requête SQL", "resume": ", ".join(composants)}
        if genre == "appel":
            sous = [texte(x["p"].get("PROCESS", "")) for x in noeuds if x["type"] == "tRunJob"]
            sps = [texte(x["p"].get("SP_NAME", "")) for x in noeuds if x["type"].endswith("SP")]
            jl = [x["type"] for x in noeuds if x["type"] in self.joblets or not re.match(r"^t[A-Z]", x["type"])]
            if sous:
                return {"titre": "Lance " + self._enum(sous), "resume": "sous-job (tRunJob)"}
            if sps:
                return {"titre": "Appelle " + self._enum(sps), "resume": "procédure stockée"}
            return {"titre": "Joblet " + self._enum(jl), "resume": "joblet"}
        cibles = [self._titre_noeud(n)[0] for n in composants if role_de(self.noeuds[n]["type"], False) == "cible"]
        sources = [self._titre_noeud(n)[0] for n in composants
                   if role_de(self.noeuds[n]["type"], False) in ("source", "lookup")
                   and self.noeuds[n]["type"] != "tFixedFlowInput"]
        memoire = [n for n in composants if role_de(self.noeuds[n]["type"], False) == "cible"]
        if cibles and all(n in self.memoires for n in memoire):
            titre = "Met en " + self._enum(cibles)
            return {"titre": titre, "resume": "mémoire tampon (tHashOutput) relue plus loin dans le job"}
        if cibles:
            titre = "Charge " + self._enum(cibles)
        elif sources:
            titre = "Lit " + self._enum(sources)
        else:
            titre = "Traitement de données"
        resume = ("depuis " + self._enum(sources)) if cibles and sources else ""
        return {"titre": titre, "resume": resume}

    @staticmethod
    def _enum(noms, maximum=2):
        noms = list(dict.fromkeys(n for n in noms if n))
        if len(noms) <= maximum:
            return " et ".join(noms)
        return ", ".join(noms[:maximum]) + f" et {len(noms) - maximum} autre{'s' if len(noms) - maximum > 1 else ''}"

    def _libelle_technique(self, composants):
        types = {self.noeuds[n]["type"] for n in composants}
        if any(t.endswith("SP") for t in types) or "tLogRow" in types:
            return "Journalisation"
        if any(CONNEXION.search(t) for t in types):
            if any(t.endswith("Commit") for t in types):
                return "Validation (commit)"
            if any(t.endswith("Close") for t in types):
                return "Fermeture des connexions"
            return "Ouverture des connexions"
        if "tDie" in types or "tWarn" in types:
            return "Arrêt en erreur"
        if types & {"tChronometerStart", "tChronometerStop"}:
            return "Chronomètre"
        if types == {"tJava"}:
            return "Code Java"
        return "Étape technique"

    @staticmethod
    def _resume_technique(types):
        parts = []
        if any(t.endswith("Connection") for t in types):
            parts.append(f"{sum(1 for t in types if t.endswith('Connection'))} connexion(s) ouverte(s)")
        if any(t.endswith("Close") for t in types):
            parts.append("connexions fermées")
        if any(t.endswith("Commit") for t in types):
            parts.append("validation (commit)")
        if any(t.endswith("SP") for t in types):
            parts.append("procédure de journalisation")
        if "tLogRow" in types or "tContextDump" in types:
            parts.append("affichage dans la console")
        if any(t.startswith("tChronometer") for t in types):
            parts.append("chronomètre")
        if "tDie" in types:
            parts.append("arrêt du job (tDie)")
        if "tJava" in types:
            parts.append("code Java")
        return ", ".join(parts) or ", ".join(sorted(set(types)))

    # --- Graphe de données d'une étape --------------------------------------------------------------------------
    def _nom_table(self, t):
        if t.get("table"):
            return f"{t['schema']}.{t['table']}" if t.get("schema") else t["table"]
        nom = t.get("nom", "")
        if t.get("candidats"):
            n = len(t["candidats"])
            return (f"une des {n} tables" if n > 1 else t["candidats"][0]) + \
                (f" selon {', '.join(t['expression'])}" if t.get("expression") else "")
        if "globalMap" in nom or "(" in nom:
            return "table au nom calculé" + (f" ({', '.join(t['expression'])})" if t.get("expression") else "")
        return nom

    def _titre_noeud(self, n, memoires=True):
        x = self.noeuds[n]
        t, p = x["type"], x["p"]
        if memoires and n in getattr(self, "memoires", {}):
            return (self.memoires[n], n)
        tables = self.tables.get(n, [])
        if ELT_MAP.match(t):
            return ("Mapping SQL (ELT)", n)
        if (BASE.match(t) or ELT_TABLE.match(t)) and tables:
            ecrites = [y for y in tables if y["mode"] == "écrite"]
            choix = ecrites or tables
            noms = list(dict.fromkeys(self._nom_table(y) for y in choix))
            return (self._enum(noms, 1), t)
        if BASE.match(t) and texte(p.get("TABLE")):
            return (texte(p.get("TABLE")), t)
        if self.ressources.get(n):
            return (_base_nom(self.ressources[n][0].get("motif", "")), t)
        if t.startswith("tFile") and p.get("FILENAME"):
            return (_base_nom(texte(p["FILENAME"])), t)
        if t == "tRunJob":
            return (texte(p.get("PROCESS", "")) or "sous-job", t)
        if t.endswith("SP") and p.get("SP_NAME"):
            return (texte(p["SP_NAME"]), t)
        if t in TRANSFORMATIONS:
            return (TRANSFORMATIONS[t], n)
        return (n, t)

    def graphe(self, composants):
        dans = set(composants)
        liens = [l for l in self.liens if l["de"] in dans and l["a"] in dans and l["style"] not in DECLENCHEURS]
        lookups_sortants = {l["de"] for l in liens if l["style"] == "8"}
        noeuds, aretes = [], []
        sorties_tmap = {}  # (tMap, nom de sortie) → (id du nœud de filtre ou None, rejet)
        for n in composants:
            x = self.noeuds[n]
            role = role_de(x["type"], n in lookups_sortants)
            titre, sous_titre = self._titre_noeud(n)
            noeud = {"id": n, "type": x["type"], "role": role, "titre": titre, "sous_titre": sous_titre,
                     "pos": x["pos"], "details": self.details(n)}
            if role == "cible":
                noeud["sous_titre"] = n + self._action_cible(n)
            if x["type"] in MAPPERS:
                info = self._mapper(n)
                noeud["sous_titre"] = n + (f" · {info['resume']}" if info["resume"] else "")
                noeud["mapping"] = [{"nom": so["nom"], "bilan": bilan_sortie(so["detail"]), "filtre": so["filtre"],
                                     **so["mapping"]} for so in info["sorties"]]
                for s in info["sorties"]:
                    filtre = None
                    if s["filtre"]:
                        filtre = f"{n}:{s['nom']}"
                        noeuds.append({"id": filtre, "type": "filtre tMap", "role": "filtre",
                                       "titre": "Filtre", "sous_titre": _court(s["filtre"], 30),
                                       "pos": (x["pos"][0], x["pos"][1] + 1),
                                       "details": [["Sortie du tMap", s["nom"]], ["Condition", s["filtre"]]]})
                        aretes.append({"de": n, "a": filtre, "genre": "rejet" if s["rejet"] else "principal",
                                       "libelle": s["nom"]})
                    sorties_tmap[(n, s["nom"])] = (filtre, s["rejet"])
                noeud["entrees"] = info["entrees"]
            elif ELT_MAP.match(x["type"]):
                info = self._eltmap(n)
                jointures = [j for j in (jointure_elt(e) for e in info["entrees"]) if j]
                noeud["sous_titre"] = n + (f" · {self._enum(jointures, 1)}" if jointures else "") + " · exécuté par la base"
                noeud["mapping"] = [{"nom": s["cible"], "bilan": s["bilan"], "filtre": " AND ".join(s["where"]),
                                     **s["mapping"]} for s in info["sorties"]]
                for s in info["sorties"]:
                    filtre = None
                    if s["where"]:
                        filtre = f"{n}:{s['nom']}"
                        condition = " AND ".join(s["where"])
                        noeuds.append({"id": filtre, "type": "filtre ELT", "role": "filtre", "titre": "Filtre",
                                       "sous_titre": _court(condition, 30), "pos": (x["pos"][0], x["pos"][1] + 1),
                                       "details": [["Sortie", s["cible"]], ["Condition (SQL)", condition]]})
                        aretes.append({"de": n, "a": filtre, "genre": "principal", "libelle": s["table"]})
                    sorties_tmap[(n, s["nom"])] = (filtre, False)
            noeuds.append(noeud)
        for l in liens:
            genre = {"8": "lookup", "7": "iteration"}.get(l["style"], "principal")
            if l["nom"] in ("REJECT", "DUPLICATE", "FAULT"):
                genre = "rejet"
            de = l["de"]
            filtre, rejet = sorties_tmap.get((de, l["libelle"])) or sorties_tmap.get((de, l["meta"]), (None, False))
            if rejet:
                genre = "rejet"
            if filtre:
                de = filtre
            libelle = l["libelle"] if genre != "iteration" else "pour chaque ligne"
            if self.noeuds[l["a"]]["type"] in MAPPERS and genre == "lookup":
                cle = next((e for e in self._mapper(l["a"])["entrees"]
                            if e["nom"] == l["libelle"]), None)
                if cle and cle.get("jointure"):
                    libelle = cle["jointure"]
            if ELT_MAP.match(self.noeuds[l["a"]]["type"]):
                e = next((e for e in self._eltmap(l["a"])["entrees"] if l["libelle"] in (e["nom"], e["table"])), None)
                if e and jointure_elt(e):
                    libelle = jointure_elt(e)
            aretes.append({"de": de, "a": l["a"], "genre": genre, "libelle": libelle})
        cibles_rejet = {a["a"] for a in aretes if a["genre"] == "rejet"}
        for noeud in noeuds:
            if noeud["id"] in cibles_rejet and noeud["role"] in ("cible", "technique", "transfo"):
                noeud["rejet"] = True
        return noeuds, aretes

    def _action_cible(self, n):
        p = self.noeuds[n]["p"]
        ops = []
        if p.get("TABLE_ACTION") and p["TABLE_ACTION"] != "NONE":
            ops.append(ACTIONS_TABLE.get(p["TABLE_ACTION"], p["TABLE_ACTION"].lower()))
        if p.get("DATA_ACTION"):
            ops.append(ACTIONS_DONNEES.get(p["DATA_ACTION"], p["DATA_ACTION"].lower()))
        return (" · " + " puis ".join(ops)) if ops else ""

    def _eltmap(self, n):
        """ELT Map lu une fois (lire_eltmap) ; chaque sortie reçoit la vraie table écrite (celle du tELT…Output relié,
        schéma résolu) et la requête reconstituée."""
        cache = self.__dict__.setdefault("_cache_elt", {})
        if n not in cache:
            info = lire_eltmap(self.noeuds[n]["node"])
            for s in info["sorties"]:
                lien = next((l for l in self.liens if l["de"] == n and s["nom"] in (l["meta"], l["libelle"])), None) \
                    or next((l for l in self.liens if l["de"] == n and l["libelle"] == s["table"]), None)
                cible, action = s["table"], "INSERT"
                if lien:
                    tables = self.tables.get(lien["a"], [])
                    cible = self._nom_table(tables[0]) if tables else cible
                    action = self.noeuds[lien["a"]]["p"].get("DATA_ACTION") or "INSERT"
                s["cible"], s["action"] = cible, action
                s["requete"] = requete_elt(info, s, cible, action)
            cache[n] = info
        return cache[n]

    def _tmap(self, node):
        entrees, sorties, variables = [], [], []
        for d in node:
            if _local(d) != "nodeData":
                continue
            for t in d:
                genre = _local(t)
                if genre == "inputTables":
                    cles = [f"{e.get('name')} = {' '.join((e.get('expression') or '').split())}" for e in t
                            if _local(e) == "mapperTableEntries" and (e.get("expression") or "").strip()]
                    principal = not entrees
                    jointure = "" if principal else (
                        ("jointure interne" if t.get("innerJoin") == "true" else "jointure externe (left)")
                        + (" sur " + ", ".join(c.split(" = ")[0] for c in cles) if cles else " sans clé"))
                    entrees.append({"nom": t.get("name", ""), "principal": principal, "jointure": jointure,
                                    "cles": cles, "mode": MODES_LOOKUP.get(t.get("lookupMode", ""), ""),
                                    "correspondance": CORRESPONDANCES.get(t.get("matchingMode", ""), ""),
                                    "filtre": texte(t.get("expressionFilter"))
                                    if t.get("activateExpressionFilter") == "true" else ""})
                elif genre == "varTables":
                    # Toutes les variables, dans l'ordre du Studio, même une simple recopie ou une variable vide.
                    variables += [f"{e.get('name')} = {' '.join((e.get('expression') or '').split()) or '(vide)'}"
                                  for e in t if _local(e) == "mapperTableEntries"]
                elif genre == "outputTables":
                    sorties.append({"nom": t.get("name", ""), "detail": colonnes_tmap(t), "_table": t,
                                    "filtre": texte(t.get("expressionFilter"))
                                    if t.get("activateExpressionFilter") == "true" else "",
                                    "rejet": t.get("reject") == "true" or t.get("rejectInnerJoin") == "true",
                                    "rejet_jointure": t.get("rejectInnerJoin") == "true",
                                    "colonnes": sum(1 for e in t if _local(e) == "mapperTableEntries")})
        flux = [e["nom"] for e in entrees] + ["Var"]
        for sortie in sorties:
            sortie["mapping"] = mapping_sortie(sortie.pop("_table"), flux)
        return {"entrees": entrees, "sorties": sorties, "variables": variables,
                "resume": self._resume_mapping(entrees, sorties)}

    def _xmlmap(self, node):
        """tXMLMap dans la forme de _tmap (lire_xmlmap), avec les éléments de boucle des documents XML."""
        info = lire_xmlmap(node)
        entrees = []
        for e in info["entrees"]:
            cles = [f"{k} = {ex}" for k, ex in e["cles"]]
            jointure = "" if e["principal"] else (
                ("jointure interne" if not e["externe"] else "jointure externe (left)")
                + (" sur " + ", ".join(k for k, _ in e["cles"]) if cles else " sans clé"))
            entrees.append({"nom": e["nom"], "principal": e["principal"], "jointure": jointure, "cles": cles,
                            "mode": MODES_LOOKUP.get(e["mode"], ""), "filtre": e["filtre"], "boucles": e["boucles"],
                            "correspondance": CORRESPONDANCES.get(e["correspondance"], "")
                            if not e["principal"] else ""})
        sorties = [{"nom": so["nom"], "detail": categories(so["colonnes"]), "filtre": so["filtre"],
                    "rejet": so["rejet"], "rejet_jointure": so["rejet_jointure"], "colonnes": len(so["colonnes"]),
                    "boucles": so["boucles"], "mapping": {"colonnes": so["colonnes"], "calculs": so["calculs"]}}
                   for so in info["sorties"]]
        variables = [f"{v} = {ex or '(vide)'}" for v, ex in info["variables"]]
        return {"entrees": entrees, "sorties": sorties, "variables": variables,
                "resume": self._resume_mapping(entrees, sorties)}

    def _mapper(self, n):
        """tMap ou tXMLMap : même forme (entrées, sorties, variables, résumé), lu une fois."""
        cache = self.__dict__.setdefault("_cache_mapper", {})
        if n not in cache:
            x = self.noeuds[n]
            cache[n] = self._tmap(x["node"]) if x["type"] == "tMap" else self._xmlmap(x["node"])
        return cache[n]

    @staticmethod
    def _resume_mapping(entrees, sorties):
        lookups = [e for e in entrees if not e["principal"]]
        parts = []
        if lookups:
            internes = sum(1 for e in lookups if e["jointure"].startswith("jointure interne"))
            parts.append(f"{len(lookups)} lookup{'s' if len(lookups) > 1 else ''}"
                         + (f" dont {internes} jointure{'s' if internes > 1 else ''} interne{'s' if internes > 1 else ''}"
                            if internes else ""))
        filtres = sum(1 for s in sorties if s["filtre"]) + sum(1 for e in entrees if e["filtre"])
        if filtres:
            parts.append(f"{filtres} filtre{'s' if filtres > 1 else ''}")
        return ", ".join(parts)

    def details(self, n):
        """Ce que la fiche montre au clic sur un nœud : [[libellé, valeur], …]."""
        x = self.noeuds[n]
        t, p, node = x["type"], x["p"], x["node"]
        d = [["Composant", f"{n} ({t})"]]
        libelle = re.sub(r"<[^>]+>|__UNIQUE_NAME__", " ", p.get("LABEL", "")).strip()
        if libelle and libelle != n:
            d.append(["Libellé dans le Studio", " ".join(libelle.split())])
        for y in self.tables.get(n, []):
            action = (y.get("action") or "").lower()
            d.append(["Table " + ("écrite" if y["mode"] == "écrite" else "lue"),
                      self._nom_table(y) + (f" ({action})" if action else "")])
        if (BASE.match(t) or ELT_TABLE.match(t)) and ECRITURE.search(t):
            action = self._action_cible(n)
            if action:
                d.append(["Opérations", action[3:]])
        if p.get("QUERY") and texte(p["QUERY"]):
            d.append(["Requête", brut(p["QUERY"])])  # telle qu'écrite dans le Studio (guillemets, context.x)
        for r in self.ressources.get(n, []):
            d.append(["Fichier ou API", r.get("motif", "")])
        if t in MAPPERS:
            info = self._mapper(n)
            for e in info["entrees"]:
                if e["principal"]:
                    d.append(["Flux principal", e["nom"] + (f" · filtre : {e['filtre']}" if e["filtre"] else "")
                              + "".join(f" · une ligne par élément {b}" for b in e.get("boucles", []))])
                else:
                    d.append([f"Lookup {e['nom']}", "; ".join(v for v in (
                        e["jointure"], e["mode"], e["correspondance"],
                        ("clés : " + " ; ".join(e["cles"])) if e["cles"] else "",
                        ("filtre : " + e["filtre"]) if e["filtre"] else "",
                        "".join(f"une ligne par élément {b}" for b in e.get("boucles", []))) if v)])
            if info["variables"]:
                d.append(["Variables", chr(10).join(info["variables"])])
            for s in info["sorties"]:
                c = s["detail"]
                d.append([f"Sortie {s['nom']}", "; ".join(v for v in (
                    bilan_sortie(c),
                    ("rejet des lignes sans correspondance (jointure interne)" if s["rejet_jointure"] else
                     "rejet des lignes filtrées" if s["rejet"] else ""),
                    ("filtre : " + s["filtre"]) if s["filtre"] else "",
                    "; ".join(f"document XML, un élément {b} par ligne" for b in s.get("boucles", []))) if v)])
        elif ELT_MAP.match(t):
            d.append(["Exécution", "requête SQL exécutée par la base : aucune ligne ne passe par Talend"])
            info = self._eltmap(n)
            for i, e in enumerate(info["entrees"]):
                nom = e["table"] + (f" (alias {e['alias']})" if e["alias"] else "")
                jointure = jointure_elt(e) if i else ""
                d.append([("Table principale" if not i else "Jointure" if jointure else "Table citée") + f" {nom}",
                          "; ".join(v for v in (jointure, ("conditions : " + " AND ".join(e["conditions"]))
                                                if e["conditions"] else "") if v) or "lue"])
            for s in info["sorties"]:
                d.append([f"Sortie {s['cible']}", "; ".join(v for v in (
                    s["bilan"], ("WHERE " + " AND ".join(s["where"])) if s["where"] else "",
                    " ".join(s["autres"])) if v)])
                d.append([f"Requête générée par Talend ({s['cible']}), reconstituée", s["requete"]])
        elif ELT_TABLE.match(t):
            if p.get("ELT_SCHEMA_NAME") and texte(p["ELT_SCHEMA_NAME"]):
                d.append(["Schéma", brut(p["ELT_SCHEMA_NAME"])])
            if p.get("ELT_TABLE_NAME"):
                d.append(["Nom de la table dans le Studio", brut(p["ELT_TABLE_NAME"])])
            if p.get("USE_DIFFERENT_TABLE") == "true" and p.get("DIFFERENT_TABLE_NAME"):
                d.append(["Table réellement écrite", brut(p["DIFFERENT_TABLE_NAME"])])
            if t.endswith("Output") and p.get("USE_WHERE_CONDITIONS_TABLE") != "true" and texte(p.get("WHERE_CLAUSE")):
                d.append(["Condition (UPDATE, DELETE)", brut(p["WHERE_CLAUSE"])])
        elif t == "tFilterRow":
            if p.get("USE_ADVANCED") == "true":
                d.append(["Condition (Java)", texte(p.get("ADVANCED_COND"), 600)])
            conds = [f"{c.get('FUNCTION', '') + '(' if c.get('FUNCTION') else ''}{c.get('INPUT_COLUMN', '')}"
                     f"{')' if c.get('FUNCTION') else ''} {c.get('OPERATOR', '')} {c.get('RVALUE', '')}"
                     for c in _table_param(node, "CONDITIONS")]
            if conds:
                d.append(["Conditions", f" {p.get('LOGICAL_OP', '&&')} ".join(conds)])
        elif t in ("tAggregateRow", "tAggregateSortedRow"):
            groupes = [c.get("INPUT_COLUMN") or c.get("OUTPUT_COLUMN", "") for c in _table_param(node, "GROUPBYS")]
            ops = [f"{c.get('FUNCTION', '')}({c.get('INPUT_COLUMN', '')}) → {c.get('OUTPUT_COLUMN', '')}"
                   for c in _table_param(node, "OPERATIONS")]
            if groupes:
                d.append(["Regroupé par", ", ".join(groupes)])
            if ops:
                d.append(["Calculs", "; ".join(ops)])
        elif t == "tUniqRow":
            cles = [c.get("SCHEMA_COLUMN", "") for c in _table_param(node, "UNIQUE_KEY")
                    if c.get("KEY_ATTRIBUTE") == "true"]
            if cles:
                d.append(["Clé d'unicité", ", ".join(cles)])
        elif t == "tSortRow":
            tri = [f"{c.get('COLNAME', '')} {'décroissant' if c.get('ORDER') == 'desc' else 'croissant'}"
                   for c in _table_param(node, "CRITERIA")]
            if tri:
                d.append(["Tri", ", ".join(tri)])
        elif t in ("tJavaRow", "tJava"):
            if brut(p.get("CODE")):
                d.append(["Code", brut(p["CODE"])])
            if brut(p.get("IMPORT")).strip():
                d.append(["Imports", brut(p["IMPORT"])])
        elif t == "tJavaFlex":
            for nom, libelle in (("CODE_START", "Code de début"), ("CODE_MAIN", "Code principal (chaque ligne)"),
                                 ("CODE_END", "Code de fin"), ("IMPORT", "Imports")):
                if brut(p.get(nom)).strip():
                    d.append([libelle, brut(p[nom])])
        elif t == "tRunJob":
            d.append(["Sous-job", texte(p.get("PROCESS", ""))])
        elif t.endswith("SP"):
            d.append(["Procédure", texte(p.get("SP_NAME", ""))])
        elif t not in SPECIFIQUES and not BASE.match(t):
            d += parametres_utiles(node)
        return d


def derouler(racine, joblets=(), tables=(), ressources=(), joblets_erreur=()):
    """racine : XML du .item déjà lu. Renvoie {"etapes": {id: étape}, "sequence": [...], "desactives": n}."""
    return Deroule(racine, joblets, tables, ressources, joblets_erreur).resultat()
