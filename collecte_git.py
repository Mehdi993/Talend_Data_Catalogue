"""Lit les jobs Talend d'un dépôt Git cloné par le client, en lecture seule, et les relie aux artefacts TMC.

Utilisation (PowerShell) :
    python collecte_git.py D:\\clients\\VENTES_DWH --branche main --tmc exports/tmc/20261130-1843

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
import sys
from datetime import datetime
from pathlib import Path

from collecteurs.git import ErreurGit, collecter_dossier, collecter_git
from collecteurs.rapprochement import METHODES, rapprocher


def resume(lecture, artefacts=None, resultats=None, bilan=None):
    s = lecture["source"]
    l = [f"# Lecture Git du {s['lu_le']}", ""]
    if s["mode"] == "git":
        l.append(f"- Branche de PROD : `{s['branche']}` (commit `{s['commit'][:8]}`)")
        trouves = sum(1 for c in lecture["commits"].values() if c["trouve"])
        l.append(f"- Commits cités par TMC : {len(lecture['commits'])}, dont {trouves} présents dans le clone")
    else:
        l.append("- Mode réduit (dossier sans .git) : ni commit ni historique, rapprochement par nom seulement")
    projets = sorted({j["projet"] for j in lecture["jobs"]})
    l.append(f"- Jobs dans la branche : {len(lecture['jobs'])} (projets : {', '.join(projets) or 'aucun'})")
    if bilan:
        l += ["", "## Rapprochement artefact → job", "",
              f"**{bilan['relies']} artefacts sur {bilan['artefacts']} reliés à un job ({bilan['taux']} %)**", ""]
        l += [f"- {METHODES[m]} : {n}" for m, n in bilan["par_methode"].items()]
        l += [f"- modifiés dans Git depuis la publication : {bilan['modifies_dans_git']}",
              f"- publiés depuis une autre branche (absents de `{s['branche']}`) : {bilan['hors_branche']}",
              "", "## Artefacts non reliés", "", "| Artefact | Projet | Branche | Raison |", "|---|---|---|---|"]
        for a in sorted(artefacts, key=lambda a: a["nom"]):
            r = resultats[a["id"]]
            if not r["job"]:
                l.append(f"| {a['nom']} | {a.get('projet') or ''} | {a.get('branche') or ''} | {r['raison']} |")
    return "\n".join(l) + "\n"


def main():
    ap = argparse.ArgumentParser(description="Lecture des jobs Talend dans Git, en lecture seule")
    ap.add_argument("depot", help="dossier du clone Git (ou d'un zip décompressé)")
    ap.add_argument("--branche", default="", help="branche de PROD (obligatoire pour un clone Git)")
    ap.add_argument("--tmc", help="dossier d'une collecte TMC (exports/tmc/<date>) : relie ses artefacts aux jobs")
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
    try:
        if (Path(args.depot) / ".git").exists():
            if not args.branche:
                sys.exit("Préciser la branche de PROD : --branche main")
            print(f"Lecture de {args.depot}, branche {args.branche} (lecture seule)")
            lecture = collecter_git(args.depot, args.branche, [a.get("commit") for a in artefacts], images, contextes)
        else:
            print(f"Lecture de {args.depot} en mode réduit (pas de .git)")
            lecture = collecter_dossier(args.depot, images, contextes)
    except ErreurGit as e:
        sys.exit(f"Erreur : {e}")

    (dossier / "jobs.json").write_text(json.dumps(lecture, ensure_ascii=False, indent=2), encoding="utf-8")
    resultats = bilan = None
    if artefacts:
        resultats, bilan = rapprocher(artefacts, lecture)
        (dossier / "rapprochement.json").write_text(json.dumps(
            {"tmc": str(args.tmc), "bilan": bilan, "artefacts": resultats}, ensure_ascii=False, indent=2), encoding="utf-8")
    (dossier / "resume.md").write_text(resume(lecture, artefacts, resultats, bilan), encoding="utf-8")
    print(f"\nTerminé. Fichiers écrits dans {dossier}")
    print(f"  {len(lecture['jobs'])} jobs dans la branche, "
          f"{sum(len(j.get('images', [])) for j in lecture['jobs'])} images (job et tMap)")
    if bilan:
        print(f"  {bilan['relies']} artefacts sur {bilan['artefacts']} reliés à un job ({bilan['taux']} %)")


if __name__ == "__main__":
    main()
