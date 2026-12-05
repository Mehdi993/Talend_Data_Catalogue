"""Sources des jobs d'un client : dépôts Git, branche de référence, branches complémentaires (DECISIONS.md, 04/12/2026).

Le fichier de configuration (TOML, hors Git, un par client) déclare les dépôts :

    [[depots]]
    nom = "dwh"
    clone = 'D:\\IA\\code_source\\VGRF_EDH'   # clone en lecture seule, mis à jour par « git fetch »
    reference = "main"                       # la branche qui fait foi
    sous_projet = 1                          # niveau de dossier sous process/ qui forme un sous-projet (0 = aucun)
    dossiers_ignores = ["zOLD_JOB", "*ARCHIVE*"]   # facultatif : dossiers sous process/ à ne pas analyser
                                             # (jokers * et ?, majuscules indifférentes)

    [[depots.complements]]                   # facultatif, autant que nécessaire
    branche = "SALES_FORCE"                  # n'apporte que les jobs absents de la référence
    dossiers = ["DIGITALL/OPENFLEX"]         # facultatif : seulement ces dossiers (et leurs sous-dossiers)

En tête de fichier, facultatif :

    environnement_reference = "REC"          # environnement TMC dont la version fait foi (PROD par défaut s'il existe)

En fin de fichier, facultatif : conventions de nommage des jobs (règle B07 ; voir docs/exemples/sources.toml).

Un chemin de clone relatif part du dossier du fichier de configuration. Aucun secret dans ce fichier.
"""

import tomllib
from datetime import datetime, timezone
from pathlib import Path

from .contenu_job import CONTEXTES_REFERENCE
from .git import ErreurGit, collecter_dossier, collecter_git, relier_sous_jobs


class ErreurConfiguration(Exception):
    pass


def _liste(v, champ, ou):
    if v is None:
        return []
    if not isinstance(v, list) or not all(isinstance(x, str) and x.strip() for x in v):
        raise ErreurConfiguration(f"{ou} : « {champ} » doit être une liste de textes")
    return [x.strip().strip("/") for x in v]


def lire_configuration(fichier):
    """Liste des dépôts, vérifiés et complétés des valeurs par défaut."""
    fichier = Path(fichier)
    try:
        conf = tomllib.loads(fichier.read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise ErreurConfiguration(f"Fichier de configuration introuvable : {fichier}")
    except tomllib.TOMLDecodeError as e:
        raise ErreurConfiguration(f"{fichier} illisible : {e}")
    depots = conf.get("depots")
    if not isinstance(depots, list) or not depots:
        raise ErreurConfiguration(f"{fichier} : aucun dépôt déclaré (section [[depots]])")
    resultat, noms = [], set()
    for i, d in enumerate(depots, 1):
        ou = f"dépôt n° {i}"
        for champ in ("clone",):
            if not isinstance(d.get(champ), str) or not d[champ].strip():
                raise ErreurConfiguration(f"{ou} : « {champ} » manquant")
        clone = Path(d["clone"])
        if not clone.is_absolute():
            clone = fichier.parent / clone
        nom = str(d.get("nom") or clone.name)
        if nom in noms:
            raise ErreurConfiguration(f"{ou} : nom « {nom} » déjà utilisé")
        noms.add(nom)
        est_git = (clone / ".git").exists()
        if est_git and not d.get("reference"):
            raise ErreurConfiguration(f"{ou} ({nom}) : préciser la branche de référence, par exemple reference = \"main\"")
        niveau = d.get("sous_projet", 0)
        if not isinstance(niveau, int) or niveau < 0:
            raise ErreurConfiguration(f"{ou} ({nom}) : « sous_projet » doit être un entier (0 = aucun)")
        complements = []
        for c in d.get("complements") or []:
            if not isinstance(c, dict) or not c.get("branche"):
                raise ErreurConfiguration(f"{ou} ({nom}) : chaque complément doit avoir une « branche »")
            complements.append({"branche": str(c["branche"]),
                                "dossiers": _liste(c.get("dossiers"), "dossiers", f"{ou} ({nom})")})
        if complements and not est_git:
            raise ErreurConfiguration(f"{ou} ({nom}) : des branches complémentaires demandent un clone Git, pas un dossier")
        resultat.append({"nom": nom, "clone": clone, "git": est_git, "reference": str(d.get("reference") or ""),
                         "sous_projet": niveau, "complements": complements,
                         "dossiers_ignores": _liste(d.get("dossiers_ignores"), "dossiers_ignores", f"{ou} ({nom})")})
    return resultat


def lire_conventions(conf, fichier):
    """Section [conventions] : None si absente (l'outil déduira la convention), sinon les motifs de noms de jobs
    par défaut et par projet Talend. Une liste vide désactive la règle B07."""
    c = conf.get("conventions")
    if c is None:
        return None
    if not isinstance(c, dict):
        raise ErreurConfiguration(f"{fichier} : [conventions] doit être une section")
    projets = c.get("projets") or {}
    if not isinstance(projets, dict) or not all(isinstance(v, dict) for v in projets.values()):
        raise ErreurConfiguration(f"{fichier} : chaque projet de [conventions.projets.<PROJET>] doit être une section")
    return {"jobs": _liste(c.get("jobs"), "jobs", f"{fichier} [conventions]"),
            "projets": {p: _liste(v.get("jobs"), "jobs", f"{fichier} [conventions.projets.{p}]")
                        for p, v in projets.items()}}


def lire_reglages(fichier):
    """Réglages généraux du client (hors dépôts) : environnement_reference, conventions de nommage."""
    conf = tomllib.loads(Path(fichier).read_text(encoding="utf-8"))
    env = conf.get("environnement_reference")
    if env is not None and (not isinstance(env, str) or not env.strip()):
        raise ErreurConfiguration(f"{fichier} : « environnement_reference » doit être un nom d'environnement TMC")
    return {"environnement_reference": env.strip() if env else None, "conventions": lire_conventions(conf, fichier)}


def collecter_sources(depots, commits_cites=(), dossier_images=None, contextes=CONTEXTES_REFERENCE, journal=print):
    """Lit tous les dépôts et fusionne leurs jobs et leurs commits en une seule lecture (même forme que collecter_git)."""
    jobs, commits, sources = {}, {}, []
    for d in depots:
        if not d["clone"].exists():
            raise ErreurGit(f"Dossier introuvable pour le dépôt « {d['nom']} » : {d['clone']}")
        if d["git"]:
            journal(f"Dépôt {d['nom']} : branche {d['reference']}"
                    + "".join(f" + {c['branche']}" for c in d["complements"]) + " (lecture seule)")
            lec = collecter_git(d["clone"], d["reference"], commits_cites, dossier_images, contextes,
                                complements=d["complements"], nom_depot=d["nom"],
                                niveau_sous_projet=d["sous_projet"], dossiers_ignores=d["dossiers_ignores"])
        else:
            journal(f"Dépôt {d['nom']} : dossier sans .git, mode réduit")
            lec = collecter_dossier(d["clone"], dossier_images, contextes, niveau_sous_projet=d["sous_projet"],
                                    dossiers_ignores=d["dossiers_ignores"])
            lec["source"]["depot"] = d["nom"]
        for j in lec["jobs"]:
            if j["cle"] in jobs:
                autre = jobs[j["cle"]]["origine"]["depot"]
                raise ErreurGit(f"Le job {j['cle']} est dans deux dépôts ({autre} et {d['nom']}) : "
                                "un projet Talend ne doit être déclaré que dans un dépôt")
            jobs[j["cle"]] = j
        for sha, c in lec["commits"].items():
            if c["trouve"] or sha not in commits:  # un commit appartient au dépôt qui le connaît
                commits[sha] = c
        sources.append(lec["source"])
    relier_sous_jobs(jobs)  # un tRunJob peut appeler un job d'un autre dépôt
    premiere = sources[0] if sources else {}
    return {"source": {"plateforme": "Git", "mode": premiere.get("mode", "git"), "branche": premiere.get("branche", ""),
                       "commit": premiere.get("commit", ""), "depots": sources,
                       "lu_le": datetime.now(timezone.utc).isoformat(timespec="seconds"), "lecture_seule": True},
            "jobs": sorted(jobs.values(), key=lambda j: j["cle"]), "commits": commits}
