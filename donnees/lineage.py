"""Lineage des tables : d'où vient une table (amont) et où elle va (aval).

Calcul déterministe, sans accès à la base du client, à partir de deux sources déjà lues :
- les usages des tables par les jobs (donnees/views.py: usages_du_perimetre) : un job qui lit A et écrit B
  crée le lien A → B, étiqueté par le job. C'est un lien **déduit du job** : il ne prouve pas que chaque
  colonne de A arrive dans B (A peut être un lookup, une table de paramètres) ; le niveau colonne viendra après ;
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

    def ajouter(self, de, vers, nature, job=None):
        lien = self.liens.setdefault((de, vers), {"nature": nature, "jobs": {}})
        if nature == "vue":
            lien["nature"] = "vue"
        if job:
            lien["jobs"][job["cle"]] = job
        self.succ[de].add(vers)
        self.pred[vers].add(de)

    def contient(self, cle):
        return cle in self.succ or cle in self.pred or cle in self.boucles or cle in self.sans_source


def construire(usages, vues=()):
    """usages : {clé table: {clé job: {"modes": {"lue", "écrite"…}, "job": {...}}}} ;
    vues : [(clé vue, [clés des tables et vues qu'elle lit])]. Seules les clés commençant par « table: » comptent
    (les procédures appelées ne sont pas des données)."""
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
    liens = [{"de": a, "vers": b, "nature": l["nature"], "jobs": sorted(l["jobs"].values(), key=lambda j: j["nom"].lower())}
             for (a, b), l in g.liens.items() if a in couches and b in couches]
    liens.sort(key=lambda l: (l["de"], l["vers"]))
    return {"couches": couches, "liens": liens}
