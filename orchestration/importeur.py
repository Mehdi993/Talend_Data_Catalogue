"""Import d'un dossier de collecte (orchestration.json + audit.json) dans la base du catalogue.

Python déterministe, lecture seule côté client : on lit des fichiers déjà collectés.
Les liens task → plan sont reconstruits à partir des étapes des plans : l'import fonctionne
donc aussi avec les collectes où la task citait ses plans par leur nom.
Réimporter le même dossier remplace la collecte correspondante.
"""

import json
from pathlib import Path

from django.db import transaction

from .models import Artefact, Collecte, Constat, Environnement, Etape, EtapeTask, Plan, Task


def _t(v):
    """Texte vide plutôt que None (champs CharField)."""
    return "" if v is None else str(v)


def _type_declencheur(brut):
    return _t((brut or {}).get("type")).upper() if isinstance(brut, dict) else ""


@transaction.atomic
def importer(dossier):
    dossier = Path(dossier)
    fichier = dossier / "orchestration.json"
    if not fichier.exists():
        raise FileNotFoundError(f"Fichier introuvable : {fichier}")
    m = json.loads(fichier.read_text(encoding="utf-8"))
    src = m.get("source") or {}
    plat = _t(src.get("plateforme") or "TMC")
    pfx = plat.lower()

    Collecte.objects.filter(dossier=str(dossier)).delete()
    c = Collecte.objects.create(dossier=str(dossier), plateforme=plat, region=_t(src.get("region")),
                                lu_le=_t(src.get("lu_le")))

    Environnement.objects.bulk_create(
        Environnement(collecte=c, ext_id=_t(e.get("id")), nom=_t(e.get("nom")), defaut=bool(e.get("defaut")))
        for e in m.get("environnements", []))

    arts = {}
    for a in m.get("artefacts", []):
        env = _t(a.get("environnement"))
        arts[a["id"]] = Artefact.objects.create(
            collecte=c, ext_id=a["id"], cle=a.get("cle") or f"orch:{pfx}:{env}:artefact:{a['id']}",
            nom=_t(a.get("nom")), type=_t(a.get("type")), environnement=env, workspace=_t(a.get("workspace")),
            versions=a.get("versions") or [], derniere_version=_t(a.get("derniere_version")),
            publie_le=_t(a.get("publie_le")), publie_par=_t(a.get("publie_par")), projet=_t(a.get("projet")),
            branche=_t(a.get("branche")), commit=_t(a.get("commit")), commit_auteur=_t(a.get("commit_auteur")),
            commit_date=_t(a.get("commit_date")), job_cle=_t(a.get("job")))

    tasks = {}
    for t in m.get("tasks", []):
        env = _t(t.get("environnement"))
        art = arts.get(t.get("artefact_id"))
        tasks[t["id"]] = Task.objects.create(
            collecte=c, ext_id=t["id"], cle=t.get("cle") or f"orch:{pfx}:{env}:task:{t['id']}",
            nom=_t(t.get("nom")), environnement=env, workspace=_t(t.get("workspace")), artefact=art,
            artefact_nom=_t(t.get("artefact")), version=_t(t.get("version")),
            derniere_version=_t(t.get("derniere_version")), en_retard=bool(t.get("en_retard")),
            projet=_t(t.get("projet") or (art.projet if art else "")), moteur=_t(t.get("moteur")),
            declencheur=_t(t.get("declencheur")), declencheur_type=_type_declencheur(t.get("declencheur_brut")),
            en_pause=bool(t.get("en_pause")))

    for p in m.get("plans", []):
        env = _t(p.get("environnement"))
        plan = Plan.objects.create(
            collecte=c, ext_id=p["id"], cle=p.get("cle") or f"orch:{pfx}:{env}:plan:{p['id']}",
            nom=_t(p.get("nom")), environnement=env, workspace=_t(p.get("workspace")),
            description=_t(p.get("description")), declencheur=_t(p.get("declencheur")),
            declencheur_type=_type_declencheur(p.get("declencheur_brut")), en_pause=bool(p.get("en_pause")))
        for e in p.get("etapes", []):
            etape = Etape.objects.create(plan=plan, ordre=e.get("ordre") or 0, nom=_t(e.get("nom")),
                                         mode=_t(e.get("mode")), condition=_t(e.get("condition")),
                                         en_cas_echec=[_t(x) for x in e.get("en_cas_echec") or []])
            EtapeTask.objects.bulk_create(
                EtapeTask(etape=etape, ordre=i, task=tasks.get(x.get("id")), task_nom=_t(x.get("nom")),
                          artefact_nom=_t(x.get("artefact")), version=_t(x.get("version")))
                for i, x in enumerate(e.get("tasks") or [], 1))

    audit = dossier / "audit.json"
    if audit.exists():
        Constat.objects.bulk_create(
            Constat(collecte=c, regle=_t(x.get("regle")), gravite=_t(x.get("gravite")),
                    constat=_t(x.get("constat")), recommandation=_t(x.get("recommandation")),
                    type=_t(x.get("type")), nom=_t(x.get("nom")), ext_id=_t(x.get("id")),
                    objet_cle=f"orch:{pfx}:{_t(x.get('environnement'))}:{_t(x.get('type'))}:{_t(x.get('id'))}",
                    environnement=_t(x.get("environnement")), workspace=_t(x.get("workspace")),
                    detail=_t(x.get("detail")))
            for x in json.loads(audit.read_text(encoding="utf-8")))

    # Phase C : relier les artefacts aux jobs de la dernière lecture Git importée, s'il y en a une.
    from jobs.importeur import relier
    relier(c)
    return c
