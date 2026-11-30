"""Collecteur Git : liste les jobs Talend d'un dépôt, en lecture seule.

Python déterministe. On n'utilise que des commandes Git de lecture (ls-tree, cat-file, log, diff,
rev-parse) : aucun checkout, pull, fetch, commit ni changement de branche. La branche est lue telle
qu'elle est dans Git, pas dans les fichiers ouverts sur le disque.

Un projet Talend dans Git : <PROJET>/talend.project et <PROJET>/process/<dossiers>/<nom>_<version>.properties
(+ .item). Plusieurs versions d'un même job peuvent coexister ; on retient la plus haute.

Deux modes :
- « git » : un clone (dossier .git présent) ; on lit la branche de PROD et les commits cités par TMC ;
- « dossier » : un simple dossier (zip décompressé) ; on lit les fichiers, sans historique ni commit.
"""

import os
import re
import subprocess
from datetime import datetime, timezone
from pathlib import Path

import xml.etree.ElementTree as ET

# Seules commandes Git autorisées : toutes en lecture.
COMMANDES_LECTURE = {"rev-parse", "ls-tree", "cat-file", "log", "diff"}
FICHIER_JOB = re.compile(r"^(?P<projet>[^/]+)/process/(?:(?P<dossier>.+)/)?(?P<fichier>[^/]+)_(?P<version>\d+(?:\.\d+)+)\.(?P<ext>properties|item)$")


class ErreurGit(Exception):
    pass


def cle_job(projet, dossier, nom):
    return f"job:{projet}:{dossier}/{nom}" if dossier else f"job:{projet}:{nom}"


def cle_version(v):
    """« 0.10 » > « 0.9 » : comparaison numérique."""
    return tuple(int(x) for x in re.findall(r"\d+", v or ""))


def lire_properties(contenu):
    """Nom, version et état « supprimé » (corbeille du Studio) d'un fichier .properties."""
    try:
        racine = ET.fromstring(contenu)
    except ET.ParseError:
        return None

    def premier(nom):
        return next((e for e in racine.iter() if e.tag.rsplit("}", 1)[-1] == nom), None)

    prop = premier("Property")
    if prop is None or not prop.get("label"):
        return None
    etat = premier("ItemState")
    return {"nom": prop.get("label"), "version": prop.get("version") or "",
            "supprime": etat is not None and etat.get("deleted") == "true"}


def regrouper(fichiers, lire):
    """fichiers : chemins dans le dépôt ; lire(chemin) -> octets. Renvoie {clé: job}, version la plus haute."""
    jobs = {}
    for chemin in fichiers:
        m = FICHIER_JOB.match(chemin)
        if not m or m["ext"] != "properties":
            continue
        p = lire_properties(lire(chemin))
        if not p or p["supprime"]:
            continue
        dossier = m["dossier"] or ""
        cle = cle_job(m["projet"], dossier, p["nom"])
        j = jobs.setdefault(cle, {"cle": cle, "projet": m["projet"], "dossier": dossier, "nom": p["nom"],
                                  "version": "", "versions": [], "chemin": ""})
        j["versions"].append(p["version"])
        if cle_version(p["version"]) >= cle_version(j["version"]):
            j["version"], j["chemin"] = p["version"], chemin
    for j in jobs.values():
        j["versions"].sort(key=cle_version)
    return jobs


def fichiers_du_job(job, chemins):
    """Chemins (toutes versions, .item et .properties) qui appartiennent au job."""
    prefixe = f"{job['projet']}/process/{job['dossier'] + '/' if job['dossier'] else ''}{job['nom']}_"
    return [c for c in chemins if c.startswith(prefixe) and FICHIER_JOB.match(c)
            and FICHIER_JOB.match(c)["fichier"] == job["nom"]]


class DepotGit:
    """Accès en lecture seule à un clone Git, par la commande git."""

    def __init__(self, chemin):
        self.chemin = Path(chemin)
        if not (self.chemin / ".git").exists():
            raise ErreurGit(f"{self.chemin} n'est pas un clone Git (pas de dossier .git)")

    def git(self, *args, entree=None, ok_echec=False):
        if args[0] not in COMMANDES_LECTURE:
            raise ErreurGit(f"Commande Git refusée (lecture seule) : {args[0]}")
        env = dict(os.environ, GIT_OPTIONAL_LOCKS="0", GIT_TERMINAL_PROMPT="0")
        r = subprocess.run(["git", "-C", str(self.chemin), "-c", "core.quotepath=off", *args],
                           input=entree, capture_output=True, env=env)
        if r.returncode and not ok_echec:
            raise ErreurGit(f"git {' '.join(args)} : {r.stderr.decode('utf-8', 'replace').strip()}")
        return r if ok_echec else r.stdout

    def commit_de(self, ref):
        """SHA complet de la référence, ou None. Essaie aussi origin/<ref> (branche non extraite)."""
        for r in (ref, f"origin/{ref}"):
            res = self.git("rev-parse", "--verify", "--quiet", f"{r}^{{commit}}", ok_echec=True)
            if res.returncode == 0:
                return res.stdout.decode().strip()
        return None

    def fichiers(self, commit):
        sortie = self.git("ls-tree", "-r", "--name-only", "-z", commit)
        return [c for c in sortie.decode("utf-8").split("\0") if c and "/process/" in c]

    def lire_plusieurs(self, commit, chemins):
        """Contenu de plusieurs fichiers en un seul appel (git cat-file --batch)."""
        entree = "".join(f"{commit}:{c}\n" for c in chemins).encode("utf-8")
        sortie, contenus, i = self.git("cat-file", "--batch", entree=entree), {}, 0
        for c in chemins:
            fin = sortie.index(b"\n", i)
            entete = sortie[i:fin].split()
            i = fin + 1
            if len(entete) < 3:  # « … missing »
                continue
            taille = int(entete[2])
            contenus[c] = sortie[i:i + taille]
            i += taille + 1
        return contenus

    def jobs(self, commit):
        chemins = self.fichiers(commit)
        props = [c for c in chemins if c.endswith(".properties") and FICHIER_JOB.match(c)]
        contenus = self.lire_plusieurs(commit, props)
        return regrouper(props, lambda c: contenus.get(c, b"")), chemins

    def derniers_commits(self, commit, projets):
        """{chemin: (rang, sha, date, auteur)} : le dernier commit qui a touché chaque fichier (rang 0 = le plus récent)."""
        sortie = self.git("log", commit, "--format=%x01%H%x09%aI%x09%ae", "--name-only", "-z", "--",
                          *[f"{p}/process" for p in sorted(projets)]).decode("utf-8")
        vus = {}
        for rang, bloc in enumerate(sortie.split("\x01")[1:]):
            entete, _, reste = bloc.partition("\n")
            sha, date, auteur = (entete.split("\t") + ["", ""])[:3]
            for c in reste.split("\0"):
                c = c.strip("\n")
                if c and c not in vus:
                    vus[c] = (rang, sha, date, auteur)
        return vus

    def modifies_entre(self, avant, apres, projets):
        sortie = self.git("diff", "--name-only", "-z", avant, apres, "--", *[f"{p}/process" for p in sorted(projets)])
        return set(c for c in sortie.decode("utf-8").split("\0") if c)


def collecter_git(chemin, branche, commits_cites=()):
    """Lit les jobs de la branche de PROD et, pour chaque commit cité par TMC, les jobs qu'il contenait."""
    depot = DepotGit(chemin)
    tete = depot.commit_de(branche)
    if not tete:
        raise ErreurGit(f"Branche « {branche} » introuvable dans {chemin} (lancer « git fetch --all » ?)")
    jobs, chemins = depot.jobs(tete)
    projets = {j["projet"] for j in jobs.values()}
    if projets:
        derniers = depot.derniers_commits(tete, projets)
        for j in jobs.values():
            touches = [derniers[c] for c in fichiers_du_job(j, chemins) if c in derniers]
            _, sha, date, auteur = min(touches) if touches else (0, "", "", "")
            j.update(dernier_commit=sha, dernier_commit_date=date, dernier_commit_auteur=auteur)

    commits = {}
    for sha in sorted(set(c for c in commits_cites if c)):
        complet = depot.commit_de(sha)
        if not complet:
            commits[sha] = {"trouve": False, "jobs": {}}
            continue
        jobs_c, chemins_c = depot.jobs(complet)
        projets_c = {j["projet"] for j in jobs_c.values()} | projets
        modifies = depot.modifies_entre(complet, tete, projets_c) if projets_c else set()
        commits[sha] = {"trouve": True, "jobs": {
            cle: {"version": j["version"], "versions": j["versions"], "chemin": j["chemin"],
                  "projet": j["projet"], "nom": j["nom"],
                  "dans_branche": cle in jobs,
                  "modifie_depuis": bool(set(fichiers_du_job(j, chemins_c)) & modifies)
                  or cle not in jobs or jobs[cle]["version"] != j["version"]}
            for cle, j in jobs_c.items()}}

    return {"source": {"plateforme": "Git", "mode": "git", "branche": branche, "commit": tete,
                       "lu_le": datetime.now(timezone.utc).isoformat(timespec="seconds"), "lecture_seule": True},
            "jobs": sorted(jobs.values(), key=lambda j: j["cle"]), "commits": commits}


def collecter_dossier(chemin):
    """Mode réduit : un dossier sans .git (zip décompressé). Pas de commit, rapprochement par nom seulement."""
    racine = Path(chemin)
    fichiers = sorted(p.relative_to(racine).as_posix() for p in racine.glob("*/process/**/*.properties"))
    jobs = regrouper(fichiers, lambda c: (racine / c).read_bytes())
    for j in jobs.values():
        j.update(dernier_commit="", dernier_commit_date="", dernier_commit_auteur="")
    return {"source": {"plateforme": "Git", "mode": "dossier", "branche": "", "commit": "",
                       "lu_le": datetime.now(timezone.utc).isoformat(timespec="seconds"), "lecture_seule": True},
            "jobs": sorted(jobs.values(), key=lambda j: j["cle"]), "commits": {}}
