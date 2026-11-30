"""Audit de l'orchestration : ce qui existe et ce qu'on peut nettoyer.

Lit orchestration.json (le modèle commun, TMC aujourd'hui, TAC demain) et produit des constats
avec une gravité et une recommandation. Python déterministe, aucun appel à TMC.

Utilisation :
    python audit_tmc.py exports/tmc/<date>

Écrit dans ce dossier :
    audit.json   les constats (pour l'application)
    audit.md     le rapport lisible
"""

import json
import sys
from collections import Counter
from datetime import date, datetime
from pathlib import Path

GRAVITES = ("erreur", "alerte", "info")

# code : (gravité, constat, recommandation)
REGLES = {
    "ORCH-01": ("alerte", "Artefact utilisé par aucune task",
                "Candidat à la suppression, après confirmation qu'il n'est lancé par aucun autre moyen."),
    "ORCH-02": ("info", "Artefact avec plus de 10 versions publiées",
                "Purger les anciennes versions pour alléger TMC et clarifier ce qui est en service."),
    "ORCH-03": ("alerte", "Task sans planification et dans aucun plan",
                "Candidate à la suppression, sauf lancement manuel voulu : dans ce cas, le documenter."),
    "ORCH-04": ("info", "Task planifiée seule, hors de tout plan",
                "Vérifier qu'elle ne dépend d'aucun autre traitement ; sinon, la placer dans un plan."),
    "ORCH-05": ("erreur", "Task planifiée seule et aussi lancée par un plan",
                "Risque de double lancement : retirer sa planification propre ou la sortir du plan."),
    "ORCH-06": ("alerte", "Task ou plan en pause",
                "Réactiver si le traitement est toujours utile, sinon supprimer."),
    "ORCH-07": ("info", "Plan sans planification",
                "Vérifier s'il est lancé à la main ; sinon, candidat à la suppression."),
    "ORCH-08": ("alerte", "Artefact sans lien avec Git (projet, branche, commit)",
                "Republier depuis le Studio relié à Git, sinon le code source déployé n'est pas retrouvable."),
    "ORCH-09": ("info", "Artefact non republié depuis plus de 2 ans",
                "Confirmer qu'il sert encore (indice faible : un job stable n'a pas besoin d'être republié)."),
    "ORCH-10": ("alerte", "Task dans un workspace personnel",
                "Déplacer dans un workspace partagé : un traitement ne doit pas dépendre d'un compte personnel."),
    "ORCH-11": ("info", "Nom de task en double dans un même environnement",
                "Renommer pour lever l'ambiguïté (exploitation, recherche, documentation)."),
}


def _planifie(x):
    """Vrai si la task ou le plan a sa propre planification (ni manuelle, ni absente)."""
    return ((x.get("declencheur_brut") or {}).get("type") or "MANUAL").upper() != "MANUAL"


def _constat(code, objet, x, detail=""):
    gravite, titre, reco = REGLES[code]
    return {"regle": code, "gravite": gravite, "constat": titre, "recommandation": reco,
            "type": objet, "nom": x.get("nom"), "id": x.get("id"),
            "environnement": x.get("environnement"), "workspace": x.get("workspace"), "detail": detail}


def auditer(modele, aujourd_hui=None):
    """Renvoie la liste des constats, triés par gravité puis par règle."""
    aujourd_hui = aujourd_hui or date.today()
    arts, tasks, plans = modele.get("artefacts", []), modele.get("tasks", []), modele.get("plans", [])
    utilises = {t.get("artefact_id") for t in tasks}
    # Une task cite ses plans par leur clé stable (anciennes collectes : par leur nom).
    nom_plan = {p.get("cle"): p.get("nom") for p in plans}
    c = []

    for a in arts:
        if a["id"] not in utilises:
            c.append(_constat("ORCH-01", "artefact", a, f"dernière version {a.get('derniere_version')}"))
        if len(a.get("versions") or []) > 10:
            c.append(_constat("ORCH-02", "artefact", a, f"{len(a['versions'])} versions"))
        if not a.get("projet"):
            c.append(_constat("ORCH-08", "artefact", a))
        publie = (a.get("publie_le") or "")[:10]
        if publie and (aujourd_hui - datetime.strptime(publie, "%Y-%m-%d").date()).days > 730:
            c.append(_constat("ORCH-09", "artefact", a, f"publié le {publie}"))

    for t in tasks:
        if not t.get("plans"):
            if _planifie(t):
                c.append(_constat("ORCH-04", "task", t, t.get("declencheur") or ""))
            else:
                c.append(_constat("ORCH-03", "task", t, t.get("declencheur") or ""))
        elif _planifie(t):
            c.append(_constat("ORCH-05", "task", t, f"{t.get('declencheur')} ; plans : {', '.join(nom_plan.get(x, x) for x in t['plans'])}"))
        if t.get("en_pause"):
            c.append(_constat("ORCH-06", "task", t))
        if (t.get("workspace") or "").lower() == "personal":
            c.append(_constat("ORCH-10", "task", t))

    for p in plans:
        if p.get("en_pause"):
            c.append(_constat("ORCH-06", "plan", p))
        if not _planifie(p):
            c.append(_constat("ORCH-07", "plan", p))

    doublons = Counter((t.get("environnement"), t.get("nom")) for t in tasks)
    for t in tasks:
        n = doublons[(t.get("environnement"), t.get("nom"))]
        if n > 1:
            c.append(_constat("ORCH-11", "task", t, f"{n} tasks portent ce nom"))

    c.sort(key=lambda x: (GRAVITES.index(x["gravite"]), x["regle"], x["environnement"] or "", x["nom"] or ""))
    return c


def rapport(modele, constats, limite=50):
    """Rapport lisible en Markdown : synthèse, puis le détail règle par règle."""
    s = modele.get("source", {})
    par_gravite = Counter(x["gravite"] for x in constats)
    par_regle = Counter(x["regle"] for x in constats)
    l = [f"# Audit de l'orchestration {s.get('plateforme', '')}", "",
         f"Collecte du {s.get('lu_le', '?')}. Lecture seule. "
         f"{len(modele.get('artefacts', []))} artefacts, {len(modele.get('tasks', []))} tasks, "
         f"{len(modele.get('plans', []))} plans.", "",
         "Les éléments signalés sont des **candidats** : TMC ne dit pas si un traitement est lancé "
         "par un autre moyen (appel d'API, lancement manuel). À confirmer avec l'exploitation.", "",
         "## Synthèse", "",
         f"{par_gravite['erreur']} erreur(s), {par_gravite['alerte']} alerte(s), {par_gravite['info']} info(s).", "",
         "| Règle | Gravité | Constat | Nombre |", "|---|---|---|---|"]
    for code, (gravite, titre, _) in REGLES.items():
        if par_regle[code]:
            l.append(f"| {code} | {gravite} | {titre} | {par_regle[code]} |")
    l.append("")
    for code, (gravite, titre, reco) in REGLES.items():
        lot = [x for x in constats if x["regle"] == code]
        if not lot:
            continue
        l += [f"## {code} · {titre} ({len(lot)})", "", f"Gravité : {gravite}. **Recommandation** : {reco}", "",
              "| Environnement | Workspace | Nom | Détail |", "|---|---|---|---|"]
        for x in lot[:limite]:
            l.append(f"| {x['environnement'] or '?'} | {x['workspace'] or '?'} | {x['nom']} | {x['detail']} |")
        if len(lot) > limite:
            l.append(f"| … | | {len(lot) - limite} autre(s), voir audit.json | |")
        l.append("")
    return "\n".join(l)


def ecrire(dossier):
    """Lit orchestration.json dans le dossier et y écrit audit.json et audit.md."""
    dossier = Path(dossier)
    modele = json.loads((dossier / "orchestration.json").read_text(encoding="utf-8"))
    constats = auditer(modele)
    (dossier / "audit.json").write_text(json.dumps(constats, ensure_ascii=False, indent=2), encoding="utf-8")
    (dossier / "audit.md").write_text(rapport(modele, constats), encoding="utf-8")
    return constats


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit("Utilisation : python audit_tmc.py exports/tmc/<date>")
    resultat = ecrire(sys.argv[1])
    print(f"{len(resultat)} constat(s). Rapport : {Path(sys.argv[1]) / 'audit.md'}")
