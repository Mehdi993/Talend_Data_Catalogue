"""Constats complets et note d'un job : les règles lues dans le code (collecteurs/regles_job.py, calculées par le
collecteur Git) plus celles qui ont besoin d'autres sources : D01 (documentation du Studio), R08 (version
déployée dans TMC contre Git), R10 et B09 (déroulé du job : branches parallèles, double vidage). Mêmes définitions, même barème : la note est identique dans la liste et la fiche.
"""

from collecteurs.regles_job import constat, note, notes_par_categorie, trier


VIDAGES = ("truncate", "vidée", "supprimée puis recréée", "clear")


def _etapes_de(items, etapes):
    """Toutes les étapes d'une branche du déroulé, à toute profondeur."""
    res = []
    for it in items:
        if "etape" in it:
            res.append(it["etape"])
        for b in it.get("parallele", []):
            res += _etapes_de(b, etapes)
        res += _etapes_de(it.get("suite", []), etapes)
    return res


def _paralleles(items):
    """Chaque bloc « en parallèle » du déroulé : liste de ses branches (listes d'items)."""
    res = []
    for it in items:
        if "parallele" in it:
            res.append(it["parallele"])
            for b in it["parallele"]:
                res += _paralleles(b)
        res += _paralleles(it.get("suite", []))
    return res


def constats_deroule(deroule):
    """R10 : une table écrite par une branche parallèle et lue ou écrite par une autre branche du même tParallelize.
    B09 : une table vidée par deux étapes (TRUNCATE puis option « vider » d'une sortie, par exemple)."""
    etapes = (deroule or {}).get("etapes", {})
    if not etapes:
        return []
    connu = lambda nom: nom and "nom calculé" not in nom
    res = []
    courses = {}
    for branches in _paralleles(deroule.get("sequence", [])):
        touche = []
        for b in branches:
            ids = _etapes_de(b, etapes)
            ecrit = {t["nom"] for i in ids for t in etapes[i].get("ecrites", []) if connu(t["nom"])}
            lit = {t["nom"] for i in ids for t in etapes[i].get("lues", []) if connu(t["nom"])}
            comp = {t["nom"]: t["composant"] for i in ids for t in etapes[i].get("ecrites", []) + etapes[i].get("lues", [])}
            touche.append((ecrit, lit, comp))
        for i, (ecrit, _, comp) in enumerate(touche):
            for j, (ecrit2, lit2, comp2) in enumerate(touche):
                if i != j:
                    for nom in ecrit & (ecrit2 | lit2):
                        courses.setdefault(nom, set()).update({comp[nom], comp2[nom]})
    if courses:
        res.append(constat("R10", [c for cs in courses.values() for c in cs], ", ".join(sorted(courses))))
    vidages = {}
    for e in etapes.values():
        for t in e.get("ecrites", []):
            if connu(t["nom"]) and any(v in (t.get("action") or "").lower() for v in VIDAGES):
                vidages.setdefault(t["nom"], set()).add(t["composant"])
    doubles = {nom: comps for nom, comps in vidages.items() if len(comps) > 1}
    if doubles:
        res.append(constat("B09", [c for cs in doubles.values() for c in cs], ", ".join(sorted(doubles))))
    return res


def constats_du_job(job, artefacts=()):
    c = list((job.contenu or {}).get("constats", []))
    c += constats_deroule((job.contenu or {}).get("deroule"))
    if not (job.objectif or job.description):
        c.append(constat("D01"))
    pub = job.publication or {}
    ecarts = [a for a in artefacts if a.job_dans_branche is False or a.job_modifie_dans_git]
    if pub.get("ecarts"):
        # Ce qui tourne fait foi : la fiche décrit la version publiée ; la branche de référence diffère.
        ref = pub.get("reference") or {}
        c.append(constat("R08", [], f"la fiche décrit la version qui tourne ; {ref.get('branche') or 'la référence'} "
                                    f"diffère : " + " ; ".join(pub["ecarts"][:5])
                                    + (" …" if len(pub["ecarts"]) > 5 else "")))
    elif ecarts and not pub.get("artefact"):
        # Sans version qui tourne lisible (artefact relié par nom, sans commit) : l'ancien signal, par artefact.
        c.append(constat("R08", [], "artefact " + ", ".join(sorted({f"{a.nom} ({a.environnement})" for a in ecarts}))))
    if pub.get("autres"):
        versions = [pub["artefact"]] + pub["autres"]
        c.append(constat("R11", [], " ; ".join(f"commit {v['commit'][:8]} dans {', '.join(v.get('workspaces') or [v['workspace'] or '?'])}"
                                               f" (publié le {(v['publie_le'] or '')[:10]})" for v in versions)))
    return trier(c)


def analyse_du_job(job, artefacts=()):
    c = constats_du_job(job, artefacts)
    return {"constats": c, **note(c), "categories": notes_par_categorie(c),
            "nb": {g: sum(1 for x in c if x["gravite"] == g) for g in ("erreur", "alerte", "info")}}
