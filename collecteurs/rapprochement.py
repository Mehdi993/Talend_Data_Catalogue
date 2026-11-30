"""Rapprochement artefact (TMC ou TAC) → job dans Git. Python déterministe, sans accès réseau.

Entrées : les artefacts du modèle commun (orchestration.json) et la lecture Git (jobs.json).
Pour chaque artefact, dans l'ordre :
1. « commit » : le commit cité par l'artefact existe dans le dépôt et contenait un job de ce nom
   (dans le projet de l'artefact s'il est connu) ;
2. « nom et version » : un seul job de ce nom dans la branche de PROD, à la même version ;
3. « nom » : un seul job de ce nom dans la branche de PROD, mais à une autre version ;
sinon pas de lien, avec la raison (absent, ambigu).

Écart avec Git, à ne pas confondre avec « plus récente publiée dans TMC » :
- « modifié dans Git » : le job a changé dans la branche de PROD depuis le commit publié ;
- « absent de la branche » : le job publié n'existe pas dans la branche de PROD (publié depuis une autre branche).
"""

import re

METHODES = {"commit": "par commit", "nom_version": "par nom et version", "nom": "par nom (autre version)"}


def version_job(version_artefact):
    """Version du job Studio dans une version d'artefact TMC : « 0.1.0.20242504014250 » → « 0.1 »."""
    morceaux = re.findall(r"\d+", version_artefact or "")
    return ".".join(morceaux[:2])


def _par_nom(jobs, nom, projet):
    return [j for j in jobs if j["nom"] == nom and (not projet or j["projet"] == projet)]


def rapprocher_un(art, lecture):
    """Résultat pour un artefact : {job, methode, version_git, modifie_dans_git, dans_branche, raison}."""
    jobs, commits = lecture.get("jobs") or [], lecture.get("commits") or {}
    nom, projet, sha = art.get("nom") or "", art.get("projet") or "", art.get("commit") or ""
    vide = {"job": "", "methode": "", "version_git": "", "modifie_dans_git": None, "dans_branche": None, "raison": ""}

    c = commits.get(sha)
    if c and c.get("trouve"):
        trouves = [(cle, j) for cle, j in c["jobs"].items()
                   if j["nom"] == nom and (not projet or j["projet"] == projet)]
        if len(trouves) == 1:
            cle, j = trouves[0]
            en_prod = next((x for x in jobs if x["cle"] == cle), None)
            return {**vide, "job": cle, "methode": "commit", "version_git": en_prod["version"] if en_prod else "",
                    "modifie_dans_git": bool(j.get("modifie_depuis") and j.get("dans_branche")),
                    "dans_branche": bool(j.get("dans_branche"))}

    candidats = _par_nom(jobs, nom, projet) or (_par_nom(jobs, nom, "") if not projet else [])
    if len(candidats) > 1:
        return {**vide, "raison": f"{len(candidats)} jobs portent ce nom"}
    if not candidats:
        if sha and c is None:
            raison = "commit non lu"
        elif sha and not c.get("trouve"):
            raison = "commit absent du dépôt, et job absent de la branche"
        else:
            raison = "aucun job de ce nom dans la branche"
        return {**vide, "raison": raison}
    j = candidats[0]
    meme = version_job(art.get("derniere_version")) in j.get("versions", [j["version"]])
    return {**vide, "job": j["cle"], "methode": "nom_version" if meme else "nom", "version_git": j["version"],
            "dans_branche": True}


def rapprocher(artefacts, lecture):
    """{id d'artefact: résultat} et le bilan chiffré."""
    resultats = {a["id"]: rapprocher_un(a, lecture) for a in artefacts}
    relies = [r for r in resultats.values() if r["job"]]
    bilan = {"artefacts": len(artefacts), "relies": len(relies),
             "taux": round(100 * len(relies) / len(artefacts)) if artefacts else 0,
             "par_methode": {m: sum(1 for r in relies if r["methode"] == m) for m in METHODES},
             "modifies_dans_git": sum(1 for r in relies if r["modifie_dans_git"]),
             "hors_branche": sum(1 for r in relies if r["dans_branche"] is False)}
    return resultats, bilan
