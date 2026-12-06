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

import fnmatch
import os
import re
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

import xml.etree.ElementTree as ET

from .contenu_job import CONTEXTES_REFERENCE, analyser_item, ecoute_les_erreurs
from .contexte_job import reglage_du_projet
from .routines import derniere_version, methodes
from .images_job import extraire_images, nom_fichier

# Seules commandes Git autorisées : toutes en lecture.
COMMANDES_LECTURE = {"rev-parse", "ls-tree", "cat-file", "log", "diff"}
FICHIER_JOB = re.compile(r"^(?P<projet>[^/]+)/process/(?:(?P<dossier>.+)/)?(?P<fichier>[^/]+)_(?P<version>\d+(?:\.\d+)+)\.(?P<ext>properties|item)$")


class ErreurGit(Exception):
    pass


def cle_job(projet, nom, dossier=None):
    """Clé stable d'un job : job:<projet>:<nom> (le Studio interdit deux jobs de même nom dans un projet).
    Le dossier n'y entre que pour départager des homonymes (cas anormal, signalé par « homonyme »)."""
    return f"job:{projet}:{dossier}/{nom}" if dossier else f"job:{projet}:{nom}"


def sous_projet(dossier, niveau):
    """Les « niveau » premiers dossiers sous process/ : CROSS/PIAZ_BI → CROSS au niveau 1 ; vide au niveau 0."""
    return "/".join((dossier or "").split("/")[:niveau]) if niveau else ""


def dans_dossiers(dossier, prefixes):
    """Vrai si le dossier est l'un des préfixes ou en dessous (aucun préfixe = tout).
    Un préfixe peut contenir des jokers (* ou ?), sans tenir compte des majuscules : il est comparé à chaque niveau
    du chemin (« A », « A/B », « A/B/C »…). « zOLD* » : dossiers de premier niveau qui commencent par zOLD ;
    « *ARCHIVE* » : tout dossier dont le chemin contient ARCHIVE, à n'importe quelle profondeur ;
    « */TEST » : un dossier TEST sous n'importe quel dossier."""
    if not prefixes:
        return True
    d = (dossier or "").strip("/")
    niveaux = ["/".join(d.split("/")[:i]) for i in range(1, d.count("/") + 2)] if d else []
    for x in prefixes:
        x = x.strip("/")
        if any(c in x for c in "*?["):
            if any(fnmatch.fnmatch(n.lower(), x.lower()) for n in niveaux):
                return True
        elif d == x or d.startswith(x + "/"):
            return True
    return False


def separer_exclus(jobs, dossiers_ignores):
    """(jobs gardés, jobs exclus) d'après les dossiers à ignorer de la configuration du client."""
    if not dossiers_ignores:
        return jobs, []
    exclus = [j for j in jobs.values() if dans_dossiers(j["dossier"], dossiers_ignores)]
    noms = {id(j) for j in exclus}
    return ({k: j for k, j in jobs.items() if id(j) not in noms},
            [{"projet": j["projet"], "nom": j["nom"], "dossier": j["dossier"]} for j in exclus])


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
    return {"nom": prop.get("label"), "version": prop.get("version") or "", "id": prop.get("id") or "",
            "objectif": prop.get("purpose") or "", "description": prop.get("description") or "",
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
        cle = (m["projet"], dossier, p["nom"])
        j = jobs.setdefault(cle, {"cle": "", "projet": m["projet"], "dossier": dossier, "nom": p["nom"],
                                  "version": "", "versions": [], "chemin": ""})
        j["versions"].append(p["version"])
        if cle_version(p["version"]) >= cle_version(j["version"]):
            j.update(version=p["version"], chemin=chemin, id_talend=p["id"], objectif=p["objectif"],
                     description=p["description"])
    for j in jobs.values():
        j["versions"].sort(key=cle_version)
    # Clé finale par nom ; des homonymes (même nom, dossiers différents) gardent leur dossier dans la clé.
    compte = {}
    for projet, _, nom in jobs:
        compte[(projet, nom)] = compte.get((projet, nom), 0) + 1
    finaux = {}
    for (projet, dossier, nom), j in jobs.items():
        homonyme = compte[(projet, nom)] > 1
        j["cle"] = cle_job(projet, nom, dossier if homonyme else None)
        j["homonyme"] = homonyme
        finaux[j["cle"]] = j
    return finaux


def fichiers_du_job(job, chemins):
    """Chemins (toutes versions, .item et .properties) qui appartiennent au job."""
    prefixe = f"{job['projet']}/process/{job['dossier'] + '/' if job['dossier'] else ''}{job['nom']}_"
    return [c for c in chemins if c.startswith(prefixe) and FICHIER_JOB.match(c)
            and FICHIER_JOB.match(c)["fichier"] == job["nom"]]


FICHIER_JOBLET = re.compile(r"^[^/]+/joblets/(?:.+/)?(?P<nom>[^/]+)_\d+(?:\.\d+)+\.properties$")
FICHIER_ROUTINE = re.compile(r"^[^/]+/code/routines/(?:.+/)?(?P<nom>[^/]+)_\d+(?:\.\d+)+\.item$")



def _texte(contenu):
    """Contenu d'un fichier lu dans Git (octets) en texte ; vide s'il est absent."""
    return contenu.decode("utf-8", "replace") if isinstance(contenu, bytes) else (contenu or "")
def avancement(libelle, fait, total):
    """Barre d'avancement sur la console (stderr), pour savoir si une longue lecture tourne encore."""
    if not total or not sys.stderr.isatty():  # pas de barre dans un journal ou pendant les tests
        return
    plein = 30 * fait // total
    sys.stderr.write(chr(13) + f"  {libelle} : [{'#' * plein}{'.' * (30 - plein)}] {fait}/{total}")
    if fait == total:
        sys.stderr.write(chr(10))
    sys.stderr.flush()


def ajouter_contenu(jobs, chemins, lire_plusieurs, dossier_images=None, contextes=CONTEXTES_REFERENCE, barre=True):
    """Analyse le .item de la version retenue de chaque job (collecteurs/contenu_job.py) et relie les tRunJob.
    Si dossier_images est donné, y écrit les images du .screenshot (job et tMap) et les liste dans job["images"]."""
    joblets = {m["nom"] for m in map(FICHIER_JOBLET.match, chemins) if m}
    items_joblets = {c[: -len(".properties")] + ".item": m["nom"] for c, m in
                     ((c, FICHIER_JOBLET.match(c)) for c in chemins) if m}
    routines = {m["nom"] for m in map(FICHIER_ROUTINE.match, chemins) if m}
    items = {cle: j["chemin"][: -len(".properties")] + ".item" for cle, j in jobs.items()}
    captures = {cle: j["chemin"][: -len(".properties")] + ".screenshot" for cle, j in jobs.items()}
    # Routines : code de la version la plus récente, pour joindre à chaque job les méthodes qu'il appelle.
    items_routines = derniere_version(chemins)
    a_lire = list(items.values()) + list(items_joblets) + list(items_routines.values())         + (list(captures.values()) if dossier_images else [])
    # Réglage du projet (chargement implicite du contexte) : <projet>/.settings/project.settings.
    reglages = sorted({j["chemin"].split("/", 1)[0] + "/.settings/project.settings" for j in jobs.values()})
    contenus = lire_plusieurs(a_lire + reglages)  # un fichier absent est simplement ignoré
    reglages = {r.split("/", 1)[0]: reglage_du_projet(contenus.get(r)) for r in reglages}
    # Joblets de gestion d'erreur : celles qui écoutent les erreurs du job (tLogCatcher actif).
    joblets_erreur = {nom for chemin, nom in items_joblets.items() if ecoute_les_erreurs(contenus.get(chemin))}
    codes_routines = {nom: methodes(_texte(contenus.get(chemin))) for nom, chemin in items_routines.items()}
    for i, (cle, j) in enumerate(jobs.items(), 1):
        if barre:
            avancement("Analyse des jobs", i, len(jobs))
        c = contenus.get(items[cle])
        j["contenu"] = analyser_item(c, joblets, routines, contextes_reference=contextes,
                                     joblets_erreur=joblets_erreur) if c is not None else {"erreur": "fichier .item absent"}
        # Code des méthodes de routines appelées (rangé dans le détail du job à l'import).
        code = {f"{r['routine']}.{r['methode']}": codes_routines.get(r["routine"], {}).get(r["methode"], "")
                for r in j["contenu"].get("routines", [])}
        if code:
            j["contenu"]["routines_code"] = code
        implicite = j["contenu"].get("chargement_implicite")
        if implicite and implicite["projet"]:
            projet = reglages.get(j["chemin"].split("/", 1)[0])
            implicite.update(projet or {"actif": None, "source": ""})   # None : réglage du projet illisible
        if dossier_images:
            j["images"] = []
            for nom, png, largeur, hauteur in extraire_images(contenus.get(captures[cle]),
                                                              set(j["contenu"].get("tmaps_noms", []))):
                fichier = nom_fichier(cle, nom)
                (Path(dossier_images) / fichier).write_bytes(png)
                j["images"].append({"nom": nom, "fichier": fichier, "largeur": largeur, "hauteur": hauteur})


def relier_sous_jobs(jobs):
    """Clé du job appelé par chaque tRunJob : par identifiant Talend, sinon par nom s'il est unique."""
    par_id = {j.get("id_talend"): cle for cle, j in jobs.items() if j.get("id_talend")}
    par_nom = {}
    for cle, j in jobs.items():
        par_nom.setdefault(j["nom"], []).append(cle)
    for j in jobs.values():
        for s in (j.get("contenu") or {}).get("sous_jobs", []):
            homonymes = par_nom.get(s["nom"], [])
            s["cle"] = par_id.get(s["id"]) or (homonymes[0] if len(homonymes) == 1 else "")


def _completer(jobs, depot, nom_depot, branche, commit, motif, niveau):
    for j in jobs.values():
        j["sous_projet"] = sous_projet(j["dossier"], niveau)
        j["origine"] = {"depot": nom_depot, "branche": branche, "commit": commit, "motif": motif}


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
        """SHA complet de la référence, ou None. origin/<ref> d'abord : « git fetch » met à jour les branches
        distantes, pas les branches locales du clone (qui peuvent être en retard)."""
        for r in (f"origin/{ref}", ref):
            res = self.git("rev-parse", "--verify", "--quiet", f"{r}^{{commit}}", ok_echec=True)
            if res.returncode == 0:
                return res.stdout.decode().strip()
        return None

    def fichiers(self, commit):
        sortie = self.git("ls-tree", "-r", "--name-only", "-z", commit)
        return [c for c in sortie.decode("utf-8").split("\0")
                if c and ("/process/" in c or "/joblets/" in c or "/code/routines/" in c)]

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


def collecter_git(chemin, branche, commits_cites=(), dossier_images=None, contextes=CONTEXTES_REFERENCE,
                  complements=(), nom_depot="", niveau_sous_projet=0, dossiers_ignores=()):
    """Lit les jobs de la branche de référence, puis ceux des branches complémentaires absents de la référence,
    et, pour chaque commit cité par TMC, les jobs qu'il contenait.
    complements : [{"branche": "SALES_FORCE", "dossiers": ["DIGITALL/OPENFLEX"]}] (dossiers facultatifs)."""
    depot = DepotGit(chemin)
    nom_depot = nom_depot or Path(chemin).name
    tete = depot.commit_de(branche)
    if not tete:
        raise ErreurGit(f"Branche « {branche} » introuvable dans {chemin} (lancer « git fetch --all » ?)")

    exclus = {}

    def lire_branche(commit, garder):
        jobs, chemins = depot.jobs(commit)
        jobs, ex = separer_exclus({k: j for k, j in jobs.items() if garder(j)}, dossiers_ignores)
        for e in ex:
            exclus.setdefault((e["projet"], e["nom"]), e)
        ajouter_contenu(jobs, chemins, lambda cs: depot.lire_plusieurs(commit, cs), dossier_images, contextes=contextes)
        projets = {j["projet"] for j in jobs.values()}
        if projets:
            derniers = depot.derniers_commits(commit, projets)
            for j in jobs.values():
                touches = [derniers[c] for c in fichiers_du_job(j, chemins) if c in derniers]
                _, sha, date, auteur = min(touches) if touches else (0, "", "", "")
                j.update(dernier_commit=sha, dernier_commit_date=date, dernier_commit_auteur=auteur)
        return jobs

    jobs = lire_branche(tete, lambda j: True)
    _completer(jobs, depot, nom_depot, branche, tete, "référence", niveau_sous_projet)
    lus = []
    for comp in complements:
        b = comp["branche"]
        c = depot.commit_de(b)
        if not c:
            raise ErreurGit(f"Branche complémentaire « {b} » introuvable dans {chemin} (lancer « git fetch --all » ?)")
        deja = {(j["projet"], j["nom"]) for j in jobs.values()}
        ajout = lire_branche(c, lambda j: (j["projet"], j["nom"]) not in deja and dans_dossiers(j["dossier"], comp.get("dossiers")))
        _completer(ajout, depot, nom_depot, b, c, "complément", niveau_sous_projet)
        jobs.update(ajout)
        lus.append({"branche": b, "commit": c, "dossiers": list(comp.get("dossiers") or []), "jobs": len(ajout)})
    relier_sous_jobs(jobs)

    commits = {}
    projets = {j["projet"] for j in jobs.values()}
    for sha in sorted(set(c for c in commits_cites if c)):
        complet = depot.commit_de(sha)
        if not complet:
            commits[sha] = {"trouve": False, "jobs": {}}
            continue
        jobs_c, chemins_c = depot.jobs(complet)
        projets_c = {j["projet"] for j in jobs_c.values()} | projets
        modifies = {}  # commit d'origine → fichiers modifiés depuis le commit publié

        def modifie(cle, j):
            if cle not in jobs:
                return True
            o = jobs[cle]["origine"]["commit"]
            if o not in modifies:
                modifies[o] = depot.modifies_entre(complet, o, projets_c) if projets_c else set()
            return bool(set(fichiers_du_job(j, chemins_c)) & modifies[o]) or jobs[cle]["version"] != j["version"]

        commits[sha] = {"trouve": True, "depot": nom_depot, "jobs": {
            cle: {"version": j["version"], "versions": j["versions"], "chemin": j["chemin"],
                  "projet": j["projet"], "nom": j["nom"], "dossier": j["dossier"],
                  "dans_branche": cle in jobs, "modifie_depuis": modifie(cle, j)}
            for cle, j in jobs_c.items()}}

    return {"source": {"plateforme": "Git", "mode": "git", "depot": nom_depot, "branche": branche, "commit": tete,
                       "complements": lus, "dossiers_ignores": list(dossiers_ignores),
                       "exclus": sorted(exclus.values(), key=lambda e: (e["dossier"], e["nom"])),
                       "lu_le": datetime.now(timezone.utc).isoformat(timespec="seconds"), "lecture_seule": True},
            "jobs": sorted(jobs.values(), key=lambda j: j["cle"]), "commits": commits}


def collecter_dossier(chemin, dossier_images=None, contextes=CONTEXTES_REFERENCE, niveau_sous_projet=0,
                      dossiers_ignores=()):
    """Mode réduit : un dossier sans .git (zip décompressé). Pas de commit, rapprochement par nom seulement."""
    racine = Path(chemin)
    fichiers = sorted(p.relative_to(racine).as_posix()
                      for motif in ("*/process/**/*.properties", "*/joblets/**/*.properties", "*/code/routines/**/*.item")
                      for p in racine.glob(motif))
    jobs, exclus = separer_exclus(regrouper(fichiers, lambda c: (racine / c).read_bytes()), dossiers_ignores)
    ajouter_contenu(jobs, fichiers, lambda cs: {c: (racine / c).read_bytes() for c in cs if (racine / c).exists()},
                    dossier_images, contextes=contextes)
    relier_sous_jobs(jobs)
    for j in jobs.values():
        j.update(dernier_commit="", dernier_commit_date="", dernier_commit_auteur="")
    _completer(jobs, None, racine.name, "", "", "dossier", niveau_sous_projet)
    return {"source": {"plateforme": "Git", "mode": "dossier", "branche": "", "commit": "",
                       "dossiers_ignores": list(dossiers_ignores),
                       "exclus": sorted(exclus, key=lambda e: (e["dossier"], e["nom"])),
                       "lu_le": datetime.now(timezone.utc).isoformat(timespec="seconds"), "lecture_seule": True},
            "jobs": sorted(jobs.values(), key=lambda j: j["cle"]), "commits": {}}
