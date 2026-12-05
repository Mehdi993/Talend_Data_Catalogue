"""Affichage du déroulé d'un job (collecteurs/deroule_job.py) : la frise des étapes et les graphes en SVG.

Tout est calculé ici, en Python déterministe : numérotation des étapes, placement des nœuds (colonnes par
profondeur dans le flux), tracé des liens. Le navigateur ne fait que montrer, masquer et surligner
(noyau/static/noyau/deroule.js, sans bibliothèque).
"""

from django.utils.html import escape, format_html
from django.utils.safestring import mark_safe

LARGEUR, HAUTEUR, ECART_X, ECART_Y, MARGE = 196, 58, 64, 16, 14
VISIBLES = ("donnees", "sql", "appel")
ROLES = {"source": "Source", "lookup": "Lookup", "transfo": "Transformation", "filtre": "Filtre", "cible": "Cible",
         "sql": "Requête SQL", "appel": "Appel", "technique": "Technique", "etape": "Étape", "table": "Table"}


def _court(v, n):
    v = " ".join(str(v or "").split())
    return v if len(v) <= n else v[:n - 1] + "…"


# --- Placement d'un graphe --------------------------------------------------------------------------------------
def placer(noeuds, liens):
    """Colonnes = profondeur dans le flux (plus long chemin depuis une source) ; dans une colonne, l'ordre du Studio
    (position verticale). Renvoie (noeuds avec x, y), (liens avec le tracé d), largeur, hauteur."""
    ids = [n["id"] for n in noeuds]
    succ = {i: [] for i in ids}
    for l in liens:
        if l["de"] in succ and l["a"] in succ and l["de"] != l["a"]:
            succ[l["de"]].append(l["a"])
    # Arcs qui referment une boucle ignorés pour le placement (parcours en profondeur).
    etat, arriere = {}, set()

    def visiter(i):
        etat[i] = 1
        for j in succ[i]:
            if etat.get(j) == 1:
                arriere.add((i, j))
            elif j not in etat:
                visiter(j)
        etat[i] = 2
    for i in ids:
        if i not in etat:
            visiter(i)
    pred = {i: [] for i in ids}
    for i in ids:
        for j in succ[i]:
            if (i, j) not in arriere:
                pred[j].append(i)
    niveau = {}

    def profondeur(i, pile=()):
        if i not in niveau:
            niveau[i] = 0 if not pred[i] else 1 + max(profondeur(p) for p in pred[i])
        return niveau[i]
    for i in ids:
        profondeur(i)
    # Les lookups et sources se placent juste avant leur premier consommateur.
    for i in ids:
        if not pred[i] and succ[i]:
            niveau[i] = max(0, min(niveau[j] for j in succ[i]) - 1)
    colonnes = {}
    for n in sorted(noeuds, key=lambda n: (tuple(n.get("pos") or (0, 0)), n["id"])):
        colonnes.setdefault(niveau[n["id"]], []).append(n)
    haut = max((len(c) for c in colonnes.values()), default=1)
    hauteur = 2 * MARGE + haut * HAUTEUR + (haut - 1) * ECART_Y
    pos = {}
    for k, col in colonnes.items():
        decal = (hauteur - (len(col) * HAUTEUR + (len(col) - 1) * ECART_Y)) / 2
        for r, n in enumerate(col):
            pos[n["id"]] = (MARGE + k * (LARGEUR + ECART_X), decal + r * (HAUTEUR + ECART_Y))
    largeur = 2 * MARGE + (max(colonnes, default=0) + 1) * (LARGEUR + ECART_X) - ECART_X
    sortie = [{**n, "x": pos[n["id"]][0], "y": pos[n["id"]][1]} for n in noeuds]
    traces = []
    for l in liens:
        if l["de"] not in pos or l["a"] not in pos:
            continue
        (x1, y1), (x2, y2) = pos[l["de"]], pos[l["a"]]
        y1, y2 = y1 + HAUTEUR / 2, y2 + HAUTEUR / 2
        if x2 > x1:
            x1, mi = x1 + LARGEUR, (x1 + LARGEUR + x2) / 2
            d = f"M{x1:.0f},{y1:.0f} C{mi:.0f},{y1:.0f} {mi:.0f},{y2:.0f} {x2 - 2:.0f},{y2:.0f}"
        else:  # même colonne ou retour en arrière : boucle par le bas
            bas = max(y1, y2) + HAUTEUR / 2 + 10
            d = (f"M{x1 + LARGEUR / 2:.0f},{y1 + HAUTEUR / 2:.0f} C{x1 + LARGEUR / 2:.0f},{bas:.0f} "
                 f"{x2 + LARGEUR / 2:.0f},{bas:.0f} {x2 + LARGEUR / 2:.0f},{y2 + HAUTEUR / 2 + 2:.0f}")
            hauteur = max(hauteur, bas + MARGE)
        traces.append({**l, "d": d, "lx": (x1 + x2) / 2, "ly": (y1 + y2) / 2})
    return sortie, traces, largeur, hauteur


def svg(gid, noeuds, liens, titre):
    """Graphe SVG : un groupe par nœud (sélectionnable au clavier), un chemin par lien."""
    noeuds, liens, largeur, hauteur = placer(noeuds, liens)
    parties = [format_html('<svg class="graphe-job" id="{}" viewBox="0 0 {} {}" width="{}" height="{}" role="img" '
                           'aria-label="{}"><defs><marker id="{}-fl" viewBox="0 0 10 10" refX="9" refY="5" '
                           'markerWidth="7" markerHeight="7" orient="auto-start-reverse"><path d="M1 1L9 5L1 9" '
                           'fill="none" stroke="context-stroke" stroke-width="1.6"/></marker></defs>',
                           gid, int(largeur), int(hauteur), int(largeur), int(hauteur), titre, gid)]
    for l in liens:
        parties.append(format_html(
            '<g class="g-lien g-{}" data-de="{}" data-a="{}"><path d="{}" marker-end="url(#{}-fl)"/>'
            '<title>{}</title></g>', l["genre"], l["de"], l["a"], l["d"], gid,
            {"lookup": "lookup", "rejet": "rejet", "iteration": "itération",
             "possible": "table possible"}.get(l["genre"], "flux")
            + (f" : {l['libelle']}" if l.get("libelle") else "")))
    for n in noeuds:
        role = "rejet" if n.get("rejet") else n["role"]
        badge = n.get("numero", "")
        parties.append(format_html(
            '<g class="g-noeud g-{}" data-id="{}" tabindex="0" role="button" aria-label="{}" '
            'transform="translate({},{})"><rect width="{}" height="{}" rx="9"/>'
            '<text class="g-role" x="12" y="17">{}</text>'
            '<text class="g-titre" x="12" y="35">{}</text><text class="g-sous" x="12" y="50">{}</text>{}'
            '<title>{}</title></g>',
            role, n["id"], f"{ROLES.get(role, role)} {n['titre']}", int(n["x"]), int(n["y"]), LARGEUR, HAUTEUR,
            (ROLES.get(role, role) if role != "rejet" else "Rejet").upper()
            + (f" · {n['etiquette']}" if n.get("etiquette") else ""),
            _court(n["titre"], 26), _court(n.get("sous_titre", ""), 32),
            format_html('<text class="g-num" x="{}" y="17" text-anchor="end">{}</text>', LARGEUR - 10, badge)
            if badge else "",
            f"{n['titre']}\n{n.get('sous_titre', '')}"))
    parties.append(mark_safe("</svg>"))
    return mark_safe("".join(parties))


# --- Préparation pour la fiche ------------------------------------------------------------------------------------
def preparer(deroule):
    """Renvoie {"frise": HTML, "graphes": [{"id", "titre", "svg", "sous_titre"}], "details": {graphe: {nœud: [[l, v]]}},
    "nb_etapes", "nb_techniques", "desactives"} ou None si le job n'a pas de déroulé (lecture Git ancienne)."""
    if not deroule or not deroule.get("etapes"):
        return None
    etapes = deroule["etapes"]
    numeros, compteur = {}, [0]

    def numeroter(items):
        for it in items:
            if "parallele" in it:
                for b in it["parallele"]:
                    numeroter(b)
            elif "si" in it:
                numeroter(it["suite"])
            elif "renvoi" in it:
                continue
            else:
                e = etapes[it["etape"]]
                if e["type"] in VISIBLES and it["etape"] not in numeros:
                    compteur[0] += 1
                    numeros[it["etape"]] = compteur[0]
                numeroter(it.get("suite", []))
    numeroter(deroule["sequence"])
    graphes, details, mappings = [], {}, {}  # mappings : graphe → tMap → mapping complet de ses sorties
    # Vue d'ensemble : les étapes numérotées et les tables ou fichiers qu'elles lisent et écrivent.
    noeuds, liens, vus = [], [], {}
    for cle, num in sorted(numeros.items(), key=lambda x: x[1]):
        e = etapes[cle]
        sid = f"etape-{cle}"
        noeuds.append({"id": sid, "role": "etape", "titre": e["titre"], "sous_titre": e.get("resume", ""),
                       "numero": f"{num}", "pos": (num, 0), "etiquette": f"étape {num}"})
        details.setdefault("ensemble", {})[sid] = [["Étape", f"{num} · {e['titre']}"], ["Détail", e.get("resume", "")],
                                                   ["Composants", ", ".join(e["composants"])]]
        for sens, liste in (("lue", e.get("lues", [])), ("écrite", e.get("ecrites", []))):
            for t in liste:
                tid = "t:" + t["nom"]
                if tid not in vus:
                    vus[tid] = {"id": tid, "role": "table", "titre": t["nom"],
                                "sous_titre": "fichier" if t.get("fichier") else "mémoire tampon" if t.get("memoire")
                                else "table", "pos": (num, 1),
                                "lu": [], "ecrit": []}
                    noeuds.append(vus[tid])
                (vus[tid]["lu"] if sens == "lue" else vus[tid]["ecrit"]).append(
                    f"étape {num}" + (f" ({t['action']})" if t.get("action") else "")
                    + (" · lookup" if t.get("lookup") else "")
                    + (" · une des tables possibles, choisie à l'exécution" if t.get("possible") else ""))
                lien = {"de": tid, "a": sid, "genre": "lookup" if t.get("lookup") else "principal",
                        "libelle": "lookup" if t.get("lookup") else "lue"} if sens == "lue" else \
                    {"de": sid, "a": tid, "genre": "possible" if t.get("possible") else "principal",
                     "libelle": (t.get("action") or "écrite") + (" si le fichier ou la valeur la désigne"
                                                                 if t.get("possible") else "")}
                if not any(x["de"] == lien["de"] and x["a"] == lien["a"] for x in liens):
                    liens.append(lien)
    for n in vus.values():
        role = "source" if not n["ecrit"] else "cible" if not n["lu"] else "transfo"
        n["sous_titre"] += {"source": " · lue seulement", "cible": " · écrite", "transfo": " · écrite puis relue"}[role]
        details.setdefault("ensemble", {})[n["id"]] = [["Nom", n["titre"]]] + \
            ([["Écrite par", ", ".join(n["ecrit"])]] if n["ecrit"] else []) + \
            ([["Lue par", ", ".join(n["lu"])]] if n["lu"] else [])
    if noeuds:
        graphes.append({"id": "ensemble", "titre": "Vue d'ensemble du job",
                        "sous_titre": "Les étapes numérotées et les tables ou fichiers qu'elles lisent et écrivent.",
                        "svg": svg("g-ensemble", noeuds, liens, "Vue d'ensemble du job")})
    for cle, e in etapes.items():
        # Les étapes techniques ont aussi leur graphe : un clic montre le code d'un tJava seul, un tFileCopy…
        if not e.get("noeuds") or e["type"] == "parallele":
            continue
        num = numeros.get(cle)
        gid = f"g-{cle}"
        graphes.append({"id": cle, "titre": (f"Étape {num} · " if num else "") + e["titre"],
                        "sous_titre": e.get("resume", ""), "svg": svg(gid, e["noeuds"], e["liens"], e["titre"])})
        details[cle] = {n["id"]: n.get("details", []) for n in e["noeuds"]}
        for n in e["noeuds"]:
            if n.get("mapping"):
                mappings.setdefault(cle, {})[n["id"]] = n["mapping"]
    nb_tech = sum(1 for c, e in etapes.items() if e["type"] not in VISIBLES and e["type"] not in ("parallele", "erreurs"))
    plomberie = sum(len(e["composants"]) for e in etapes.values() if e["type"] not in VISIBLES)
    return {"frise": frise(deroule, numeros), "graphes": graphes, "details": details, "mappings": mappings,
            "numeros": numeros,
            "matrice": matrice(etapes, numeros), "plomberie": plomberie,
            "nb_etapes": len(numeros), "nb_techniques": nb_tech, "desactives": deroule.get("desactives", 0),
            "defaut": "ensemble" if noeuds else (graphes[0]["id"] if graphes else "")}


# --- Matrice étapes × tables ------------------------------------------------------------------------------------
OPERATIONS_SQL = {"truncate": "vidée (TRUNCATE)", "insert": "insertion", "update": "mise à jour", "delete": "suppression",
                  "merge": "fusion (MERGE)", "create": "création", "drop": "suppression de la table",
                  "select_into": "création (SELECT INTO)"}


def _groupe(t):
    if t.get("memoire"):
        return "Mémoires tampons", t["nom"].removeprefix("mémoire ")
    if t.get("fichier"):
        return "Fichiers", t["nom"]
    if "." in t["nom"] and " " not in t["nom"]:
        schema, _, nom = t["nom"].rpartition(".")
        return schema, nom
    return "Sans schéma", t["nom"]


def matrice(etapes, numeros):
    """Qui lit et qui écrit quoi : une ligne par étape numérotée, une colonne par table, fichier ou mémoire, colonnes
    groupées par schéma. Cellule : L (lue), E (écrite), LE (les deux), avec l'opération en info-bulle."""
    colonnes, cellules = {}, {}
    for cle, num in numeros.items():
        e = etapes[cle]
        for sens, liste in (("L", e.get("lues", [])), ("E", e.get("ecrites", []))):
            for t in liste:
                groupe, court = _groupe(t)
                col = colonnes.setdefault(t["nom"], {"nom": t["nom"], "groupe": groupe, "court": court,
                                                     "lu": set(), "ecrit": set()})
                (col["lu"] if sens == "L" else col["ecrit"]).add(num)
                c = cellules.setdefault((num, t["nom"]), {"code": "", "ops": []})
                if sens not in c["code"]:
                    c["code"] = "LE" if c["code"] else sens
                action = t.get("action") or "écrite"
                op = ("lue" + (" en lookup" if t.get("lookup") else "")) if sens == "L" else \
                    OPERATIONS_SQL.get(action, action)
                if op not in c["ops"]:
                    c["ops"].append(op)
    if not colonnes:
        return None
    ordre = sorted(colonnes.values(), key=lambda c: (c["groupe"] in ("Mémoires tampons", "Fichiers", "Sans schéma"),
                                                     c["groupe"].lower(), c["court"].lower()))
    groupes = []
    for c in ordre:
        if not groupes or groupes[-1]["nom"] != c["groupe"]:
            groupes.append({"nom": c["groupe"], "nb": 0, "colonnes": []})
        groupes[-1]["nb"] += 1
        groupes[-1]["colonnes"].append(c)
        c["nb_lu"], c["nb_ecrit"] = len(c["lu"]), len(c["ecrit"])
        c["debut_groupe"] = groupes[-1]["nb"] == 1
    # Préfixe commun du groupe retiré (CROSS_PIAZ_BI_FAIT_FACTURATION_VN → FAIT_FACTURATION_VN) et affiché en titre.
    for g in groupes:
        g["prefixe"] = _prefixe([c["court"] for c in g["colonnes"]])
        for c in g["colonnes"]:
            c["court"] = c["court"][len(g["prefixe"]):] or c["court"]
        del g["colonnes"]
    lignes = []
    for cle, num in sorted(numeros.items(), key=lambda x: x[1]):
        cases = []
        for c in ordre:
            x = cellules.get((num, c["nom"]))
            cases.append({"code": x["code"] if x else "", "titre": f"Étape {num} · {c['nom']} : {', '.join(x['ops'])}"
                          if x else "", "debut_groupe": c["debut_groupe"]})
        if any(x["code"] for x in cases):  # une étape qui ne touche aucune table n'a pas de ligne
            lignes.append({"num": num, "cle": cle, "titre": etapes[cle]["titre"], "cases": cases,
                           "lit": sum(1 for x in cases if "L" in x["code"]),
                           "ecrit": sum(1 for x in cases if "E" in x["code"])})
    return {"groupes": groupes, "colonnes": ordre, "lignes": lignes,
            "partagees": sum(1 for c in ordre if c["nb_lu"] and c["nb_ecrit"]),
            # Proposée seulement pour un gros job : sur un petit, la liste des tables suffit.
            "proposee": len(lignes) >= 6 or len(ordre) >= 10}


def _prefixe(noms):
    """Préfixe commun coupé sur un « _ » ou un « . », seulement s'il y a au moins deux noms."""
    if len(noms) < 2:
        return ""
    p = noms[0]
    for n in noms[1:]:
        while not n.startswith(p):
            p = p[:-1]
    coupe = max(p.rfind("_"), p.rfind("."))
    return p[:coupe + 1] if coupe >= 2 else ""


# --- Frise des étapes -------------------------------------------------------------------------------------------
def frise(deroule, numeros):
    etapes = deroule["etapes"]

    def carte(cle, technique=False):
        e = etapes[cle]
        num = numeros.get(cle)
        erreur = ""
        if e.get("erreur"):
            erreur = format_html('<span class="dr-erreur">En cas d\'erreur : {}</span>',
                                 ", ".join(dict.fromkeys(etapes[x]["titre"].lower() for x in e["erreur"])))
        point = format_html('<span class="dr-point">{}</span>', num) if num else \
            mark_safe('<span class="dr-point dr-point-tech" aria-hidden="true"></span>')
        attrs = format_html(' data-graphe="{}" tabindex="0" role="button"', cle) \
            if e.get("noeuds") and e["type"] != "parallele" else ""
        return format_html('<li class="dr-etape dr-{}"{}>{}<div class="dr-corps"><span class="dr-titre">{}</span>'
                           '<span class="dr-resume">{}</span>{}</div></li>',
                           "tech" if technique else e["type"], attrs, point, e["titre"], e.get("resume", ""), erreur)

    def liste(items):
        html, techniques = [], []

        def vider():
            if techniques:
                titres = list(dict.fromkeys(etapes[c]["titre"].lower() for c in techniques))
                html.append(format_html(
                    '<li class="dr-groupe-tech"><span class="dr-point dr-point-tech" aria-hidden="true"></span>'
                    '<div class="dr-corps"><span class="dr-resume">{} étape{} technique{} : {}</span></div></li>',
                    len(techniques), "s" if len(techniques) > 1 else "", "s" if len(techniques) > 1 else "",
                    _court(", ".join(titres), 90)))
                html.extend(carte(c, True) for c in techniques)
                techniques.clear()
        for it in items:
            if "renvoi" in it:
                if etapes[it["renvoi"]]["type"] in VISIBLES:
                    vider()
                    html.append(format_html('<li class="dr-renvoi"><span class="dr-point dr-point-tech"></span>'
                                            '<div class="dr-corps"><span class="dr-resume">puis rejoint : {}</span>'
                                            '</div></li>', etapes[it["renvoi"]]["titre"]))
                continue
            if "parallele" in it:
                vider()
                branches = "".join(format_html('<ol class="dr-branche">{}</ol>', liste(b)) for b in it["parallele"])
                html.append(format_html('<li class="dr-parallele"><span class="dr-libelle">En parallèle · {} branches'
                                        '</span><div class="dr-branches">{}</div></li>', len(it["parallele"]),
                                        mark_safe(branches)))
                continue
            if "si" in it:
                vider()
                html.append(format_html('<li class="dr-si"><span class="dr-libelle">Seulement si : <code>{}</code>'
                                        '</span><ol class="dr-branche">{}</ol></li>', it["si"], liste(it["suite"])))
                continue
            cle = it["etape"]
            e = etapes[cle]
            if it.get("bloc"):
                vider()
                interne = liste(it.get("suite", []))
                html.append(format_html('<li class="dr-bloc dr-{}"><span class="dr-libelle">{}</span>'
                                        '<ol class="dr-branche">{}{}</ol></li>', it["bloc"], e["titre"],
                                        carte(cle, True), interne))
                continue
            if e["type"] in VISIBLES:
                vider()
                html.append(carte(cle))
            else:
                techniques.append(cle)
        vider()
        return mark_safe("".join(str(h) for h in html))
    # Gestion des erreurs : écoute tout le job, à part de la séquence numérotée.
    ecoute = "".join(format_html('<li class="dr-bloc dr-ecoute"><span class="dr-libelle">À tout moment, en cas '
                                 "d'erreur</span><ol class=\"dr-branche\">{}{}</ol></li>",
                                 carte(items[0]["etape"]), liste(items[1:]))
                     for items in deroule.get("ecoute", []) if items)
    return format_html('<ol class="deroule">{}{}</ol>', liste(deroule["sequence"]), mark_safe(ecoute))
