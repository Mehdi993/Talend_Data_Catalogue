"""Lineage des tables : d'où vient une table (amont) et où elle va (aval).

Calcul déterministe, sans accès à la base du client, à partir de deux sources déjà lues :
- les usages des tables par les jobs (donnees/views.py: usages_du_perimetre), suivis **dans le flux du job** :
  A → B seulement si le composant qui lit A alimente, par les liens de données du .item, le composant qui écrit B
  (ou si la même instruction SQL lit A et écrit B). Confiance « certain ». Un job qui enchaîne plusieurs
  traitements indépendants ne crée donc pas de liens croisés. Pour une lecture Git antérieure au suivi des flux,
  la règle de repli est « le job lit A et écrit B » (confiance « déduit ») ;
- les dépendances des vues lues dans la base (sys.sql_expression_dependencies) : table lue par la vue → vue.

Un job qui lit et écrit la même table (mise à jour, delta) ne crée pas de boucle : il est noté sur la table.
Un job qui écrit une table sans lire aucune table de la base (fichier, API, table absente de l'export) est noté
aussi : la table est alimentée par ce job, sans table source connue.
"""

from collections import defaultdict, deque

SENS = ("amont", "aval", "les_deux")


class Graphe:
    def __init__(self):
        self.liens = {}                    # (de, vers) -> {"nature": "job" | "vue", "jobs": {cle: usage}}
        self.succ = defaultdict(set)
        self.pred = defaultdict(set)
        self.boucles = defaultdict(dict)   # table -> {cle job: usage} : le job lit et écrit la table
        self.sans_source = defaultdict(dict)  # table -> {cle job: usage} : écrite sans table source connue

    def ajouter(self, de, vers, nature, job=None, table=None):
        lien = self.liens.setdefault((de, vers), {"nature": nature, "jobs": {}, "tables": {}})
        if nature == "vue":
            lien["nature"] = "vue"
        if job:
            lien["jobs"][job["cle"]] = job
        if table:
            lien["tables"][table["cle"]] = table
        self.succ[de].add(vers)
        self.pred[vers].add(de)

    def contient(self, cle):
        return cle in self.succ or cle in self.pred or cle in self.boucles or cle in self.sans_source


def construire(usages, vues=(), flux=None):
    """usages : {clé table: {clé job: {"modes": {"lue", "écrite"…}, "job": {...}}}} ;
    vues : [(clé vue, [clés des tables et vues qu'elle lit])]. Seules les clés commençant par « table: » comptent
    (les procédures appelées ne sont pas des données) ; flux : {clé job: {"paires": {(a, b)}, "sans_source": {b}}}
    (donnees/usages.py: flux_du_job), absent pour un job sans suivi des flux."""
    lit, ecrit, infos = defaultdict(set), defaultdict(set), {}
    for cle, jobs in usages.items():
        if not cle.startswith("table:"):
            continue
        for cle_job, u in jobs.items():
            infos[cle_job] = u["job"]
            if "lue" in u["modes"]:
                lit[cle_job].add(cle)
            if "écrite" in u["modes"]:
                ecrit[cle_job].add(cle)
    g = Graphe()
    for cle_job, sorties in ecrit.items():
        job = infos[cle_job]
        f = (flux or {}).get(cle_job)
        if f is not None:
            # Lineage par le flux du job : seulement les liens prouvés par les liens entre composants.
            job = {**job, "confiance": "certain"}
            for a, b in f["paires"]:
                if a not in usages or b not in usages:
                    continue
                if a == b:
                    g.boucles[b][cle_job] = job
                else:
                    g.ajouter(a, b, "job", job)
            for b in f["sans_source"]:
                if b in sorties:
                    g.sans_source[b][cle_job] = job
            continue
        job = {**job, "confiance": "déduit"}
        entrees = lit.get(cle_job, set())
        for b in sorties:
            if not entrees:
                g.sans_source[b][cle_job] = job
            if b in entrees:
                g.boucles[b][cle_job] = job
            for a in entrees - {b}:
                g.ajouter(a, b, "job", job)
    for vue, lues in vues:
        for a in lues:
            if a != vue:
                g.ajouter(a, vue, "vue")
    return g


def parcourir(g, depart, sens="les_deux", profondeur=2, masques=frozenset()):
    """Tables atteintes depuis « depart », avec leur couche (distance signée : négative en amont, positive en aval)
    et les liens entre elles. profondeur 0 = sans limite. Les tables masquées (schémas techniques) ne sont ni
    affichées ni traversées, sauf la table de départ."""
    couches = {depart: 0}

    def marcher(voisins, signe):
        file = deque([(depart, 0)])
        while file:
            n, d = file.popleft()
            if profondeur and d >= profondeur:
                continue
            for x in sorted(voisins[n]):
                if x in masques or x in couches:
                    continue
                couches[x] = signe * (d + 1)
                file.append((x, d + 1))

    if sens in ("amont", "les_deux"):
        marcher(g.pred, -1)
    if sens in ("aval", "les_deux"):
        marcher(g.succ, 1)
    liens = [{"de": a, "vers": b, "nature": l["nature"], "jobs": sorted(l["jobs"].values(), key=lambda j: j["nom"].lower()),
              "tables": sorted(l["tables"].values(), key=lambda t: t["nom"].lower())}
             for (a, b), l in g.liens.items() if a in couches and b in couches]
    liens.sort(key=lambda l: (l["de"], l["vers"]))
    return {"couches": couches, "liens": liens}


def nom_table(cle):
    """table:BASE.SCHEMA.NOM → SCHEMA.NOM"""
    return cle.split(":", 1)[-1].split(".", 1)[-1]


def construire_jobs(usages, vues=(), masques=frozenset()):
    """Vision Jobs : un lien du job A au job B quand A écrit une table que B lit, étiqueté par la table.
    Une vue est transparente : le job qui lit la vue lit les tables qu'elle lit (vues de vues comprises).
    Les tables masquées (schémas techniques, framework de logs) ne relient pas les jobs : sinon tous les jobs
    qui écrivent leurs logs seraient reliés à ceux qui les lisent."""
    lit_vue = defaultdict(set)
    for vue, lues in vues:
        lit_vue[vue].update(x for x in lues if x != vue)

    def sous_jacentes(cle, vus=None):
        vus = vus if vus is not None else set()
        if cle in vus:
            return set()
        vus.add(cle)
        res = {cle}
        for x in lit_vue.get(cle, ()):
            res |= sous_jacentes(x, vus)
        return res

    ecrivains, lecteurs, infos = defaultdict(set), defaultdict(set), {}
    for cle, jobs in usages.items():
        if not cle.startswith("table:") or cle in masques:
            continue
        for cle_job, u in jobs.items():
            infos[cle_job] = u["job"]
            if "écrite" in u["modes"]:
                ecrivains[cle].add(cle_job)
            if "lue" in u["modes"]:
                for t in sous_jacentes(cle) - masques:
                    lecteurs[t].add((cle_job, cle))   # (job, table ou vue effectivement lue)
    g = Graphe()
    for t, ecr in ecrivains.items():
        for a in ecr:
            for b, lue in lecteurs.get(t, ()):
                if a != b:
                    g.ajouter(a, b, "table", table={"cle": lue, "nom": nom_table(lue),
                                                     **({"via": nom_table(t)} if lue != t else {})})
    g.infos = infos
    return g


def carte_schemas(g, schema_de):
    """Vue d'ensemble : le graphe des tables regroupé par schéma.

    schema_de : {clé table: schéma} des tables à garder (les schémas techniques en sont retirés par l'appelant).
    Rend {"schemas": {schéma: {"tables": {clés}, "entrees": {clés}, "rang": n}},
          "liens": {(schéma de, schéma vers): {"paires": [(a, b, lien)], "jobs": {clé: job}, "vues": n}}}.
    Un lien d'un schéma vers lui-même est un flux interne (TEMP → HIST → DIM dans le DWH, par exemple).
    Le rang place les schémas de gauche à droite : un schéma vient après ceux qui l'alimentent (cycles cassés)."""
    schemas, liens = {}, {}
    fiche = lambda s: schemas.setdefault(s, {"tables": set(), "entrees": set(), "rang": 0})
    for (a, b), l in g.liens.items():
        sa, sb = schema_de.get(a), schema_de.get(b)
        if not sa or not sb:
            continue
        fiche(sa)["tables"].add(a)
        fiche(sb)["tables"].add(b)
        e = liens.setdefault((sa, sb), {"paires": [], "jobs": {}, "vues": 0})
        e["paires"].append((a, b, l))
        e["jobs"].update(l["jobs"])
        e["vues"] += l["nature"] == "vue"
    for t in g.sans_source:
        if t in schema_de:
            fiche(schema_de[t])["tables"].add(t)
            schemas[schema_de[t]]["entrees"].add(t)
    # Rangs : on retire d'abord les schémas que rien n'alimente ; en cas de cycle, celui qui reçoit le moins.
    poids = defaultdict(int)
    for (sa, sb), e in liens.items():
        if sa != sb:
            poids[(sa, sb)] = len(e["paires"])
    restants, rang = set(schemas), 0
    while restants:
        entree = {s: sum(n for (a, b), n in poids.items() if b == s and a in restants) for s in restants}
        libres = [s for s in restants if entree[s] == 0] or [min(restants, key=lambda s: (entree[s], s))]
        for s in libres:
            schemas[s]["rang"] = rang
        restants -= set(libres)
        rang += 1
    return {"schemas": schemas, "liens": liens}
