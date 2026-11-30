"""Lit l'orchestration d'un TMC, en lecture seule, et l'enregistre en local.

Utilisation (PowerShell) :
    $env:TMC_TOKEN = "votre jeton"      # jamais dans un fichier du dépôt
    $env:TMC_REGION = "eu"              # eu, us, us-west, ap ou au
    python collecte_tmc.py
    python collecte_tmc.py --environnement PROD --jours 7

Résultat dans exports/tmc/<date>/ (dossier exclu de Git) :
    brut.json           réponses de l'API, paramètres sensibles masqués
    orchestration.json  modèle commun (environnements, workspaces, projets, artefacts, tasks, plans)
    resume.md           résumé lisible pour vérifier la collecte
    audit.json          constats de l'audit (artefacts inutilisés, tasks non planifiées…)
    audit.md            rapport d'audit lisible, avec les recommandations

Pour refaire l'audit seul sur une collecte existante : python audit_tmc.py exports/tmc/<date>
"""

import argparse
import json
import os
import sys
from datetime import datetime
from pathlib import Path

import audit_tmc
from collecteurs.tmc import REGIONS, ClientTMC, ErreurTMC, collecter, resume, vers_modele


def main():
    ap = argparse.ArgumentParser(description="Collecte TMC en lecture seule")
    ap.add_argument("--environnement", action="append",
                    help="nom ou identifiant d'un environnement à lire (répétable). Par défaut : tous.")
    ap.add_argument("--jours", type=int, default=7, help="période des prochaines exécutions, en jours (7 par défaut)")
    ap.add_argument("--sans-prochaines", action="store_true", help="ne pas lire les prochaines exécutions (moins d'appels)")
    ap.add_argument("--sortie", default="exports/tmc", help="dossier de sortie (exports/tmc par défaut)")
    args = ap.parse_args()

    region = os.environ.get("TMC_REGION", "eu").lower()
    base = os.environ.get("TMC_BASE_URL") or REGIONS.get(region)
    if not base:
        sys.exit(f"Région inconnue « {region} ». Valeurs possibles : {', '.join(REGIONS)}.")
    jeton = os.environ.get("TMC_TOKEN", "").strip()

    try:
        client = ClientTMC(jeton, base)
        print(f"Lecture de {base} (lecture seule)")
        brut = collecter(client, args.environnement, args.jours, not args.sans_prochaines)
    except ErreurTMC as e:
        sys.exit(f"Erreur : {e}")

    modele = vers_modele(brut, region)
    dossier = Path(args.sortie) / datetime.now().strftime("%Y%m%d-%H%M")
    dossier.mkdir(parents=True, exist_ok=True)
    (dossier / "brut.json").write_text(json.dumps(brut, ensure_ascii=False, indent=2), encoding="utf-8")
    (dossier / "orchestration.json").write_text(json.dumps(modele, ensure_ascii=False, indent=2), encoding="utf-8")
    (dossier / "resume.md").write_text(resume(modele), encoding="utf-8")
    constats = audit_tmc.ecrire(dossier)
    print(f"\nTerminé. Fichiers écrits dans {dossier}")
    print(f"  {len(modele['artefacts'])} artefacts, {len(modele['tasks'])} tasks, {len(modele['plans'])} plans")
    print(f"  Audit : {len(constats)} constat(s), voir audit.md")


if __name__ == "__main__":
    main()
