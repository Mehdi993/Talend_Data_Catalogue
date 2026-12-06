"""Collecteur TMC (Talend Management Console), en lecture seule.

Il lit par l'API Orchestration de TMC :
- les environnements, les workspaces et les projets ;
- les artefacts publiés, avec le projet Studio, la branche et le commit Git d'origine ;
- les tasks : artefact et version utilisés, moteur, déclencheur ;
- les plans : étapes, tasks en parallèle, gestion des échecs, déclencheur ;
- les prochaines exécutions prévues.

Règles du produit appliquées ici :
- lecture seule : le client HTTP refuse toute méthode autre que GET ;
- aucun secret dans le code : le jeton est lu dans la variable d'environnement TMC_TOKEN ;
- les valeurs des paramètres qui ressemblent à des secrets sont masquées avant l'écriture.

Aucune bibliothèque externe : uniquement la bibliothèque standard de Python.
Le proxy de l'entreprise est pris en compte s'il est défini dans HTTPS_PROXY.
"""

from __future__ import annotations

import json
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone

REGIONS = {
    "eu": "https://api.eu.cloud.talend.com",
    "us": "https://api.us.cloud.talend.com",
    "us-west": "https://api.us-west.cloud.talend.com",
    "ap": "https://api.ap.cloud.talend.com",
    "au": "https://api.au.cloud.talend.com",
}

MOTIF_SECRET = re.compile(r"pass|pwd|secret|token|cle|key|credential", re.IGNORECASE)


class ErreurTMC(Exception):
    """Erreur renvoyée par l'API TMC, avec un message en français."""


class ClientTMC:
    """Client HTTP minimal pour l'API TMC. Il ne fait que des GET."""

    def __init__(self, jeton: str, base_url: str, ouvrir=None, pause=time.sleep, journal=print):
        if not jeton:
            raise ErreurTMC("Jeton absent : définissez la variable d'environnement TMC_TOKEN.")
        self.jeton = jeton
        self.base_url = base_url.rstrip("/")
        self._ouvrir = ouvrir or urllib.request.urlopen
        self._pause = pause
        self.journal = journal
        self.nb_appels = 0

    def get(self, chemin: str, params: dict | None = None, tolerer=()):
        """GET avec reprise sur limite de débit (429) et erreurs serveur passagères.

        `tolerer` : codes HTTP renvoyant None au lieu d'une erreur (ex. 403 si le compte
        n'a pas le droit de lire les projets).
        """
        url = self.base_url + chemin
        if params:
            propres = {k: v for k, v in params.items() if v is not None}
            url += "?" + urllib.parse.urlencode(propres, doseq=True)
        requete = urllib.request.Request(url, method="GET", headers={
            "Authorization": "Bearer " + self.jeton,
            "Accept": "application/json",
            "User-Agent": "catalogue-talend/0.1 (lecture seule)",
        })
        if requete.get_method() != "GET":  # garde-fou : jamais d'écriture dans TMC
            raise ErreurTMC("Méthode interdite : le collecteur est en lecture seule.")
        for tentative in range(6):
            self.nb_appels += 1
            try:
                with self._ouvrir(requete, timeout=60) as reponse:
                    corps = reponse.read()
                    return json.loads(corps) if corps else None
            except urllib.error.HTTPError as e:
                if e.code in tolerer:
                    return None
                if e.code == 429 or e.code >= 500:
                    attente = _attente(e, tentative)
                    self.journal(f"  TMC répond {e.code}, nouvel essai dans {attente:.0f} s…")
                    self._pause(attente)
                    continue
                if e.code == 401:
                    raise ErreurTMC("401 : jeton refusé ou expiré. Vérifiez TMC_TOKEN et la région.") from None
                if e.code == 403:
                    raise ErreurTMC(f"403 : le compte n'a pas le droit de lire {chemin}.") from None
                raise ErreurTMC(f"{e.code} sur {chemin} : {_extrait(e)}") from None
            except urllib.error.URLError as e:
                if tentative < 2:
                    self._pause(5)
                    continue
                raise ErreurTMC(f"Impossible de joindre {self.base_url} : {e.reason}. "
                                "Vérifiez la région, la connexion et le proxy (HTTPS_PROXY).") from None
        raise ErreurTMC(f"TMC ne répond pas correctement sur {chemin} après plusieurs essais.")

    def pages(self, chemin: str, params: dict | None = None):
        """Parcourt une liste paginée (items, offset, limit, total)."""
        offset, elements = 0, []
        while True:
            p = dict(params or {}, offset=offset, limit=100)
            page = self.get(chemin, p) or {}
            lot = page.get("items", [])
            elements.extend(lot)
            total = page.get("total", len(elements))
            offset += len(lot)
            if not lot or offset >= total:
                return elements


def _attente(erreur, tentative):
    valeur = erreur.headers.get("Retry-After") if erreur.headers else None
    try:
        return max(1.0, float(valeur))
    except (TypeError, ValueError):
        return min(60.0, 2.0 ** (tentative + 1))


def _extrait(erreur):
    try:
        return erreur.read().decode("utf-8", "replace")[:300]
    except Exception:
        return ""


def masquer_parametres(parametres):
    """Garde le nom des paramètres ; masque la valeur de ceux qui ressemblent à des secrets."""
    if not isinstance(parametres, dict):
        return parametres
    return {k: ("***" if MOTIF_SECRET.search(k) else v) for k, v in parametres.items()}


def cle_version(v: str):
    """Trie '0.10.1' après '0.9' : comparaison numérique morceau par morceau."""
    return [int(x) if x.isdigit() else x for x in re.split(r"[.\-]", str(v))]


# ---------------------------------------------------------------------------
# Collecte brute : les réponses de l'API, sans transformation
# ---------------------------------------------------------------------------

def collecter(client: ClientTMC, environnements_voulus=None, jours_prochaines=7, avec_prochaines=True):
    """Lit tout ce qui est utile dans TMC. Renvoie un dictionnaire de réponses brutes."""
    j = client.journal
    brut = {"lu_le": datetime.now(timezone.utc).isoformat(timespec="seconds")}

    j("Environnements…")
    envs = (client.get("/orchestration/environments") or [])
    envs = envs.get("details", envs) if isinstance(envs, dict) else envs
    if environnements_voulus:
        voulus = {e.lower() for e in environnements_voulus}
        envs = [e for e in envs if e.get("name", "").lower() in voulus or e.get("id") in environnements_voulus]
    brut["environnements"] = envs

    j("Workspaces…")
    wss = client.get("/orchestration/workspaces") or []
    wss = wss.get("details", wss) if isinstance(wss, dict) else wss
    ids_env = {e["id"] for e in envs}
    brut["workspaces"] = [w for w in wss if _env_du_workspace(w) in ids_env]

    j("Projets Studio…")
    brut["projets"] = client.pages("/orchestration/projects") if _projets_lisibles(client) else []

    brut["artefacts"], brut["versions_artefacts"] = [], {}
    brut["tasks"], brut["plans"] = [], []
    for env in envs:
        nom = env.get("name", env["id"])
        j(f"Environnement {nom} : artefacts…")
        arts = client.pages("/orchestration/artifacts", {"environmentId": env["id"]})
        brut["artefacts"].extend(arts)
        for a in arts:
            versions = sorted(a.get("versions") or [], key=cle_version)
            if versions:
                derniere = versions[-1]
                detail = client.get(f"/orchestration/artifacts/{a['id']}/versions/{derniere}", tolerer=(404,))
                brut["versions_artefacts"][a["id"]] = detail

        j(f"Environnement {nom} : tasks…")
        for t in client.pages("/orchestration/executables/tasks", {"environmentId": env["id"]}):
            tid = t.get("executable") or t.get("id")
            detail = client.get(f"/orchestration/executables/tasks/{tid}", tolerer=(404,)) or {}
            config = client.get(f"/orchestration/executables/tasks/{tid}/run-config", tolerer=(404,)) or {}
            detail["parameters"] = masquer_parametres(detail.get("parameters"))
            brut["tasks"].append({"liste": t, "detail": detail, "run_config": config})

        j(f"Environnement {nom} : plans…")
        for p in client.pages("/orchestration/executables/plans", {"environmentId": env["id"]}):
            pid = p.get("executable") or p.get("id")
            detail = client.get(f"/orchestration/executables/plans/{pid}", tolerer=(404,)) or {}
            config = client.get(f"/orchestration/executables/plans/{pid}/run-config", tolerer=(404,)) or {}
            brut["plans"].append({"liste": p, "detail": detail, "run_config": config})

        # Détail des planifications (heures, jours). Indispensable pour les déclencheurs « MULTIPLE » :
        # leur run-config ne donne pas les heures. Une seule liste paginée par environnement.
        j(f"Environnement {nom} : planifications…")
        try:
            brut.setdefault("planifications", []).extend(
                client.pages("/orchestration/schedules", {"environmentId": env["id"]}))
        except ErreurTMC as e:
            j(f"  Planifications non lues ({e}).")

    brut["prochaines"] = []
    if avec_prochaines:
        j(f"Prochaines exécutions sur {jours_prochaines} jours…")
        debut = datetime.now(timezone.utc) + timedelta(minutes=1)  # TMC refuse une période qui commence dans le passé
        de, a = int(debut.timestamp() * 1000), int((debut + timedelta(days=jours_prochaines)).timestamp() * 1000)
        for genre, liste in (("task", brut["tasks"]), ("plan", brut["plans"])):
            for x in liste:
                if not (x["run_config"] or {}).get("trigger"):
                    continue
                xid = x["liste"].get("executable") or x["liste"].get("id")
                rep = client.get(f"/orchestration/executables/{genre}s/{xid}/run-config/events",
                                 {"from": de, "to": a}, tolerer=(400, 404)) or {}
                evts = rep.get("items", rep.get("details", [])) if isinstance(rep, dict) else rep
                for e in evts or []:
                    brut["prochaines"].append({"type": genre, "id": xid, "evenement": e})
    j(f"Lecture terminée : {client.nb_appels} appels à l'API, aucune écriture.")
    return brut


def _env_du_workspace(w):
    return (w.get("environment") or {}).get("id") or w.get("environmentId")


def _projets_lisibles(client):
    return client.get("/orchestration/projects", {"limit": 1}, tolerer=(401, 403, 404)) is not None


# ---------------------------------------------------------------------------
# Modèle commun : la même forme que le futur collecteur TAC
# ---------------------------------------------------------------------------

JOURS = {"MONDAY": "lun.", "TUESDAY": "mar.", "WEDNESDAY": "mer.", "THURSDAY": "jeu.",
         "FRIDAY": "ven.", "SATURDAY": "sam.", "SUNDAY": "dim."}


def decrire_declencheur(t):
    """Traduit un déclencheur TMC en une phrase en français."""
    if not t:
        return "Aucun déclencheur"
    typ = (t.get("type") or "").upper()
    if t.get("webhook"):
        return "Webhook : à l'appel d'une URL"
    heures = _heures(t.get("atTimes") or {}, t.get("startTime"))
    fuseau = f" ({t['timeZone']})" if t.get("timeZone") else ""
    n = t.get("interval") or 1
    if typ == "ONCE":
        return f"Une fois, le {t.get('startDate', '?')}{heures}{fuseau}"
    if typ == "DAILY":
        return ("Tous les jours" if n == 1 else f"Tous les {n} jours") + heures + fuseau
    if typ == "WEEKLY":
        jours = ", ".join(JOURS.get(d, d) for d in (t.get("atDays") or {}).get("days") or [])
        debut = "Chaque semaine" if n == 1 else f"Toutes les {n} semaines"
        return debut + (f", {jours}" if jours else "") + heures + fuseau
    if typ == "MONTHLY":
        jour = (t.get("atDays") or {}).get("day")
        return (f"Le {jour} de chaque mois" if jour else "Chaque mois") + heures + fuseau
    if typ == "MANUAL":
        return "Manuel (aucune planification)"
    if typ == "MULTIPLE":
        return "Planification multiple" + heures + fuseau
    if typ == "CRON":
        return f"CRON {t.get('cronExpression', '?')}{fuseau}"
    return typ.capitalize() or "Déclencheur inconnu"


def _heures(at, depart):
    typ = (at.get("type") or "").upper()
    if typ == "AT_SPECIFIC_TIMES" and at.get("times"):
        return " à " + ", ".join(at["times"])
    if typ == "AT_TIME" and at.get("time"):
        return " à " + at["time"]
    if typ == "AT_INTERVALS":
        pas = at.get("interval")
        return f", toutes les {pas} min de {at.get('startTime', '?')} à {at.get('endTime', '?')}"
    return f" à {depart}" if depart else ""


NUMERO_JOUR = {"MONDAY": 0, "TUESDAY": 1, "WEDNESDAY": 2, "THURSDAY": 3, "FRIDAY": 4, "SATURDAY": 5, "SUNDAY": 6}
JOURS_LONGS = ["le lundi", "le mardi", "le mercredi", "le jeudi", "le vendredi", "le samedi", "le dimanche"]


def horaires_de(declencheurs):
    """Heures de lancement d'une journée type, à partir des déclencheurs TMC.

    Renvoie [{"heure": "09:15", "jours": [0..6], "frequence": "tous les jours", "fuseau": "Europe/Paris"}].
    Les jours vont de 0 (lundi) à 6 ; vide pour un rythme mensuel ou ponctuel. CRON et webhook : non traduits.
    """
    resultat = []
    for t in declencheurs or []:
        typ = (t.get("type") or "").upper()
        at = t.get("atTimes") or {}
        n = t.get("interval") or 1
        if (at.get("type") or "").upper() == "AT_INTERVALS":
            heures = _heures_par_intervalle(at)
        else:
            heures = at.get("times") or ([at["time"]] if at.get("time") else []) or ([t["startTime"]] if t.get("startTime") else [])
        if typ == "DAILY":
            jours, frequence = list(range(7)), "tous les jours" if n == 1 else f"tous les {n} jours"
        elif typ == "WEEKLY":
            jours = sorted(NUMERO_JOUR[d] for d in (t.get("atDays") or {}).get("days") or [] if d in NUMERO_JOUR)
            frequence = ", ".join(JOURS_LONGS[x] for x in jours) or "chaque semaine"
            if n > 1:
                frequence += f", toutes les {n} semaines"
        elif typ == "MONTHLY":
            jour = (t.get("atDays") or {}).get("day")
            jours, frequence = [], f"le {jour} de chaque mois" if jour else "chaque mois"
        elif typ == "ONCE":
            jours, frequence = [], f"une fois, le {t.get('startDate', '?')}"
        else:
            continue
        for h in heures:
            resultat.append({"heure": h[:5], "jours": jours, "frequence": frequence, "fuseau": t.get("timeZone")})
    return sorted(resultat, key=lambda x: x["heure"])


def _heures_par_intervalle(at):
    """« Toutes les N minutes de HH:MM à HH:MM » : la liste des heures (24 h au plus)."""
    try:
        h0, m0 = map(int, at.get("startTime", "00:00")[:5].split(":"))
        h1, m1 = map(int, at.get("endTime", "23:59")[:5].split(":"))
        pas = int(at.get("interval") or 60)
    except ValueError:
        return []
    debut, fin, heures = h0 * 60 + m0, h1 * 60 + m1, []
    while debut <= fin and pas > 0 and len(heures) < 24 * 60:
        heures.append(f"{debut // 60:02d}:{debut % 60:02d}")
        debut += pas
    return heures


def vers_modele(brut, region="eu"):
    """Transforme les réponses brutes en modèle commun d'orchestration."""
    envs = {e["id"]: e for e in brut.get("environnements", [])}
    wss = {w["id"]: w for w in brut.get("workspaces", [])}
    nom_env = lambda i: (envs.get(i) or {}).get("name", i)
    nom_ws = lambda i: (wss.get(i) or {}).get("name", i)

    artefacts = []
    for a in brut.get("artefacts", []):
        v = brut.get("versions_artefacts", {}).get(a["id"]) or {}
        # Le vrai TMC renvoie « repository » ; la documentation parle de « repositorySources ».
        src = v.get("repository") or v.get("repositorySources") or {}
        if isinstance(src, list):
            src = src[0] if src else {}
        commit = src.get("commit") or {}
        ws = a.get("workspace") or {}
        env_id = (ws.get("environment") or {}).get("id") or _env_du_workspace(wss.get(ws.get("id"), {}))
        versions = sorted(a.get("versions") or [], key=cle_version)
        artefacts.append({
            "cle": f"orch:tmc:{nom_env(env_id)}:artefact:{a['id']}",
            "id": a["id"], "nom": a.get("name"), "type": a.get("type"),
            "environnement": nom_env(env_id), "workspace": ws.get("name") or nom_ws(ws.get("id")),
            "versions": versions, "derniere_version": versions[-1] if versions else None,
            "publie_le": v.get("createDate"), "publie_par": v.get("publisher"),
            "projet": src.get("project"), "branche": src.get("branch"),
            "commit": commit.get("id"), "commit_auteur": commit.get("author"), "commit_date": commit.get("date"),
            "parametres": sorted((v.get("parameters") or {}).keys()) if isinstance(v.get("parameters"), dict) else [],
            # Lien vers le job dans Git, clé job:<projet>:<dossier>/<nom> : rempli en phase C.
            "job": None,
        })
    par_artefact = {a["id"]: a for a in artefacts}
    # Planifications détaillées (/orchestration/schedules), par task ou plan.
    planif = {x.get("executableId"): x.get("triggers") or [] for x in brut.get("planifications", [])}

    def declencheurs(xid, trigger):
        """Déclencheurs réels : le détail des planifications s'il existe, sinon celui du run-config."""
        return planif.get(xid) or ([trigger] if trigger and (trigger.get("type") or "").upper() != "MULTIPLE" else [])

    def phrase(xid, trigger):
        detail = planif.get(xid)
        if detail and (trigger or {}).get("type", "").upper() == "MULTIPLE":
            return " ; ".join(decrire_declencheur(t) for t in detail)
        return decrire_declencheur(trigger)

    tasks, nom_task = [], {}
    for x in brut.get("tasks", []):
        l, d, c = x["liste"], x["detail"] or {}, x["run_config"] or {}
        tid = l.get("executable") or l.get("id")
        ws = l.get("workspace") or d.get("workspace") or {}
        env = nom_env((ws.get("environment") or {}).get("id"))
        base = d.get("artifact") or d.get("artifactBase") or {}  # « artifact » dans le vrai TMC
        art = par_artefact.get(base.get("id") or l.get("artifactId"), {})
        version = base.get("version")
        nom_task[tid] = l.get("name")
        tasks.append({
            "cle": f"orch:tmc:{env}:task:{tid}", "id": tid, "nom": l.get("name"),
            "environnement": env, "workspace": ws.get("name"),
            "artefact": art.get("nom") or base.get("name"), "artefact_id": base.get("id") or l.get("artifactId"),
            "artefact_cle": art.get("cle"),
            "version": version, "derniere_version": art.get("derniere_version"),
            "en_retard": bool(version and art.get("derniere_version")
                              and cle_version(version) < cle_version(art["derniere_version"])),
            "projet": art.get("projet"),
            "moteur": (c.get("runtime") or l.get("runtime") or {}).get("type"),
            "declencheur": phrase(tid, c.get("trigger")), "declencheur_brut": c.get("trigger"),
            "planifications": planif.get(tid, []), "horaires": horaires_de(declencheurs(tid, c.get("trigger"))),
            # Valeurs données par la task aux variables de contexte (secrets déjà masqués dans brut).
            "tags": d.get("tags") or [], "parametres": masquer_parametres(dict(sorted((d.get("parameters") or {}).items()))),
            "en_pause": bool((l.get("taskPauseDetails") or {}).get("pause")),
            "plans": [],
        })
    par_task = {t["id"]: t for t in tasks}

    plans = []
    for x in brut.get("plans", []):
        l, d, c = x["liste"], x["detail"] or {}, x["run_config"] or {}
        pid = l.get("executable") or l.get("id")
        ws = l.get("workspace") or d.get("workspace") or {}
        env = nom_env((ws.get("environment") or {}).get("id"))
        etapes = _etapes(d.get("chart"), nom_task)
        for e in etapes:
            for t in e["tasks"]:
                if t["id"] in par_task:
                    par_task[t["id"]]["plans"].append(f"orch:tmc:{env}:plan:{pid}")
        plans.append({
            "cle": f"orch:tmc:{env}:plan:{pid}", "id": pid, "nom": l.get("name"),
            "environnement": env, "workspace": ws.get("name"), "description": d.get("description"),
            "declencheur": phrase(pid, c.get("trigger")), "declencheur_brut": c.get("trigger"),
            "planifications": planif.get(pid, []), "horaires": horaires_de(declencheurs(pid, c.get("trigger"))),
            "en_pause": bool((l.get("planPauseDetails") or {}).get("pause")),
            "etapes": etapes,
        })

    prochaines = []
    for p in brut.get("prochaines", []):
        e = p["evenement"]
        date = e.get("datetime") or e.get("date") or e.get("time") if isinstance(e, dict) else e
        nom = (par_task.get(p["id"]) or {}).get("nom") or next((x["nom"] for x in plans if x["id"] == p["id"]), p["id"])
        prochaines.append({"type": p["type"], "id": p["id"], "nom": nom, "date": date})
    prochaines.sort(key=lambda x: str(x["date"]))

    return {
        "source": {"plateforme": "TMC", "region": region, "lu_le": brut.get("lu_le"), "lecture_seule": True},
        "environnements": [{"id": e["id"], "nom": e.get("name"), "defaut": e.get("default", False)} for e in envs.values()],
        "workspaces": [{"id": w["id"], "nom": w.get("name"), "type": w.get("type"), "proprietaire": w.get("owner"),
                        "environnement": nom_env(_env_du_workspace(w))} for w in wss.values()],
        "projets": [{"id": p.get("id"), "nom": p.get("name"), "label_technique": p.get("technicalLabel"),
                     "type": p.get("projectType"), "depot": p.get("url")} for p in brut.get("projets", [])],
        "artefacts": artefacts, "tasks": tasks, "plans": plans, "prochaines_executions": prochaines,
    }


def _art(flow):
    """Artefact d'une étape de plan : « artifact » dans le vrai TMC, « artifactBase » dans la documentation."""
    return flow.get("artifact") or flow.get("artifactBase") or {}


def _etapes(chart, nom_task):
    """Déplie la chaîne d'étapes d'un plan (chaque étape contient la suivante)."""
    etapes, etape, ordre, vues = [], chart, 1, set()
    while etape and id(etape) not in vues:
        vues.add(id(etape))
        flows = etape.get("flows") or []
        exc = etape.get("stepOnException") or {}
        echec = etape.get("handlerOnFailure") or {}
        etapes.append({
            "ordre": ordre, "nom": etape.get("name") or f"Étape {ordre}",
            "mode": "parallèle" if len(flows) > 1 else "seule",
            "condition": etape.get("condition") or etape.get("successfulStepCondition"),
            "tasks": [{"id": f.get("id"), "nom": f.get("name") or nom_task.get(f.get("id")),
                       "artefact": _art(f).get("name"), "version": _art(f).get("version")} for f in flows],
            "en_cas_echec": [f.get("name") or nom_task.get(f.get("id")) for f in exc.get("flows") or []]
                            + list(echec.get("taskIds") or []) + list(echec.get("planIds") or []),
        })
        etape, ordre = etape.get("nextStep"), ordre + 1
    return etapes


def resume(modele):
    """Résumé lisible en Markdown, pour vérifier la collecte avec l'expert Talend."""
    m, lignes = modele, []
    s = m["source"]
    lignes += [f"# Collecte TMC du {s['lu_le']}", "", f"Région {s['region']}, lecture seule.", ""]
    lignes += ["## Ce qui a été lu", "",
               f"- {len(m['environnements'])} environnement(s) : " + ", ".join(e["nom"] for e in m["environnements"]),
               f"- {len(m['workspaces'])} workspace(s)",
               f"- {len(m['projets'])} projet(s) Studio déclaré(s) dans TMC",
               f"- {len(m['artefacts'])} artefact(s), {len(m['tasks'])} task(s), {len(m['plans'])} plan(s)",
               f"- {len(m['prochaines_executions'])} exécution(s) prévue(s) sur la période", ""]
    projets = {}
    for a in m["artefacts"]:
        projets.setdefault(a["projet"] or "(projet inconnu)", []).append(a)
    lignes += ["## Artefacts par projet Studio", "", "| Projet | Artefacts | Workspaces |", "|---|---|---|"]
    for p, arts in sorted(projets.items()):
        lignes.append(f"| {p} | {len(arts)} | {', '.join(sorted({a['workspace'] or '?' for a in arts}))} |")
    sans = projets.get("(projet inconnu)", [])
    lignes += ["", f"Artefacts sans projet Studio connu : {len(sans)}"
               + (" (à rapprocher par le nom du job dans Git)." if sans else "."), ""]
    retard = [t for t in m["tasks"] if t["en_retard"]]
    orphelines = [t for t in m["tasks"] if not t["plans"] and t["declencheur"] == "Aucun déclencheur"]
    lignes += ["## Points à regarder", "",
               f"- Tasks sur une version d'artefact plus ancienne que la dernière publiée : {len(retard)}"]
    lignes += [f"  - {t['nom']} ({t['environnement']}) : {t['version']} au lieu de {t['derniere_version']}" for t in retard[:20]]
    lignes += [f"- Tasks sans déclencheur et dans aucun plan : {len(orphelines)}"]
    lignes += [f"  - {t['nom']} ({t['environnement']})" for t in orphelines[:20]]
    lignes += ["", "## Plans", ""]
    for p in m["plans"]:
        lignes.append(f"### {p['nom']} ({p['environnement']} · {p['workspace']})")
        lignes.append(f"{p['declencheur']}")
        for e in p["etapes"]:
            noms = ", ".join(f"{t['nom']} → {t['artefact'] or '?'} {t['version'] or ''}".strip() for t in e["tasks"])
            lignes.append(f"{e['ordre']}. {e['nom']} ({e['mode']}) : {noms}"
                          + (f" · en cas d'échec : {', '.join(map(str, e['en_cas_echec']))}" if e["en_cas_echec"] else ""))
        lignes.append("")
    return "\n".join(lignes)
