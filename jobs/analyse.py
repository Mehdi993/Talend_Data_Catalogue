"""Constats complets et note d'un job : les règles lues dans le code (collecteurs/regles_job.py, calculées par le
collecteur Git) plus celles qui ont besoin d'autres sources : D01 (documentation du Studio), R08 (version
déployée dans TMC contre Git), R10 et B09 (déroulé du job : branches parallèles, double vidage). Mêmes définitions, même barème : la note est identique dans la liste et la fiche.
"""

from collecteurs.regles_job import SEUIL_LOOKUP_LIGNES, constat, convention_deduite, note, notes_par_categorie, trier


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


def _nom(t):
    return f"{t['lien']['schema']}.{t['table']}" if t["lien"].get("schema") else t["table"]


def constats_base(job, usages):
    """Règles qui croisent le job avec l'export de la base (donnees/usages.py) ; aucune sans base importée.
    P02 : lookup chargé une fois en mémoire (LOAD_ONCE), lu sans WHERE, sur une table d'au moins
    SEUIL_LOOKUP_LIGNES lignes estimées. D03 : tables (pas les vues) écrites par le job, sans description en base,
    seulement si la base a déjà des descriptions ; sinon une seule remarque générale (remarques_projet)."""
    if not usages or not usages.lecture:
        return []
    res = []
    tables = [t for t in usages.tables_du_job(job) if t["lien"]["statut"] == "reliée"]
    grosses = []
    for lk in (job.contenu or {}).get("lookups", []):
        if lk["mode"] != "LOAD_ONCE" or lk["where"]:
            continue
        for t in tables:
            if t["composant"] == lk["composant"] and t["mode"] == "lue":
                lignes = usages.info_objet(t["lien"]["cle"])[0]
                if lignes and lignes >= SEUIL_LOOKUP_LIGNES:
                    grosses.append((lk["mapping"], f"{lk['mapping']} ← {_nom(t)} "
                                                   f"({lignes:,} lignes)".replace(",", " ")))
    if grosses:
        res.append(constat("P02", [m for m, _ in grosses], " ; ".join(dict.fromkeys(d for _, d in grosses))))
    sans = usages.tables_decrites()[0] and sorted({_nom(t) for t in tables if t["mode"] == "écrite"
                   and usages.info_objet(t["lien"]["cle"])[2] == "TABLE"
                   and not (usages.info_objet(t["lien"]["cle"])[1] or "").strip()})
    if sans:
        res.append(constat("D03", [], ", ".join(sans[:10]) + (f" … ({len(sans)} en tout)" if len(sans) > 10 else "")))
    return res


def _pct(a, b):
    return round(100 * a / b) if b else 0


def remarque_convention(noms, projet=""):
    """B07 sans convention déclarée par le client : la convention constatée dans les noms de jobs, et les écarts."""
    d = convention_deduite(noms)
    if not d:
        return None
    dans = f" du projet {projet}" if projet else ""
    debuts = []
    for p in d["prefixes"]:
        autres = [f"{n} écrits {v}_" if n > 1 else f"1 écrit {v}_" for v, n in p["variantes"][1:]]
        debuts.append(f"{p['prefixe']}_ ({p['nb']} jobs" + (f", dont {', '.join(autres)}" if autres else "") + ")")
    if d["dominante"]:
        titre = f"Convention de nommage constatée{dans}, non déclarée"
        detail = (f"Les noms de jobs commencent par {', '.join(debuts[:-1]) + ' ou ' if len(debuts) > 1 else ''}"
                  f"{debuts[-1]} : {d['suivent']} jobs sur {d['total']} ({_pct(d['suivent'], d['total'])} %).")
        if len(debuts) > 1:
            detail += f" {len(debuts)} débuts de noms différents coexistent."
    else:
        titre = f"Aucune convention de nommage{dans}"
        detail = (f"Aucun début de nom ne domine : {d['suivent']} jobs sur {d['total']} seulement suivent "
                  + (", ".join(debuts) if debuts else "un début de nom commun") + ".")
    ecarts = []
    if d["copies"]:
        ecarts.append(f"{len(d['copies'])} nom{'s' if len(d['copies']) > 1 else ''} de copie ou d'essai")
    if d["autres"]:
        ecarts.append(f"{len(d['autres'])} autre{'s' if len(d['autres']) > 1 else ''} nom{'s' if len(d['autres']) > 1 else ''} hors convention")
    if ecarts and d["dominante"]:
        detail += " À l'écart : " + " et ".join(ecarts) + "."
    return {"regle": "B07", "titre": titre, "detail": detail,
            "exemples": [{"libelle": libelle, "noms": noms[:10], "reste": max(0, len(noms) - 10)}
                         for libelle, noms in (("Copies et essais", d["copies"]), ("Autres noms hors convention", d["autres"]))
                         if noms and d["dominante"]],
            "correction": "Fixer la convention et la déclarer dans la configuration du client (section [conventions]) : "
                          "chaque job qui s'en écarte sera alors signalé (B07). Supprimer ou ranger les copies et les essais."}


def remarques_projet(usages, lecture=None, jobs=()):
    """Constats qui valent pour tout le projet plutôt que pour chaque job, affichés sur « Analyse du projet ».
    jobs : les jobs du périmètre affiché (pour la convention de nommage déduite, par projet Talend)."""
    res = []
    if lecture is not None and lecture.conventions is None:
        par_projet = {}
        for j in jobs:
            par_projet.setdefault(j.projet, []).append(j.nom)
        for projet in sorted(par_projet):
            r = remarque_convention(par_projet[projet], projet if len(par_projet) > 1 else "")
            if r:
                res.append(r)
    if usages and usages.lecture:
        decrites, total = usages.tables_decrites()
        if total and not decrites:
            res.append({"regle": "D03", "titre": "Aucune table de la base n'a de description",
                        "detail": f"Aucune des {total} tables de la base importée n'a de commentaire. Le sens métier "
                                  "des tables écrites par les jobs n'est écrit nulle part ; le constat D03 apparaîtra "
                                  "job par job dès que la base aura ses premières descriptions.",
                        "correction": "Ajouter un commentaire aux tables écrites par les jobs, directement dans la base, en "
                                      "commençant par les tables lues par le métier."})
    return res


def constats_du_job(job, artefacts=(), usages=None):
    c = list((job.contenu or {}).get("constats", []))
    c += constats_base(job, usages)
    contenu = job.contenu or {}
    # R10 et B09 : calculées à l'import (jobs/importeur.py) ; sinon (jobs.json lu directement) depuis le déroulé.
    c += contenu["constats_deroule"] if "constats_deroule" in contenu else constats_deroule(contenu.get("deroule"))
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


def analyse_du_job(job, artefacts=(), usages=None):
    c = constats_du_job(job, artefacts, usages)
    return {"constats": c, **note(c), "categories": notes_par_categorie(c),
            "nb": {g: sum(1 for x in c if x["gravite"] == g) for g in ("erreur", "alerte", "info")}}
