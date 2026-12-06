"""Règles d'analyse d'un job Talend (docs/design/03-regles-analyse.md). Python déterministe, sans IA ni exécution.

Principe d'expert retenu : un constat = une règle sur un job (avec la liste des composants concernés), pas une
pénalité par composant. Sinon un job à 30 composants désactivés tomberait à E pour un seul défaut.
Note : 100, moins 8 par erreur, 4 par alerte, 1 par info. A ≥ 90, B ≥ 75, C ≥ 60, D ≥ 40, E en dessous.

Les règles qui ont besoin d'autres sources sont appliquées ailleurs, avec les mêmes définitions :
D01 (documentation du .properties) et R08 (version déployée contre Git) dans jobs/analyse.py.
"""

import re
from collections import Counter
from fnmatch import fnmatchcase

# code: (catégorie, gravité, titre, correction)
REGLES = {
    "R01": ("Fiabilité", "erreur", "Conversion de date sans gestion d'erreur",
            "Tester le format (TalendDate.isDate) et envoyer les lignes invalides vers un rejet."),
    "R02": ("Fiabilité", "alerte", "Lignes en erreur ignorées sans trace",
            "Relier le rejet (lien REJECT, sortie de rejet du tMap) à une table ou un fichier d'erreurs, "
            "ou cocher « Arrêter en cas d'erreur »."),
    "R03": ("Fiabilité", "alerte", "Composants désactivés",
            "Supprimer les composants inutiles, ou documenter pourquoi ils sont gardés."),
    "R04": ("Fiabilité", "alerte", "Erreur base ignorée",
            "Activer « Arrêter en cas d'erreur » ou relier la sortie de rejet."),
    "R05": ("Fiabilité", "info", "Pas de gestion d'erreur au niveau du job",
            "Ajouter un sous-job de gestion d'erreur (tLogCatcher, tDie, OnSubjobError)."),
    "R06": ("Fiabilité", "alerte", "Sous-job appelé sans arrêt sur erreur",
            "Activer « Die on child error » du tRunJob, ou tester son code retour."),
    "R07": ("Fiabilité", "alerte", "Nombre de lignes lues limité en dur",
            "Retirer la limite (reste d'un test, le plus souvent) ou la mettre dans une variable de contexte."),
    "R08": ("Fiabilité", "alerte", "Version déployée différente de Git",
            "Republier depuis la branche de PROD, ou documenter l'écart."),
    "R09": ("Fiabilité", "alerte", "Exception avalée dans le Java",
            "Journaliser l'erreur ou la relancer : un catch vide cache les pannes."),
    "R10": ("Fiabilité", "alerte", "Même table touchée par deux branches parallèles",
            "Mettre les deux étapes en séquence, ou vérifier qu'elles ne touchent pas les mêmes lignes."),
    "R11": ("Fiabilité", "alerte", "Plusieurs versions du job tournent",
            "Publier la même version dans tous les workspaces, ou documenter pourquoi elles diffèrent."),
    "R12": ("Fiabilité", "alerte", "Colonne non nulle alimentée par une jointure externe",
            "Tester null dans l'expression (valeur par défaut), passer la jointure en interne avec un rejet, "
            "ou autoriser null sur la colonne cible."),
    "R13": ("Fiabilité", "alerte", "Variable de tMap qui modifie un contexte",
            "Calculer la valeur une fois avant le flux (tJava, tSetGlobalVar) au lieu de modifier le contexte "
            "à chaque ligne dans le tMap."),
    "R14": ("Fiabilité", "alerte", "Conversion de nombre sans protection",
            "Tester la valeur avant la conversion (null, vide, format) et envoyer les lignes invalides vers un rejet."),
    "R15": ("Fiabilité", "alerte", "Même colonne pour deux clés d'une jointure",
            "Vérifier chaque clé du lookup : l'une d'elles devrait sans doute lire une autre colonne."),
    "R16": ("Fiabilité", "alerte", "Job non relançable",
            "Rendre la reprise sans risque : vider ou supprimer les lignes du périmètre avant d'insérer (TRUNCATE, "
            "DELETE sur la date chargée), ou écrire en « insérer ou mettre à jour » sur une clé."),
    "R17": ("Fiabilité", "alerte", "Écriture non transactionnelle",
            "Écrire toutes les tables par une même connexion (tDBConnection sans auto-commit) et valider à la fin "
            "par un tDBCommit, avec un tDBRollback sur erreur."),
    "B10": ("Bonnes pratiques", "info", "Colonne de sortie jamais alimentée",
            "Alimenter la colonne, ou la retirer du schéma de sortie si elle n'est pas utilisée."),
    "B09": ("Bonnes pratiques", "info", "Table vidée deux fois",
            "Garder un seul vidage : le tDBRow (TRUNCATE) ou l'option « Action sur la table » du composant de sortie."),
    "P02": ("Performance", "alerte", "Grosse table chargée entièrement en mémoire par un lookup",
            "Ne lire que les lignes et colonnes utiles (requête filtrée), passer en « Reload at each row » avec "
            "index, activer « Store temp data » sur disque, ou faire la jointure en SQL."),
    "P01": ("Performance", "info", "Composant bloquant en mémoire",
            "Trier ou agréger en base, ou utiliser l'option de traitement sur disque."),
    "P03": ("Performance", "info", "Commit trop fréquent",
            "Commit toutes les 10 000 lignes environ, et mode batch."),
    "P04": ("Performance", "info", "SELECT *", "Lister les colonnes utiles."),
    "P05": ("Performance", "info", "tLogRow dans le flux", "Retirer ou désactiver les tLogRow de débogage."),
    "P06": ("Performance", "alerte", "Requête ligne à ligne",
            "Remplacer la boucle par un traitement ensembliste (jointure, chargement en masse)."),
    "P07": ("Performance", "info", "Connexions ouvertes à répétition",
            "Ouvrir une seule connexion (tDBConnection) et la partager entre les composants."),
    "P08": ("Performance", "alerte", "Lookup relu à chaque ligne",
            "Passer le lookup en « Load once », ou faire la jointure en SQL."),
    "P09": ("Performance", "alerte", "Jointure sans clé (produit cartésien)",
            "Définir la clé de jointure du lookup, ou vérifier que le produit cartésien est voulu."),
    "P10": ("Performance", "alerte", "Écriture « insert ou update » ligne à ligne",
            "Charger dans une table de travail (insert en masse) puis faire un MERGE en SQL."),
    "P11": ("Performance", "info", "Mise à jour ou suppression ligne à ligne",
            "Vérifier l'index sur la clé ; pour de gros volumes, table de travail puis UPDATE ou DELETE en SQL."),
    "P12": ("Performance", "info", "Nombreux lookups chargés en mémoire",
            "Réduire les colonnes des lookups, activer « Store temp data », ou joindre en SQL."),
    "B01": ("Bonnes pratiques", "alerte", "Connexion « Built-in » au lieu du référentiel",
            "Utiliser une métadonnée du référentiel et une connexion partagée."),
    "B02": ("Bonnes pratiques", "alerte", "Valeurs en dur au lieu du contexte",
            "Remplacer l'hôte, la base, le schéma ou le chemin par une variable de contexte."),
    "B03": ("Bonnes pratiques", "info", "Composants non renommés", "Donner des libellés métier aux composants."),
    "B04": ("Bonnes pratiques", "info", "Job trop gros", "Découper en jobs enfants ou en joblets."),
    "B05": ("Bonnes pratiques", "alerte", "Code Java dupliqué dans d'autres jobs",
            "Mettre ce code dans une routine partagée, appelée par tous ces jobs."),
    "B06": ("Bonnes pratiques", "info", "Connexion sans tPrejob ou sans fermeture",
            "Ouvrir les connexions dans un tPrejob et les fermer dans un tPostjob."),
    "B07": ("Bonnes pratiques", "info", "Nom de job hors convention",
            "Renommer le job selon la convention du projet (dans le Studio, puis republier)."),
    "B08": ("Bonnes pratiques", "info", "Variables de contexte inutilisées", "Nettoyer le contexte du job."),
    "S01": ("Sécurité", "erreur", "Mot de passe enregistré dans le job",
            "Mettre le mot de passe dans une variable de contexte de type Password, fournie par TMC ou TAC. "
            "Le chiffrement « enc: » du Studio utilise par défaut une clé connue : il ne protège pas."),
    "S02": ("Sécurité", "alerte", "SQL construit par concaténation",
            "Requête paramétrée ; à défaut, contrôler les valeurs concaténées. Le lineage de ces requêtes est partiel."),
    "S03": ("Sécurité", "alerte", "Secret affiché dans la console",
            "Ne jamais afficher un jeton ou un mot de passe : les journaux de TMC ou TAC le conservent."),
    "D01": ("Documentation", "info", "Job non documenté", "Renseigner l'objectif et la description dans le Studio."),
    "D03": ("Documentation", "info", "Tables écrites sans description",
            "Décrire ces tables (commentaire en base, ou fiche table du catalogue)."),
    "D02": ("Documentation", "info", "Code Java sans explication",
            "Ajouter un commentaire qui dit ce que fait le code et pourquoi (l'explication de la fiche peut servir "
            "de base)."),
}
# Pourquoi c'est un problème, en une phrase compréhensible par un non-développeur.
IMPACTS = {
    "R07": "Le job ne lit qu'une partie des données (les n premières lignes) sans le signaler : la cible est "
           "incomplète dès que la source grossit.",
    "P02": "Toute la table est lue et gardée en mémoire au démarrage du job : temps de chargement et risque de "
           "manque de mémoire, qui grandissent avec la table.",
    "P01": "Le composant charge tout le flux en mémoire avant de produire une ligne : lent et risque de manque de "
           "mémoire quand le volume grossit.",
    "P03": "Chaque commit ou chaque ligne envoyée seule est un aller-retour avec la base : le chargement ralentit "
           "fortement avec le volume.",
    "P04": "Toutes les colonnes sont lues et transportées, même inutiles : plus de réseau et de mémoire, et le job "
           "casse si une colonne est ajoutée à la table.",
    "P05": "Afficher chaque ligne dans la console ralentit le flux et remplit les journaux de TMC ou TAC.",
    "P06": "Une requête est envoyée à la base pour chaque itération : avec 100 000 lignes, 100 000 requêtes.",
    "P07": "Chaque composant ouvre sa propre connexion : temps d'ouverture répété, plus de sessions sur la base, et "
           "pas de transaction commune.",
    "P08": "Le lookup est relu dans la base pour chaque ligne du flux principal : une requête par ligne.",
    "P09": "Chaque ligne est combinée avec toutes les lignes du lookup : le volume explose (1 000 × 1 000 = 1 million).",
    "P10": "Talend teste chaque ligne (une requête) puis l'insère ou la met à jour (une autre), sans traitement "
           "par lots : c'est le mode d'écriture le plus lent.",
    "P11": "Une requête par ligne ; sans index sur la clé, chaque requête parcourt toute la table.",
    "P12": "Tous les lookups du tMap sont chargés en mémoire en même temps : risque de manque de mémoire sur le "
           "moteur d'exécution quand les tables grossissent.",
    "S01": "Toute personne qui a accès au dépôt Git ou à l'artefact peut retrouver le mot de passe.",
    "R02": "Une ligne mal formée ou refusée est écartée sans arrêter le job ni être gardée : la cible est "
           "incomplète et personne ne le sait (Talend l'écrit au mieux dans la console).",
    "B05": "Une correction faite dans un job doit être refaite à la main dans chaque copie : les copies divergent.",
    "R10": "Les deux étapes tournent en même temps (tParallelize) : l'une peut lire la table pendant que l'autre la "
           "vide ou la remplit, ou les deux écrire en même temps. Le résultat change d'une exécution à l'autre.",
    "R08": "La branche de référence ne contient pas ce qui tourne : la prochaine publication depuis cette branche "
           "changera le comportement du job sans que personne ne l'ait décidé.",
    "R11": "Le même job ne fait pas la même chose selon le workspace qui le lance : un correctif publié dans l'un "
           "manque dans l'autre.",
    "B09": "Un vidage inutile : il rend le job plus difficile à lire, et si l'ordre des étapes change, la table peut "
           "être vidée après avoir été chargée.",
    "R04": "Une ligne refusée par la base est perdue sans que le job échoue : données manquantes sans alerte.",
    "R12": "Quand le lookup ne trouve pas de correspondance, la valeur vaut null : l'écriture échoue ou le job "
           "s'arrête, seulement les jours où la donnée manque.",
    "R13": "Le contexte change pendant la lecture du flux, sans que rien ne l'indique dans le Studio : la suite du "
           "job peut utiliser une valeur imprévue.",
    "R14": "Une seule valeur vide ou mal formée (« 12,5 », « N/A ») fait échouer la conversion et arrête tout le job.",
    "R15": "Deux clés différentes du lookup reçoivent la même valeur : souvent un copier-coller oublié. La jointure "
           "ne plante pas, elle donne des correspondances fausses ou manquantes, sans alerte.",
    "B10": "La colonne restera toujours vide dans la table : souvent un oubli dans le mapping.",
    "R16": "Si le job échoue puis est relancé, les lignes déjà insérées le sont une deuxième fois : doublons dans "
           "la table, sans erreur visible.",
    "R17": "Si le job échoue au milieu, une partie des tables est écrite et l'autre non : les données sont "
           "incohérentes entre elles jusqu'à la prochaine exécution réussie.",
}
POINTS = {"erreur": 8, "alerte": 4, "info": 1}
ORDRE_GRAVITE = {"erreur": 0, "alerte": 1, "info": 2}

BASE = re.compile(r"^t(DB|MSSql|Oracle|Mysql|Postgres\w*|Snowflake|Teradata|DB2|Sybase|Redshift|BigQuery|Hive|"
                  r"Vertica|Netezza|Exasol|Informix|AS400|SAPHana|Greenplum|JDBC|Azure\w*|Synapse)\w*")
SORTIE_BASE = re.compile(r"(Output|OutputBulkExec)$")
# Composants qui ont un lien de rejet (REJECT) et l'option « Arrêter en cas d'erreur » (DIE_ON_ERROR) : lecture de
# fichiers, extraction de champs, requêtes et sorties base, contrôles de schéma et conversions.
REJETABLES = re.compile(r"^tFileInput(Delimited|Positional|Excel|JSON|XML|FullRow|Regex|MSDelimited|MSPositional|LDIF)$"
                        r"|^tExtract\w*Fields$|^tSchemaComplianceCheck$|^tConvertType$|^tWriteJSONField$"
                        r"|^t(DB|MSSql|Oracle|Mysql|Postgresql|Snowflake|Teradata|DB2|Sybase|Redshift|Vertica|JDBC)"
                        r"(Row|Output|SCD)$")
CONNEXION = re.compile(r"Connection$")
BLOQUANTS = {"tSortRow", "tAggregateRow", "tUniqRow", "tDenormalize"}
PARAMS_EN_DUR = ("HOST", "DBNAME", "SCHEMA_DB", "FILENAME", "DIRECTORY", "FILE_NAME", "URL", "REMOTEDIR", "LOCALDIR")
LIENS_FLUX = {"FLOW", "MAIN", "FILTER", "REJECT", "UNIQUE", "DUPLICATE", "LOOKUP"}


def _chaine_en_dur(v):
    """Vraie chaîne Java non vide, sans variable : "srv-sql01" oui ; context.x, "" ou "a" + x non."""
    v = (v or "").strip()
    return len(v) > 2 and v[0] == v[-1] == '"' and '"' not in v[1:-1]


def constat(code, composants=(), detail=""):
    cat, grav, titre, corr = REGLES[code]
    return {"regle": code, "categorie": cat, "gravite": grav, "titre": titre, "correction": corr,
            "impact": IMPACTS.get(code, ""), "composants": sorted(set(composants)), "detail": detail}

# R07 : limite du nombre de lignes écrite en dur. Une seule ligne est le plus souvent voulue (lire une valeur, une
# date, un en-tête) : seules les limites de 2 lignes ou plus sont signalées.
LIMITE_SQL = re.compile(r"\btop\s*\(?\s*(\d+)|\brownum\s*(<=?)\s*(\d+)|\bfetch\s+(?:first|next)\s+(\d+)|\blimit\s+(\d+)", re.I)
COMMENTAIRE_SQL = re.compile(r"--[^\n]*|/\*.*?\*/", re.S)


def _entier(v):
    v = (v or "").strip().strip('"').strip()
    return int(v) if v.isdigit() else None


def limite_sql(requete):
    """(texte, nombre de lignes) de la première limite en dur d'une requête (TOP, ROWNUM, FETCH FIRST, LIMIT)."""
    m = LIMITE_SQL.search(COMMENTAIRE_SQL.sub(" ", requete or ""))
    if not m:
        return None
    if m.group(3):
        n = int(m.group(3)) - (1 if m.group(2) == "<" else 0)
    else:
        n = int(next(g for g in (m.group(1), m.group(4), m.group(5)) if g))
    return " ".join(m.group(0).split()), n


def limites_en_dur(actifs):
    """R07 : [(composant, explication)] des lectures limitées à un nombre de lignes fixe."""
    res = []
    for c in actifs:
        p, t = c["params"], c["type"]
        if t.startswith("tFileInput"):
            n = _entier(p.get("LIMIT"))
            if n and n > 1:
                res.append((c["nom"], f"limite de {n} lignes"))
        elif t == "tAggregateSortedRow":
            n = _entier(p.get("ROW_COUNT"))
            if n:
                res.append((c["nom"], f"nombre de lignes en entrée fixé à {n}"))
        elif t == "tSampleRow":
            plage = (p.get("RANGE") or "").strip().strip('"')
            if plage and re.fullmatch(r"[\d\s,.;-]+", plage):
                res.append((c["nom"], f"lignes {plage}"))
        elif t.endswith("Input") and p.get("QUERY"):
            lim = limite_sql(p["QUERY"])
            if lim and lim[1] > 1:
                res.append((c["nom"], f"requête limitée ({lim[0]})"))
    return res


def appliquer(composants, liens, nb_sous_jobs, contextes, texte_item, java, ecouteurs=()):
    """composants : [{nom, type, actif, params}] ; liens : [{type, source, cible}] ; contextes : noms déclarés ;
    texte_item : XML brut (pour les usages de context.x) ; java : blocs de collecteurs/contenu_job.py."""
    actifs = [c for c in composants if c["actif"]]
    par_nom = {c["nom"]: c for c in composants}
    sortants = {}
    for l in liens:
        sortants.setdefault(l["source"], []).append(l)
    out = []

    def ajouter(code, noms, detail=""):
        if noms:
            out.append(constat(code, noms, detail))

    desactives = [c["nom"] for c in composants if not c["actif"]]
    ajouter("R03", desactives, f"{len(desactives)} composant(s) désactivé(s)")
    ajouter("R06", [c["nom"] for c in actifs if c["type"] == "tRunJob"
                    and c["params"].get("DIE_ON_CHILD_ERROR", "true") == "false"])
    ajouter("R04", [c["nom"] for c in actifs if BASE.match(c["type"]) and SORTIE_BASE.search(c["type"])
                    and c["params"].get("DIE_ON_ERROR") == "false"
                    and not any(l["type"] == "REJECT" for l in sortants.get(c["nom"], []))])
    limites = limites_en_dur(actifs)
    ajouter("R07", [n for n, _ in limites], " ; ".join(f"{n} : {x}" for n, x in limites[:8])
            + (f" … ({len(limites)} en tout)" if len(limites) > 8 else ""))
    # R02 : composant qui sait rejeter des lignes, réglé pour ne pas s'arrêter en erreur, sans lien de rejet
    # (les sorties base sont R04) ; sortie de rejet d'un tMap ou tXMLMap reliée à rien.
    ignores = [c for c in actifs if REJETABLES.search(c["type"]) and c["params"].get("DIE_ON_ERROR") == "false"
               and not (BASE.match(c["type"]) and SORTIE_BASE.search(c["type"]))
               and not any(l["type"] == "REJECT" for l in sortants.get(c["nom"], []))]
    rejets_tmap = [(c["nom"], s["nom"]) for c in actifs if c["type"] in ("tMap", "tXMLMap") and c.get("tmap")
                   for s in c["tmap"]["sorties"] if s.get("rejet")
                   and not any(l.get("label") == s["nom"] for l in sortants.get(c["nom"], []))]
    ajouter("R02", [c["nom"] for c in ignores] + [n for n, _ in rejets_tmap], " ; ".join(x for x in (
        ("sans arrêt sur erreur ni rejet relié : " + ", ".join(c["nom"] for c in ignores[:8])
         + (f" … ({len(ignores)} en tout)" if len(ignores) > 8 else "")) if ignores else "",
        ("sortie de rejet reliée à rien : " + ", ".join(f"{n}.{s}" for n, s in rejets_tmap)) if rejets_tmap else "")
        if x))
    # D02 : bloc Java d'au moins LIGNES_MIN_DOUBLON lignes de code sans aucun commentaire (toutes parties confondues).
    muets = [b for b in java if len([l for p in b["parties"] for l in code_normalise(p["code"])]) >= LIGNES_MIN_DOUBLON
             and not any(a_un_commentaire(p["code"]) for p in b["parties"])]
    ajouter("D02", [b["composant"] for b in muets], ", ".join(
        f"{b['composant']} ({sum(len(code_normalise(p['code'])) for p in b['parties'])} lignes)" for b in muets[:8])
        + (f" … ({len(muets)} en tout)" if len(muets) > 8 else ""))
    # ecouteurs : tLogCatcher et joblets de gestion d'erreur (qui en contiennent un).
    gestion = any(c["type"] in ("tLogCatcher", "tDie", "tWarn", "tAssertCatcher") or c["type"] in ecouteurs
                  for c in actifs) \
        or any(l["type"] in ("SUBJOB_ERROR", "COMPONENT_ERROR") for l in liens) \
        or any(re.search(r"err", c["type"], re.I) and not c["type"].startswith("t") for c in actifs)
    if not gestion and len(actifs) > 3:
        out.append(constat("R05"))

    ajouter("P01", [c["nom"] for c in actifs if c["type"] in BLOQUANTS
                    and not (c["type"] == "tSortRow" and c["params"].get("EXTERNAL") == "true")])
    sorties = [c for c in actifs if BASE.match(c["type"]) and SORTIE_BASE.search(c["type"])]
    commit = [c["nom"] for c in sorties
              if c["params"].get("COMMIT_EVERY", "").isdigit() and int(c["params"]["COMMIT_EVERY"]) < 1000]
    sans_batch = [c["nom"] for c in sorties if c["params"].get("USE_BATCH_SIZE") == "false"
                  and c["params"].get("DATA_ACTION", "INSERT") in ("INSERT", "UPDATE", "DELETE")]
    ajouter("P03", commit + sans_batch, " et ".join(x for x, ok in (
        (f"commit toutes les moins de 1 000 lignes ({len(commit)})", commit),
        (f"envoi par lots désactivé ({len(sans_batch)})", sans_batch)) if ok))
    actions = {c["nom"]: c["params"].get("DATA_ACTION", "") for c in sorties}
    ajouter("P10", [n for n, a in actions.items() if a in ("INSERT_OR_UPDATE", "UPDATE_OR_INSERT")])
    ajouter("P11", [n for n, a in actions.items() if a in ("UPDATE", "DELETE")],
            ", ".join(sorted({a.lower() for a in actions.values() if a in ("UPDATE", "DELETE")})))
    propres = [c["nom"] for c in actifs if BASE.match(c["type"]) and not CONNEXION.search(c["type"])
               and "HOST" in c["params"] and c["params"].get("USE_EXISTING_CONNECTION") != "true"]
    if len(propres) > 1:
        out.append(constat("P07", propres, f"{len(propres)} composants ouvrent chacun leur connexion"))
    tmaps = [c for c in actifs if c["type"] == "tMap"]
    ajouter("P08", [c["nom"] for c in tmaps if any(l["mode"] == "RELOAD" for l in c.get("lookups", []))])
    ajouter("P09", [c["nom"] for c in tmaps if any(l["jointure"] == "ALL_ROWS" for l in c.get("lookups", []))])
    gros = [c for c in tmaps if len(c.get("lookups", [])) >= 5]
    ajouter("P12", [c["nom"] for c in gros], ", ".join(f"{c['nom']} : {len(c['lookups'])} lookups" for c in gros[:4]))
    ajouter("P04", [c["nom"] for c in actifs if re.search(r"select\s+\*", c["params"].get("QUERY", ""), re.I)])
    ajouter("P05", [c["nom"] for c in actifs if c["type"] == "tLogRow"
                    and any(l["type"] in LIENS_FLUX for l in sortants.get(c["nom"], []))])
    ajouter("P06", [l["cible"] for l in liens if l["type"] == "ITERATE" and l["cible"] in par_nom
                    and par_nom[l["cible"]]["actif"] and BASE.match(par_nom[l["cible"]]["type"])
                    and not CONNEXION.search(par_nom[l["cible"]]["type"])])

    ajouter("B01", [c["nom"] for c in actifs if BASE.match(c["type"]) and "HOST" in c["params"]
                    and c["params"].get("PROPERTY:PROPERTY_TYPE", "BUILT_IN") == "BUILT_IN"
                    and c["params"].get("USE_EXISTING_CONNECTION") != "true"])
    en_dur = [(c["nom"], p, c["params"][p]) for c in actifs for p in PARAMS_EN_DUR
              if _chaine_en_dur(c["params"].get(p)) and c["params"].get("PROPERTY:PROPERTY_TYPE") != "REPOSITORY"]
    ajouter("B02", [n for n, _, _ in en_dur], ", ".join(sorted({p.lower() for _, p, _ in en_dur})))
    nommes = [c for c in actifs if c["type"].startswith("t")]
    defaut = [c["nom"] for c in nommes if c["params"].get("LABEL", "__UNIQUE_NAME__").strip() in ("", "__UNIQUE_NAME__")]
    if len(nommes) >= 4 and len(defaut) > len(nommes) / 2:
        out.append(constat("B03", [], f"{len(defaut)} composants sur {len(nommes)} gardent leur nom par défaut"))
    # Seulement le nombre de composants actifs : dans Talend, chaque composant relié par OnComponentOk ou
    # OnSubjobOk forme son propre sous-job (médiane de 14 sous-jobs sur le projet réel), ce n'est pas un signe de taille.
    if len(actifs) > 40:
        out.append(constat("B04", [], f"{len(actifs)} composants actifs (seuil : 40)"))
    connexions = [c for c in actifs if BASE.match(c["type"]) and CONNEXION.search(c["type"])]
    if connexions:
        types = {c["type"] for c in actifs}
        sans_prejob = "tPrejob" not in types
        sans_fermeture = not any(re.search(r"(Close|Commit)$", t) for t in types)
        if sans_prejob or sans_fermeture:
            out.append(constat("B06", [c["nom"] for c in connexions],
                               " et ".join(x for x, ok in (("pas de tPrejob", sans_prejob),
                                                            ("aucune fermeture (Close ou Commit)", sans_fermeture)) if ok)))
    inutilisees = sorted(v for v in contextes if f"context.{v}" not in texte_item)
    if inutilisees:
        out.append(constat("B08", [], f"{len(inutilisees)} sur {len(contextes)} : " + ", ".join(inutilisees[:8])
                           + (" …" if len(inutilisees) > 8 else "")))

    mots_de_passe = [(c["nom"], v) for c in actifs for k, v in c["params"].items()
                     if k.endswith("PASS") or k.endswith("PASSWORD")
                     for v in [v.strip()] if (v.startswith("enc:") or _chaine_en_dur(v))
                     and "context." not in v and "globalMap" not in v
                     and c["params"].get("PROPERTY:PROPERTY_TYPE") != "REPOSITORY"
                     and c["params"].get("USE_EXISTING_CONNECTION") != "true"]
    if mots_de_passe:
        chiffres = sum(1 for _, v in mots_de_passe if v.startswith("enc:"))
        out.append(constat("S01", [n for n, _ in mots_de_passe],
                           f"{chiffres} chiffré(s) « enc: », {len(mots_de_passe) - chiffres} en clair"))
    ajouter("S02", [c["nom"] for c in actifs if re.search(r'"\s*\+|\+\s*"', c["params"].get("QUERY", ""))])

    def notes_java(detail=None, type_=None):
        return [b["composant"] for b in java for p in b["parties"] for n in p["notes"]
                if (detail is None or n["detail"] == detail) and (type_ is None or n["type"] == type_)]
    ajouter("S03", notes_java("secret affiché dans la console"))
    ajouter("R09", notes_java("exception avalée (catch vide)"))
    dates = [b["composant"] for b in java if b["type"] in ("tJavaRow", "tJavaFlex")
             for p in b["parties"] if "TalendDate.parseDate" in p["code"] and "isDate" not in p["code"]]
    mappings = constats_tmap(tmaps + [c for c in actifs if c["type"] == "tXMLMap"], liens, par_nom)
    if dates:
        # R01 du Java et R01 des tMap : un seul constat, le Java d'abord.
        tmap = next((c for c in mappings if c["regle"] == "R01"), None)
        mappings = [c for c in mappings if c is not tmap]
        mappings.append(constat("R01", dates + (tmap["composants"] if tmap else []),
                                " ; ".join(x for x in ("Java : " + ", ".join(dict.fromkeys(dates)),
                                                      tmap["detail"] if tmap else "") if x)))
    return out + mappings


CONVERSION = re.compile(r"\b(Integer\.parseInt|Integer\.valueOf|Long\.parseLong|Long\.valueOf|Double\.parseDouble|"
                        r"Double\.valueOf|Float\.parseFloat|Float\.valueOf|new\s+(BigDecimal|Double|Integer|Long|Float))\s*\(")
PARSE_DATE = re.compile(r"\bTalendDate\.parseDate\w*\s*\(")
PROTECTION = re.compile(r"null|isnull|isempty|\?|length\(\)|isNumeric|matches\(", re.I)
AFFECTE_CONTEXTE = re.compile(r"\bcontext\.(\w+)\s*=(?!=)")
RECOPIE_SIMPLE = re.compile(r"^(?!context\.)\w+\.\w+$")  # une colonne seule : flux.COLONNE


def constats_tmap(tmaps, liens, par_nom):
    """Règles lues dans le mapping des tMap (collecteurs/deroule_job.py, lire_tmap) : R01, R12, R13, R14, R15, B10.
    Le détail cite le tMap, la sortie et la colonne (8 au plus).
    R01 : date d'une colonne du flux convertie sans aucun test (ni isDate, ni null ou vide), dans un tMap qui
    s'arrête sur la première erreur d'expression (pas de sortie ErrorReject)."""
    trouves = {code: [] for code in ("R01", "R12", "R13", "R14", "R15", "B10")}
    for c in tmaps:
        m = c.get("tmap")
        if not m:
            continue
        nom = c["nom"]
        externes = {e["nom"] for e in m["entrees"][1:] if e["externe"]}
        flux = [e["nom"] for e in m["entrees"]]

        def date_risquee(ex, depuis_flux):
            return (not m.get("erreurs_captees") and depuis_flux and PARSE_DATE.search(ex)
                    and "isDate" not in ex and not PROTECTION.search(ex))
        for s in m["sorties"]:
            vers_base = any(l["source"] == nom and l.get("label") == s["nom"] and l["cible"] in par_nom
                            and BASE.match(par_nom[l["cible"]]["type"]) and SORTIE_BASE.search(par_nom[l["cible"]]["type"])
                            for l in liens)
            for col in s["colonnes"]:
                ou, ex = f"{nom} : {s['nom']}.{col['cible']}", col["expression"]
                sources = [x for x in col["origine"].split(", ") if x and not x.startswith(("context.", "globalMap"))]
                lookup = [x for x in sources if x.split(".")[0] in externes]
                if not col["nullable"] and lookup and not PROTECTION.search(ex):
                    trouves["R12"].append((nom, f"{ou} ← {lookup[0]}"))
                if CONVERSION.search(ex) and sources and not PROTECTION.search(ex):
                    trouves["R14"].append((nom, ou))
                if date_risquee(ex, bool(sources)):
                    trouves["R01"].append((nom, ou))
                if col["regle"] == "vide" and vers_base:
                    trouves["B10"].append((nom, ou))
        for v, ex in m["variables"]:
            for ctx in AFFECTE_CONTEXTE.findall(ex):
                trouves["R13"].append((nom, f"{nom} : Var.{v} modifie context.{ctx}"))
            if CONVERSION.search(ex) and not PROTECTION.search(ex) and any(f"{f}." in ex for f in flux):
                trouves["R14"].append((nom, f"{nom} : Var.{v}"))
            if date_risquee(ex, any(f"{f}." in ex for f in flux)):
                trouves["R01"].append((nom, f"{nom} : Var.{v}"))
        for e in m["entrees"][1:]:
            par_valeur = {}
            for cle, ex in e["cles"]:
                if RECOPIE_SIMPLE.match(ex):  # une colonne seule, pas une constante ni un calcul
                    par_valeur.setdefault(ex, []).append(cle)
            for ex, cles in par_valeur.items():
                if len(cles) > 1:
                    cles_lk = " et ".join(f"{e['nom']}.{c}" for c in cles)
                    trouves["R15"].append((nom, f"{nom} : {cles_lk} = {ex}"))
    out = []
    for code, liste in trouves.items():
        if liste:
            details = [d for _, d in liste]
            out.append(constat(code, [n for n, _ in liste],
                               " ; ".join(details[:8]) + (f" … ({len(details)} en tout)" if len(details) > 8 else "")))
    return out


# P02 : volumétrie (estimée par la base) à partir de laquelle un lookup chargé en mémoire est signalé.
SEUIL_LOOKUP_LIGNES = 1_000_000

# B05 : un bloc Java compte s'il a au moins ce nombre de lignes de code (commentaires et lignes vides exclus).
LIGNES_MIN_DOUBLON = 5


def code_normalise(code):
    """Lignes de code Java sans commentaires (// et /* */, hors chaînes) ni espaces superflus, sans lignes vides :
    deux blocs identiques à la mise en forme près donnent la même liste."""
    return _lire_java(code)[0]


def a_un_commentaire(code):
    """Vrai si le code contient au moins un commentaire non vide (// ou /* */, hors chaînes) : une ligne de tirets
    ou d'étoiles ne compte pas."""
    return _lire_java(code)[1]


def _lire_java(code):
    """(lignes de code normalisées, commentaire non vide trouvé)."""
    sortie, i, n, chaine, commente = [], 0, len(code), None, False
    while i < n:
        c = code[i]
        if chaine:
            sortie.append(c)
            if c == "\\" and i + 1 < n:
                sortie.append(code[i + 1])
                i += 1
            elif c == chaine:
                chaine = None
        elif c in "\"'":
            chaine = c
            sortie.append(c)
        elif code.startswith("//", i):
            debut = i
            while i < n and code[i] != "\n":
                i += 1
            commente = commente or any(ch.isalnum() for ch in code[debut + 2:i])
            continue
        elif code.startswith("/*", i):
            fin = code.find("*/", i + 2)
            commente = commente or any(ch.isalnum() for ch in code[i + 2:n if fin < 0 else fin])
            i = n if fin < 0 else fin + 2
            continue
        else:
            sortie.append(c)
        i += 1
    return [" ".join(l.split()) for l in "".join(sortie).splitlines() if l.strip()], commente


def constats_java_duplique(jobs):
    """B05, la seule règle qui compare les jobs entre eux : le même bloc Java (une partie d'un tJava, tJavaRow ou
    tJavaFlex, au moins LIGNES_MIN_DOUBLON lignes de code, à la mise en forme et aux commentaires près) présent dans
    plusieurs jobs. Ajoute le constat aux constats de chaque job concerné (jobs : sortie du collecteur Git)."""
    blocs = {}  # empreinte → {clé du job: [composants]}
    lignes = {}
    for j in jobs:
        for b in (j.get("contenu") or {}).get("java", []):
            for p in b["parties"]:
                code = code_normalise(p["code"])
                if len(code) >= LIGNES_MIN_DOUBLON:
                    k = "\n".join(code)
                    blocs.setdefault(k, {}).setdefault(j["cle"], []).append(b["composant"])
                    lignes[k] = len(code)
    noms = {j["cle"]: j["nom"] for j in jobs}
    doublons = {k: v for k, v in blocs.items() if len(v) > 1}
    for j in jobs:
        miens = sorted(((lignes[k], k) for k, v in doublons.items() if j["cle"] in v), reverse=True)
        if not miens:
            continue
        composants, details = [], []
        for nb, k in miens:
            autres = sorted(noms[c] for c in doublons[k] if c != j["cle"])
            composants += doublons[k][j["cle"]]
            details.append(f"{', '.join(dict.fromkeys(doublons[k][j['cle']]))} ({nb} lignes) : même code dans "
                           f"{len(autres)} autre{'s' if len(autres) > 1 else ''} job{'s' if len(autres) > 1 else ''} "
                           f"({', '.join(autres[:3])}{' …' if len(autres) > 3 else ''})")
        contenu = j["contenu"]
        contenu["constats"] = trier([c for c in contenu.get("constats", []) if c["regle"] != "B05"]
                                   + [constat("B05", composants, " ; ".join(details[:3])
                                              + (f" ; et {len(details) - 3} autre(s) bloc(s)" if len(details) > 3 else ""))])
    return len(doublons)


def motifs_du_projet(conventions, projet):
    """Motifs de noms de jobs qui s'appliquent à un projet : ceux du projet s'il en a, sinon ceux par défaut."""
    projets = conventions.get("projets") or {}
    return projets[projet] if projet in projets else conventions.get("jobs") or []


def constats_convention(jobs, conventions):
    """B07, quand le client a déclaré ses conventions ([conventions] de sa configuration) : constat sur chaque job
    dont le nom ne suit aucun des motifs de son projet (jokers * et ?, majuscules comprises). Liste vide : rien.
    Renvoie le nombre de jobs signalés."""
    if not conventions:
        return 0
    nb = 0
    for j in jobs:
        motifs = motifs_du_projet(conventions, j.get("projet") or "")
        contenu = j.setdefault("contenu", {})
        constats = [c for c in contenu.get("constats", []) if c["regle"] != "B07"]
        if motifs and not any(fnmatchcase(j["nom"], m) for m in motifs):
            constats.append(constat("B07", [], "motif" + ("s" if len(motifs) > 1 else "") + " attendu"
                                    + ("s" if len(motifs) > 1 else "") + " : " + ", ".join(motifs)))
            nb += 1
        contenu["constats"] = trier(constats)
    return nb


# Noms qui trahissent une copie ou un essai (premier ou dernier mot du nom).
MOT_COPIE = re.compile(r"^(copyof|copie|old|tmp|temp|bkp|backup|save|sauv\w*|test\w*|essai\w*|v\d+)$", re.I)
PART_MIN_PREFIXE = 0.02     # un début de nom compte comme convention s'il couvre 2 % des jobs (et au moins 3 jobs)
PART_MIN_CONVENTION = 0.3   # en dessous, aucune convention dominante


def _premier_mot(nom):
    return nom.split("_")[0] if "_" in nom else ""


def est_copie(nom):
    mots = nom.split("_")
    if len(mots) > 1 and mots[0].lower() == "copy" and mots[1].lower() == "of":   # « Copy_of_… » du Studio
        return True
    return bool(MOT_COPIE.match(mots[0]) or (len(mots) > 1 and MOT_COPIE.match(mots[-1])))


def convention_deduite(noms):
    """Quand le client n'a pas déclaré de convention : les débuts de noms (premier mot avant « _ ») suivis par
    une part notable des jobs, majuscules indifférentes, et les jobs qui s'en écartent. Rien pour moins de 10 jobs."""
    noms = sorted(noms)
    total = len(noms)
    if total < 10:
        return None
    variantes = {}
    for n in noms:
        p = _premier_mot(n)
        if p and not est_copie(n):
            variantes.setdefault(p.upper(), Counter())[p] += 1
    seuil = max(3, PART_MIN_PREFIXE * total)
    prefixes = sorted(({"prefixe": max(v, key=lambda x: (v[x], x)), "nb": sum(v.values()),
                        "variantes": sorted(v.items(), key=lambda x: (-x[1], x[0]))}
                       for v in variantes.values() if sum(v.values()) >= seuil), key=lambda p: (-p["nb"], p["prefixe"]))
    suivis = {p["prefixe"].upper() for p in prefixes}
    ecarts = [n for n in noms if est_copie(n) or _premier_mot(n).upper() not in suivis]
    suivent = total - len(ecarts)
    return {"total": total, "prefixes": prefixes, "suivent": suivent,
            "dominante": bool(prefixes) and suivent >= PART_MIN_CONVENTION * total,
            "copies": [n for n in ecarts if est_copie(n)], "autres": [n for n in ecarts if not est_copie(n)]}


def lettre(score):
    return "A" if score >= 90 else "B" if score >= 75 else "C" if score >= 60 else "D" if score >= 40 else "E"


# Une erreur de sécurité (mot de passe dans le job…) plafonne la note à D, quel que soit le reste (Mehdi, 05/12/2026).
PLAFOND_SECURITE = 59


def note(constats):
    """{score, lettre, plafond} d'après les constats (un par règle). plafond : pourquoi la note est limitée."""
    score = max(0, 100 - sum(POINTS[c["gravite"]] for c in constats))
    securite = sorted({c["regle"] for c in constats if c.get("categorie") == "Sécurité" and c["gravite"] == "erreur"})
    plafond = ""
    if securite and score > PLAFOND_SECURITE:
        score = PLAFOND_SECURITE
        plafond = f"note plafonnée à D : erreur de sécurité ({', '.join(securite)})"
    return {"score": score, "lettre": lettre(score), "plafond": plafond}


def trier(constats):
    return sorted(constats, key=lambda c: (ORDRE_GRAVITE[c["gravite"]], c["regle"]))


CATEGORIES = ["Performance", "Fiabilité", "Sécurité", "Bonnes pratiques", "Documentation"]
# Ce que veut dire chaque lettre, pour le client (même barème pour un job, une catégorie ou le projet).
LEGENDE = {
    "A": ("90 à 100", "Conforme", "Aucun défaut important ; seulement des points de propreté."),
    "B": ("75 à 89", "Correct", "Quelques défauts à corriger, sans risque immédiat."),
    "C": ("60 à 74", "À améliorer", "Plusieurs défauts, dont au moins un qui peut causer une panne, une lenteur ou une fuite."),
    "D": ("40 à 59", "Risqué", "Nombreux défauts sérieux : à reprendre avant toute évolution."),
    "E": ("0 à 39", "Critique", "Le job cumule les risques : à traiter en priorité."),
}


# Lettre d'une catégorie : le défaut le plus grave compte, pas un barème sur 100 (trop indulgent pour 1 à 3 règles).
NIVEAUX_CATEGORIE = {
    "A": "aucun défaut", "B": "seulement des points mineurs (infos)", "C": "au moins une alerte",
    "D": "une erreur", "E": "plusieurs erreurs",
}
# Pour le projet : part des jobs qui ont au moins une alerte ou une erreur dans la catégorie.
SEUILS_PROJET = ((5, "A"), (15, "B"), (30, "C"), (50, "D"))


def lettre_categorie(constats):
    erreurs = sum(1 for x in constats if x["gravite"] == "erreur")
    if erreurs:
        return "E" if erreurs > 1 else "D"
    if any(x["gravite"] == "alerte" for x in constats):
        return "C"
    return "B" if constats else "A"


def lettre_categorie_projet(pct_graves):
    return next((l for seuil, l in SEUILS_PROJET if pct_graves < seuil), "E")


def notes_par_categorie(constats):
    """[{categorie, lettre, niveau, nb, graves}] : lettre selon le défaut le plus grave de la catégorie."""
    out = []
    for cat in CATEGORIES:
        c = [x for x in constats if x["categorie"] == cat]
        l = lettre_categorie(c)
        out.append({"categorie": cat, "lettre": l, "niveau": NIVEAUX_CATEGORIE[l], "nb": len(c),
                    "graves": any(x["gravite"] in ("erreur", "alerte") for x in c)})
    return out


# R16 et R17 : reprise après échec. Une table de journal, de rejet, d'archive ou d'historique reçoit des insertions
# à chaque exécution, c'est voulu : elle n'est pas signalée (motifs sur « SCHEMA.TABLE », en majuscules).
MOTIFS_JOURNAL = ("*LOG*", "*REJECT*", "*REJET*", "*ERROR*", "*ERREUR*", "*ARCHIVE*", "*HISTO*", "AUDIT.*")
CATCHERS = ("tLogCatcher", "tStatCatcher", "tFlowMeterCatcher", "tAssertCatcher")
# Écritures qui rendent la table sûre à la relance : elle est vidée, ou ses lignes sont remplacées. UPDATE : modèle
# classique « lookup sur la cible, mise à jour des lignes trouvées, insertion des autres » ; relancé, il retrouve
# les lignes déjà insérées.
REPRISE_SURE = {"UPDATE", "TRUNCATE", "DELETE", "DROP", "CREATE", "MERGE", "INSERT_OR_UPDATE", "UPDATE_OR_INSERT", "UPSERT",
                "INSERT_IF_NOT_EXIST", "SELECT_INTO"}
VIDE_TABLE = {"CLEAR", "TRUNCATE", "DROP_CREATE", "DROP_IF_EXISTS_AND_CREATE", "CREATE"}


def constats_reprise(tables, composants, liens, procedures=(), motifs=MOTIFS_JOURNAL):
    """R16 : table où le job insère sans la vider ni remplacer ses lignes (option de la sortie, TRUNCATE ou DELETE
    dans le job). R17 : au moins deux sorties base qui ne partagent pas une même connexion sans auto-commit ; alerte
    si le job est aussi non relançable (la relance ne répare pas), info sinon. Tables de journal, de rejet et
    alimentées par un catcher exclues des deux règles. tables : contenu du job (noms connus seulement). Si le job
    appelle une procédure stockée, elle peut vider la table : le détail le dit."""
    from .contenu_job import BASE, ECRITURE
    actifs = {c["nom"]: c for c in composants if c["actif"]}
    nom = lambda t: f"{t['schema']}.{t['table']}".upper() if t.get("schema") else (t.get("table") or "").upper()
    entrants = {}
    for l in liens:
        entrants.setdefault(l["cible"], []).append(l)

    def journal(t):
        if any(fnmatchcase(nom(t), m) for m in motifs):
            return True
        if any(actifs.get(a, {}).get("type") in CATCHERS for a in t.get("amont", ())):
            return True
        return any(l["type"] == "REJECT" or re.search(r"reject|rejet|err", l.get("label", ""), re.I)
                   for l in entrants.get(t["composant"], ()))
    ecrites = [t for t in tables if t["mode"] == "écrite" and t.get("table") and t["composant"] in actifs]
    sures = {nom(t) for t in ecrites if (t.get("action") or "").upper() in REPRISE_SURE
             or (actifs[t["composant"]]["params"].get("TABLE_ACTION") or "NONE") in VIDE_TABLE}
    a_risque = {}
    for t in ecrites:
        if ((t.get("action") or "").upper() in ("INSERT", "") and ECRITURE.search(actifs[t["composant"]]["type"])
                and nom(t) not in sures and not journal(t)):
            a_risque.setdefault(nom(t), set()).add(t["composant"])
    res = []
    if a_risque:
        res.append(constat("R16", [c for cs in a_risque.values() for c in cs], ", ".join(sorted(a_risque))
                           + (" ; à vérifier : le job appelle une procédure stockée, qui peut vider la table"
                              if procedures else "")))
    journaux = {t["composant"] for t in ecrites if journal(t)}
    sorties = [c for c in actifs.values() if BASE.match(c["type"]) and ECRITURE.search(c["type"])
               and c["nom"] not in journaux]
    if len(sorties) >= 2:
        partagee = lambda c: c["params"].get("USE_EXISTING_CONNECTION") == "true"
        propres = [c["nom"] for c in sorties if not partagee(c)]
        cnx = {c["params"].get("CONNECTION") for c in sorties if partagee(c)}
        auto = sorted(n for n in cnx if actifs.get(n, {}).get("params", {}).get("AUTO_COMMIT") == "true")
        raisons = ([f"sortie avec sa propre connexion : {', '.join(sorted(propres))}"] if propres else [])             + ([f"connexion en auto-commit : {', '.join(auto)}"] if auto else [])             + ([f"{len(cnx)} connexions différentes"] if len(cnx) > 1 else [])
        if raisons:
            c = constat("R17", [x["nom"] for x in sorties], " ; ".join(raisons))
            if not a_risque:
                c["gravite"] = "info"
            res.append(c)
    return res

