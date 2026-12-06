"""Import d'un dossier de collecte (orchestration.json + audit.json) dans la base du catalogue.

Python déterministe, lecture seule côté client : on lit des fichiers déjà collectés.
Les liens task → plan sont reconstruits à partir des étapes des plans : l'import fonctionne
donc aussi avec les collectes où la task citait ses plans par leur nom.
Réimporter le même dossier remplace la collecte correspondante.
"""

import json
from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

from django.conf import settings
from django.db import transaction

from .models import Artefact, Collecte, Constat, Environnement, Etape, EtapeTask, Plan, Task


def _t(v):
    """Texte vide plutôt que None (champs CharField)."""
    return "" if v is None else str(v)


def _type_declencheur(brut):
    return _t((brut or {}).get("type")).upper() if isinstance(brut, dict) else ""


def _date(v):
    """Date d'une exécution prévue : texte ISO 8601 ou nombre de millisecondes depuis 1970 (UTC)."""
    if isinstance(v, (int, float)):
        return datetime.fromtimestamp(v / 1000, tz=timezone.utc)
    if isinstance(v, str) and v:
        try:
            d = datetime.fromisoformat(v.replace("Z", "+00:00"))
        except ValueError:
            return None
        return d if d.tzinfo else d.replace(tzinfo=timezone.utc)
    return None


def horaires(dates, fuseau=None):
    """Heures de lancement (journée type) à partir des dates prévues : on garde l'heure et le jour, pas la date.

    Renvoie [{"heure": "08:00", "jours": [0, 1, 2, 3, 4]}] trié par heure (0 = lundi), dans le fuseau du catalogue.
    """
    tz = ZoneInfo(fuseau or settings.TIME_ZONE)
    par_heure = {}
    for v in dates:
        d = _date(v)
        if d:
            d = d.astimezone(tz)
            par_heure.setdefault(d.strftime("%H:%M"), set()).add(d.weekday())
    return [{"heure": h, "jours": sorted(j)} for h, j in sorted(par_heure.items())]


def _valeurs_des_parametres(dossier):
    """Collecte d'avant le 06/12/2026 : orchestration.json n'a que les noms des paramètres des tasks ; leurs
    valeurs (secrets masqués) sont dans brut.json, à côté."""
    from collecteurs.tmc import masquer_parametres
    f = Path(dossier) / "brut.json"
    if not f.exists():
        return {}
    brut = json.loads(f.read_text(encoding="utf-8"))
    res = {}
    for t in brut.get("tasks", []):
        d, l = t.get("detail") or {}, t.get("liste") or {}
        tid = l.get("executable") or l.get("id") or d.get("executable") or d.get("id")
        if tid and isinstance(d.get("parameters"), dict):
            res[tid] = masquer_parametres(d["parameters"])
    return res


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
    valeurs = _valeurs_des_parametres(dossier)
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
            en_pause=bool(t.get("en_pause")), horaires=t.get("horaires") or [],
            parametres=t["parametres"] if isinstance(t.get("parametres"), dict) else valeurs.get(t["id"], {}))

    dates_par_plan = {}
    for x in m.get("prochaines_executions") or []:
        if x.get("type") == "plan":
            dates_par_plan.setdefault(x.get("id"), []).append(x.get("date"))

    for p in m.get("plans", []):
        env = _t(p.get("environnement"))
        plan = Plan.objects.create(
            collecte=c, ext_id=p["id"], cle=p.get("cle") or f"orch:{pfx}:{env}:plan:{p['id']}",
            nom=_t(p.get("nom")), environnement=env, workspace=_t(p.get("workspace")),
            description=_t(p.get("description")), declencheur=_t(p.get("declencheur")),
            declencheur_type=_type_declencheur(p.get("declencheur_brut")), en_pause=bool(p.get("en_pause")),
            # Heures données par le collecteur (planifications TMC), sinon déduites des exécutions prévues.
            horaires=p.get("horaires") or horaires(dates_par_plan.get(p["id"], [])))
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
