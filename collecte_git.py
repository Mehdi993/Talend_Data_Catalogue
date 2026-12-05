"""Lit les jobs Talend des dépôts Git clonés par le client, en lecture seule, et les relie aux artefacts TMC.

Utilisation (PowerShell) :
    python collecte_git.py --config clients\\ACME.toml --tmc exports/tmc/20261130-1843
    python collecte_git.py D:\\clients\\VENTES_DWH --branche main --tmc exports/tmc/20261130-1843   (un seul dépôt)

Le fichier de configuration déclare les dépôts, la branche de référence et les branches complémentaires
(voir collecteurs/sources.py). Une branche complémentaire n'apporte que les jobs absents de la référence.

Le dépôt est cloné par le client lui-même (avec son propre accès), en dehors de ce dossier.
Pour lire toutes les branches citées par TMC : « git fetch --all » dans le clone, avant.
Sans dossier .git (zip décompressé), mode réduit : rapprochement par nom seulement.

Résultat dans exports/git/<date>/ (dossier exclu de Git) :
    jobs.json           jobs de la branche de PROD et des commits cités par TMC
    rapprochement.json  pour chaque artefact : job relié, méthode, écart avec Git (si --tmc)
    resume.md           résumé lisible, avec le taux de rapprochement
    images/             images du job et de ses tMap enregistrées par le Studio (.screenshot)
"""

import argparse
import json
import subprocess
import sys
from datetime import datetime
from pathlib import Path

from collecteurs.git import DepotGit, ErreurGit, relier_sous_jobs
from collecteurs.publication import appliquer, environnement_par_defaut
from collecteurs.sources import ErreurConfiguration, collecter_sources, lire_configuration, lire_reglages
from collecteurs.rapprochement import METHODES, rapprocher
from collecteurs.regles_job import constats_convention, constats_java_duplique


def exclus_publies(exclus, artefacts):
    """Jobs exclus par la configuration dont le nom est celui d'un artefact TMC : [(job exclu, [artefacts])]."""
    par_nom = {}
    for a in artefacts:
        par_nom.setdefault((a.get("nom") or "").lower(), []).append(
            a["nom"] + (f" ({a['environnement']})" if a.get("environnement") else ""))
    return [(e, sorted(set(par_nom[e["nom"].lower()]))) for e in exclus if e["nom"].lower() in par_nom]


def resume(lecture, artefacts=None, resultats=None, bilan=None):
    s = lecture["source"]
    l = [f"# Lecture Git du {s['lu_le']}", ""]
    for d in s.get("depots") or [s]:
        if d["mode"] == "git":
            l.append(f"- Dépôt `{d.get('depot', '')}` : branche de référence `{d['branche']}` (commit `{d['commit'][:8]}`)")
            for c in d.get("complements") or []:
                ou = f", dossiers {', '.join(c['dossiers'])}" if c["dossiers"] else ""
                l.append(f"  - complément `{c['branche']}` (commit `{c['commit'][:8]}`{ou}) : {c['jobs']} jobs absents de la référence")
        else:
            l.append(f"- Dépôt `{d.get('depot', '')}` : mode réduit (dossier sans .git), rapprochement par nom seulement")
        if d.get("dossiers_ignores"):
            l.append(f"  - dossiers exclus de l'analyse ({', '.join(d['dossiers_ignores'])}) : "
                     f"{len(d.get('exclus') or [])} jobs non lus")
    if any(d["mode"] == "git" for d in s.get("depots") or [s]):
        trouves = sum(1 for c in lecture["commits"].values() if c["trouve"])
        l.append(f"- Commits cités par TMC : {len(lecture['commits'])}, dont {trouves} présents dans les clones")
    projets = sorted({j["projet"] for j in lecture["jobs"]})
    l.append(f"- Jobs lus : {len(lecture['jobs'])} (projets : {', '.join(projets) or 'aucun'})")
    homonymes = [j["cle"] for j in lecture["jobs"] if j.get("homonyme")]
    if homonymes:
        l.append(f"- Homonymes (même nom dans deux dossiers, à vérifier) : {', '.join(homonymes)}")
    exclus = [e for d in s.get("depots") or [s] for e in d.get("exclus") or []]
    if exclus:
        par_dossier = {}
        for e in exclus:
            par_dossier[e["dossier"]] = par_dossier.get(e["dossier"], 0) + 1
        l += ["", "## Jobs exclus de l'analyse (configuration du client)", ""]
        l += [f"- `{dos or '(racine)'}` : {n} job{'s' if n > 1 else ''}" for dos, n in sorted(par_dossier.items())]
        # Ce qui tourne fait foi : un job exclu mais publié dans TMC est à signaler (exclusion à revoir ?).
        publies = exclus_publies(exclus, artefacts or [])
        if publies:
            l += ["", f"**Attention : {len(publies)} job{'s' if len(publies) > 1 else ''} exclu{'s' if len(publies) > 1 else ''}"
                  " mais publié{0} dans TMC** (même nom qu'un artefact) : l'exclusion est peut-être à revoir.".format(
                      "s" if len(publies) > 1 else ""), ""]
            l += [f"- {e['nom']} (`{e['dossier']}`) : artefact{'s' if len(a) > 1 else ''} {', '.join(a)}"
                  for e, a in publies]
    pub = s.get("publication")
    if pub:
        l += ["", "## Version qui tourne (ce qui tourne fait foi)", "",
              f"- Environnement de référence : {s.get('environnement_reference') or 'tous'}",
              f"- Jobs publiés documentés à leur version qui tourne : {pub['publies']}",
              f"- dont différents de la branche de référence : {pub['remplaces']}",
              f"- qui tournent en plusieurs versions : {pub['plusieurs']}"]
    if bilan:
        l += ["", "## Rapprochement artefact → job", "",
              f"**{bilan['relies']} artefacts sur {bilan['artefacts']} reliés à un job ({bilan['taux']} %)**", ""]
        l += [f"- {METHODES[m]} : {n}" for m, n in bilan["par_methode"].items()]
        l += [f"- modifiés dans Git depuis la publication : {bilan['modifies_dans_git']}",
              f"- publiés depuis une autre branche, absents des jobs lus : {bilan['hors_branche']}",
              "", "## Artefacts non reliés", "", "| Artefact | Projet | Branche | Raison |", "|---|---|---|---|"]
        for a in sorted(artefacts, key=lambda a: a["nom"]):
            r = resultats[a["id"]]
            if not r["job"]:
                l.append(f"| {a['nom']} | {a.get('projet') or ''} | {a.get('branche') or ''} | {r['raison']} |")
    return "\n".join(l) + "\n"


def version_outil():
    """Commit court de l'outil lui-même (son propre dépôt, en lecture), ou "" s'il est introuvable."""
    try:
        r = subprocess.run(["git", "-C", str(Path(__file__).resolve().parent), "rev-parse", "--short", "HEAD"],
                           capture_output=True, text=True, timeout=10)
        return r.stdout.strip() if r.returncode == 0 else ""
    except (OSError, subprocess.SubprocessError):
        return ""


def main():
    ap = argparse.ArgumentParser(description="Lecture des jobs Talend dans Git, en lecture seule")
    ap.add_argument("depot", nargs="?", help="dossier du clone Git (ou d'un zip décompressé), si pas de --config")
    ap.add_argument("--config", help="fichier de configuration du client (dépôts, branches) : remplace depot et --branche")
    ap.add_argument("--branche", default="", help="branche de référence (obligatoire pour un clone Git sans --config)")
    ap.add_argument("--tmc", help="dossier d'une collecte TMC (exports/tmc/<date>) : relie ses artefacts aux jobs")
    ap.add_argument("--environnement", help="environnement TMC dont la version fait foi (« ce qui tourne ») ; "
                                            "sinon celui de la configuration, sinon PROD s'il existe")
    ap.add_argument("--sortie", default="exports/git", help="dossier de sortie (exports/git par défaut)")
    ap.add_argument("--contexte", default="PROD",
                    help="nom du contexte Talend de production, ou plusieurs séparés par des virgules (PRD,PROD) : "
                         "ses valeurs résolvent schémas, chemins et URL (PROD par défaut)")
    args = ap.parse_args()

    artefacts = []
    if args.tmc:
        f = Path(args.tmc) / "orchestration.json"
        if not f.exists():
            sys.exit(f"Fichier introuvable : {f}")
        artefacts = json.loads(f.read_text(encoding="utf-8")).get("artefacts", [])

    contextes = tuple(x.strip() for x in args.contexte.split(",") if x.strip()) or ("PROD",)
    dossier = Path(args.sortie) / datetime.now().strftime("%Y%m%d-%H%M")
    images = dossier / "images"
    images.mkdir(parents=True, exist_ok=True)
    reglages = {}
    try:
        if args.config:
            depots = lire_configuration(args.config)
            reglages = lire_reglages(args.config)
        elif args.depot:
            clone = Path(args.depot)
            if (clone / ".git").exists() and not args.branche:
                sys.exit("Préciser la branche de référence : --branche main")
            depots = [{"nom": clone.name, "clone": clone, "git": (clone / ".git").exists(), "reference": args.branche,
                       "sous_projet": 0, "complements": [], "dossiers_ignores": []}]
        else:
            sys.exit("Préciser --config <fichier.toml>, ou le dossier du dépôt et --branche")
        lecture = collecter_sources(depots, [a.get("commit") for a in artefacts], images, contextes)
    except (ErreurGit, ErreurConfiguration) as e:
        sys.exit(f"Erreur : {e}")

    resultats = bilan = None
    if artefacts:
        resultats, bilan = rapprocher(artefacts, lecture)
        (dossier / "rapprochement.json").write_text(json.dumps(
            {"tmc": str(args.tmc), "bilan": bilan, "artefacts": resultats}, ensure_ascii=False, indent=2), encoding="utf-8")
        # Ce qui tourne fait foi : un job publié est documenté à la version du commit cité par TMC.
        env = args.environnement or reglages.get("environnement_reference") or environnement_par_defaut(artefacts)
        clones = {d["nom"]: d["clone"] for d in depots}
        ouverts = {}

        def ouvrir(nom):
            if nom not in ouverts:
                ouverts[nom] = DepotGit(clones[nom])
            return ouverts[nom]
        print(f"Version qui tourne : environnement {env or 'tous'} ; lecture des versions publiées…")
        try:
            pub = appliquer(lecture, artefacts, resultats, ouvrir, env, images, contextes)
        except ErreurGit as e:
            sys.exit(f"Erreur : {e}")
        relier_sous_jobs({j["cle"]: j for j in lecture["jobs"]})
        lecture["source"]["environnement_reference"] = env or ""
        lecture["source"]["publication"] = pub
    # B05 : la seule règle qui compare les jobs entre eux, une fois tous les jobs lus (versions qui tournent comprises).
    doublons = constats_java_duplique(lecture["jobs"])
    # Version de l'outil qui a fait la collecte : l'historique signale deux collectes analysées différemment.
    lecture["source"]["version_outil"] = version_outil()
    # B07 : noms hors de la convention déclarée par le client ; sans [conventions], l'application la déduira.
    lecture["source"]["conventions"] = reglages.get("conventions")
    hors_convention = constats_convention(lecture["jobs"], reglages.get("conventions"))
    (dossier / "jobs.json").write_text(json.dumps(lecture, ensure_ascii=False, indent=2), encoding="utf-8")
    (dossier / "resume.md").write_text(resume(lecture, artefacts, resultats, bilan), encoding="utf-8")
    print(f"\nTerminé. Fichiers écrits dans {dossier}")
    exclus = [e for d in lecture["source"].get("depots") or [lecture["source"]] for e in d.get("exclus") or []]
    if exclus:
        publies = exclus_publies(exclus, artefacts)
        print(f"  {len(exclus)} jobs exclus par la configuration (dossiers_ignores)"
              + (f", dont {len(publies)} publiés dans TMC : voir resume.md" if publies else ""))
    if doublons:
        print(f"  {doublons} blocs de code Java copiés dans plusieurs jobs (règle B05)")
    if reglages.get("conventions") is None:
        print("  Conventions de nommage non déclarées : la convention constatée sera montrée dans l'Analyse du projet")
    else:
        print(f"  {hors_convention} jobs hors de la convention de nommage déclarée (règle B07)")
    print(f"  {len(lecture['jobs'])} jobs lus, "
          f"{sum(len(j.get('images', [])) for j in lecture['jobs'])} images (job et tMap)")
    if bilan:
        print(f"  {bilan['relies']} artefacts sur {bilan['artefacts']} reliés à un job ({bilan['taux']} %)")
        p = lecture["source"]["publication"]
        print(f"  {p['publies']} jobs publiés lus à leur version qui tourne, dont {p['remplaces']} différents de la "
              f"référence et {p['plusieurs']} qui tournent en plusieurs versions")


if __name__ == "__main__":
    main()
