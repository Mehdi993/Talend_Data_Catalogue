"""Ce qui tourne fait foi (DECISIONS.md, « Sources des jobs », 04/12/2026).

Un job publié dans TMC est documenté à la version du commit cité par l'artefact, pas à celle de la branche de
référence. Python déterministe, lecture seule (commandes Git de lecture seulement).

Choix de la version qui tourne, pour un job :
- seuls les artefacts reliés « par commit » comptent (sans commit, on ne sait pas lire la version publiée) ;
- seuls ceux de l'environnement de référence (réglage du client, PROD par défaut s'il existe) ;
- parmi eux, la publication la plus récente ; les autres versions publiées sont listées (« autres »).

Les écarts avec la branche de référence sont décrits sur le contenu utile : composants ajoutés, retirés,
activés ou désactivés, paramètres modifiés (noms seulement, jamais les valeurs : elles peuvent être des secrets),
liens modifiés. La mise en page du Studio (positions, tailles) est ignorée.
"""

import xml.etree.ElementTree as ET

from .git import ajouter_contenu, avancement

# Attributs et paramètres d'affichage du Studio : sans effet sur ce que fait le job.
ATTRIBUTS_UI = {"posX", "posY", "sizeX", "sizeY", "offsetLabelX", "offsetLabelY", "minimized", "sizeState", "show"}
PARAMETRES_UI = {"LABEL", "HINT", "SHOW_HINT", "CONNECTION_FORMAT", "INFORMATION", "COMMENT", "UPDATE_COMPONENTS",
                 "SCREEN_OFFSET_X", "SCREEN_OFFSET_Y", "PROPERTY:PROPERTY_TYPE"}
MAX_ECARTS = 15


def _local(tag):
    return tag.rsplit("}", 1)[-1]


def _composants(contenu):
    """{nom unique: (type, actif, {paramètre: empreinte})} et l'ensemble des liens (source, cible, type)."""
    racine = ET.fromstring(contenu)
    noeuds, liens = {}, set()
    for e in racine:
        t = _local(e.tag)
        if t == "node":
            params, nom, actif = {}, "", True
            for p in e:
                if _local(p.tag) != "elementParameter":
                    continue
                n = p.get("name", "")
                if n == "UNIQUE_NAME":
                    nom = p.get("value", "")
                elif n == "ACTIVATE":
                    actif = p.get("value", "true") != "false"
                elif n not in PARAMETRES_UI:
                    enfants = "".join(f"{c.get('elementRef')}={c.get('value')};" for c in p)
                    params[n] = (p.get("value"), enfants)
            # Le contenu d'un tMap (nodeData) compte comme un paramètre : mapping, filtres, jointures.
            for d in e:
                if _local(d.tag) == "nodeData":
                    for x in d.iter():
                        for k in list(x.attrib):
                            if k in ATTRIBUTS_UI or k.lower().startswith(("size", "pos")):
                                del x.attrib[k]
                    params["(mapping)"] = (ET.tostring(d), "")
            if nom:
                noeuds[nom] = (e.get("componentName", ""), actif, params)
        elif t == "connection":
            liens.add((e.get("source"), e.get("target"), e.get("connectorName") or e.get("lineStyle")))
    return noeuds, liens


def ecarts(publie, reference):
    """Écarts utiles de la version publiée par rapport à la référence, en phrases courtes (au plus MAX_ECARTS)."""
    if publie is None or reference is None:
        return ["fichier .item absent d'une des deux versions"]
    try:
        (np_, lp), (nr, lr) = _composants(publie), _composants(reference)
    except ET.ParseError:
        return ["fichier .item illisible"]
    res = []
    for n in sorted(set(nr) - set(np_)):
        res.append(f"{n} ({nr[n][0]}) : dans la référence, absent de la version qui tourne")
    for n in sorted(set(np_) - set(nr)):
        res.append(f"{n} ({np_[n][0]}) : dans la version qui tourne, retiré de la référence")
    for n in sorted(set(np_) & set(nr)):
        (_, ap, pp), (_, ar, pr) = np_[n], nr[n]
        if ap != ar:
            res.append(f"{n} : {'actif' if ap else 'désactivé'} dans la version qui tourne, "
                       f"{'actif' if ar else 'désactivé'} dans la référence")
        changes = sorted(k for k in set(pp) | set(pr) if pp.get(k) != pr.get(k))
        if changes:
            res.append(f"{n} : {', '.join(changes[:6])}{'…' if len(changes) > 6 else ''} "
                       f"modifié{'s' if len(changes) > 1 else ''}")
    if lp != lr:
        res.append(f"liens entre composants : {len(lr - lp)} ajouté(s), {len(lp - lr)} retiré(s) dans la référence")
    if len(res) > MAX_ECARTS:
        res = res[:MAX_ECARTS] + [f"et {len(res) - MAX_ECARTS} autres écarts"]
    return res


def choisir(artefacts, environnement):
    """Artefacts d'un job → (version retenue, autres versions publiées). Chaque artefact : dict avec commit,
    environnement, publie_le. None si aucun artefact n'a de commit lisible dans l'environnement de référence."""
    lisibles = [a for a in artefacts if a.get("commit")]
    if environnement:
        lisibles = [a for a in lisibles if a.get("environnement") == environnement]
    if not lisibles:
        return None, []
    lisibles.sort(key=lambda a: (a.get("publie_le") or a.get("commit_date") or "", a.get("commit")), reverse=True)
    retenu = lisibles[0]
    # Une version = un commit ; ses workspaces sont regroupés (le même commit publié trois fois n'est qu'une version).
    par_commit = {}
    for a in lisibles:
        par_commit.setdefault(a["commit"], []).append(a)
    autres = []
    for commit, arts in par_commit.items():
        if commit != retenu["commit"]:
            autres.append({**arts[0], "workspaces": sorted({x.get("workspace") or x.get("environnement") or "?" for x in arts})})
    retenu = {**retenu, "workspaces": sorted({x.get("workspace") or x.get("environnement") or "?"
                                               for x in par_commit[retenu["commit"]]})}
    return retenu, autres


def environnement_par_defaut(artefacts):
    """PROD si un environnement porte ce nom, sinon aucun (tous les environnements comptent)."""
    noms = {a.get("environnement") for a in artefacts}
    return next((n for n in noms if (n or "").upper() in ("PROD", "PRD", "PRODUCTION")), None)


def _resume(a):
    r = {k: a.get(k) or "" for k in ("nom", "environnement", "workspace", "branche", "commit", "derniere_version",
                                     "publie_le", "commit_auteur", "commit_date")}
    r["workspaces"] = a.get("workspaces") or [r["workspace"] or r["environnement"] or "?"]
    return r


def appliquer(lecture, artefacts, resultats, ouvrir_depot, environnement, dossier_images=None, contextes=None):
    """Remplace, pour chaque job publié, son contenu par celui de la version qui tourne.
    ouvrir_depot(nom) -> DepotGit. Renvoie le bilan {publies, remplaces, plusieurs}."""
    jobs = {j["cle"]: j for j in lecture["jobs"]}
    par_job = {}
    for a in artefacts:
        r = resultats.get(a["id"]) or {}
        if r.get("job") in jobs and r.get("methode") == "commit":
            par_job.setdefault(r["job"], []).append(a)
    cache, bilan = {}, {"publies": 0, "remplaces": 0, "plusieurs": 0}
    for i, (cle, arts) in enumerate(sorted(par_job.items()), 1):
        avancement("Versions publiées", i, len(par_job))
        retenu, autres = choisir(arts, environnement)
        if not retenu:
            continue
        c = lecture["commits"].get(retenu["commit"]) or {}
        au_commit = (c.get("jobs") or {}).get(cle)
        if not (c.get("trouve") and au_commit):
            continue
        j = jobs[cle]
        bilan["publies"] += 1
        bilan["plusieurs"] += bool(autres)
        publication = {"artefact": _resume(retenu), "autres": [_resume(a) for a in autres],
                       "environnement": environnement or ""}
        if au_commit.get("modifie_depuis"):
            depot = ouvrir_depot(c.get("depot") or j["origine"]["depot"])
            sha = depot.commit_de(retenu["commit"])
            if sha not in cache:
                cache[sha] = depot.jobs(sha)
            jobs_c, chemins_c = cache[sha]
            pj = dict(jobs_c.get(cle) or {})
            if not pj:
                continue
            item_pub = pj["chemin"][: -len(".properties")] + ".item"
            item_ref = j["chemin"][: -len(".properties")] + ".item"
            lus = depot.lire_plusieurs(sha, [item_pub])
            ref = depot.lire_plusieurs(j["origine"]["commit"], [item_ref])
            publication["reference"] = {"branche": j["origine"]["branche"], "commit": j["origine"]["commit"],
                                        "version": j["version"], "dernier_commit_date": j.get("dernier_commit_date", ""),
                                        "dernier_commit_auteur": j.get("dernier_commit_auteur", "")}
            publication["ecarts"] = ecarts(lus.get(item_pub), ref.get(item_ref))
            un = {cle: pj}
            kw = {"contextes": contextes} if contextes else {}
            ajouter_contenu(un, chemins_c, lambda cs: depot.lire_plusieurs(sha, cs), dossier_images, barre=False, **kw)
            for k in ("version", "versions", "chemin", "dossier", "id_talend", "objectif", "description", "contenu"):
                if k in pj:
                    j[k] = pj[k]
            if dossier_images:
                j["images"] = pj.get("images", [])
            j.update(dernier_commit=sha, dernier_commit_date=retenu.get("commit_date") or "",
                     dernier_commit_auteur=retenu.get("commit_auteur") or "")
            j["origine"] = {**j["origine"], "branche": retenu.get("branche") or "", "commit": sha, "motif": "publié"}
            bilan["remplaces"] += 1
        j["publication"] = publication
    return bilan
