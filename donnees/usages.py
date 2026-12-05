"""Usages des tables par les jobs : rapprochement des tables citées (jobs.contenu) avec la dernière lecture de la base.

Calculé à l'affichage (quelques millisecondes), donc toujours à jour après un import Git ou un import de base.
"""

from collections import Counter

from collecteurs.base import sensible_a_la_casse
from collecteurs.contenu_job import decouper_nom
from collecteurs.nom_calcule import deplier
from collecteurs.ressources_job import AUTHENTIFICATION, cle_ressource
from collecteurs.rapprochement_tables import indexer, job_hors_perimetre, relier_table

from .models import LectureBase


class Usages:
    def __init__(self, lecture=None):
        self.lecture = lecture or LectureBase.derniere()
        self.ignores = self.lecture.schemas_ignores if self.lecture else []
        objets = (self.lecture.objets.filter(type__in=("TABLE", "VIEW")).values("cle", "schema", "nom")
                  if self.lecture else [])
        casse = sensible_a_la_casse({"database_collation": self.lecture.collation}) if self.lecture else False
        self.index = indexer(objets, casse)
        routines = (self.lecture.objets.filter(type__in=("PROCEDURE", "FUNCTION")).values("cle", "schema", "nom")
                    if self.lecture else [])
        self.index_routines = indexer(routines, casse)

    def info_objet(self, cle):
        """(lignes estimées, description) d'une table ou vue de la base, lus une fois pour toutes."""
        if not hasattr(self, "_infos"):
            self._infos = ({o["cle"]: (o["lignes"], o["description"], o["type"]) for o in
                            self.lecture.objets.filter(type__in=("TABLE", "VIEW")).values("cle", "lignes", "description", "type")}
                           if self.lecture else {})
        return self._infos.get(cle, (None, "", ""))

    def tables_decrites(self):
        """(tables décrites, tables en tout) dans la base importée ; les vues ne comptent pas."""
        self.info_objet("")
        tables = [d for _, d, t in self._infos.values() if t == "TABLE"]
        return sum(1 for d in tables if (d or "").strip()), len(tables)

    def tables_du_job(self, job):
        """Les tables citées par le job, chacune complétée de son rapprochement (statut, cle, confiance). Une table au
        nom calculé compte pour chacune de ses tables possibles (collecteurs/nom_calcule.py)."""
        return [{**t, "lien": relier_table(t, self.index, self.ignores)}
                for t in deplier((job.contenu or {}).get("tables", []))]

    def procedures_du_job(self, job):
        """Procédures appelées par le job (composants tXxxSP et EXEC des requêtes SQL), reliées à la base."""
        c = job.contenu or {}
        appels = [{"nom": p["nom"], "composant": p["composant"], "source": "composant"} for p in c.get("procedures", [])]
        appels += [{"nom": n, "composant": "", "source": "requête"} for n in c.get("procedures_sql", [])]
        for a in appels:
            dynamique = any(x in a["nom"] for x in ('"', "+", "context.", "globalMap"))
            schema, nom = ("", "") if dynamique else decouper_nom(a["nom"])
            a["lien"] = relier_table({"schema": schema, "table": nom,
                                      "confiance": "non résolu" if dynamique else "certain"}, self.index_routines)
        return appels

    def ressources_du_job(self, job):
        """Fichiers et API du job (collecteurs/ressources_job.py), chacun avec sa clé « fichier:… » ou « api:… »."""
        # Les appels d'authentification ne sont pas des données (filtrés aussi pour une lecture Git déjà faite).
        return [{**r, "cle": cle_ressource(r)} for r in (job.contenu or {}).get("ressources", [])
                if not (r["type"] == "api" and AUTHENTIFICATION.search(r["motif"]))]

    def flux_du_job(self, job):
        """Lineage par le flux du job : {(clé lue, clé écrite)} prouvés par les liens entre composants (ou par une
        même instruction SQL, ou un même tFileCopy), et les clés écrites sans rien de lu dans leur flux. Les clés sont
        des tables de la base, des fichiers ou des API. None si la lecture Git est antérieure au suivi des flux
        (on garde alors la règle « le job lit A et écrit B »)."""
        if not (job.contenu or {}).get("flux"):
            return None
        # (clé, mode, composant, entrée d'origine), tables reliées à la base, fichiers et API
        entrees = [(t["lien"]["cle"], t["mode"], t["composant"], t) for t in self.tables_du_job(job)
                   if t["lien"]["statut"] == "reliée"]
        entrees += [(r["cle"], r["mode"], r["composant"], r) for r in self.ressources_du_job(job)]
        lues = [e for e in entrees if e[1] == "lue"]
        paires, sans_source = set(), set()
        for cle, mode, composant, w in entrees:
            if mode != "écrite":
                continue
            amont = set(w.get("amont") or ())
            instruction = {tuple(x) for x in w.get("lues_instruction") or ()}
            sources = set()
            for c, _, comp, r in lues:
                if comp in amont:
                    sources.add(c)
                elif comp == composant and ("motif" in r and "motif" in w            # tFileCopy : source → copie
                                            or (r.get("schema", ""), r.get("table", "")) in instruction):
                    sources.add(c)
            paires |= {(a, cle) for a in sources if a != cle or "motif" not in w}
            # Écrite sans source : sauf TRUNCATE, DELETE, DROP… qui ne transportent pas de données.
            if not sources and (w.get("action") or "").upper() not in ("TRUNCATE", "DELETE", "DROP", "CREATE"):
                sans_source.add(cle)
        return {"paires": paires, "sans_source": sans_source}

    def masque(self, job):
        return bool(self.lecture) and job_hors_perimetre([t["lien"]["statut"] for t in self.tables_du_job(job)])


def bilan_usages():
    from jobs.models import LectureGit
    lec = LectureGit.derniere()
    if not lec:
        return None
    u = Usages()
    statuts, masques = Counter(), 0
    for j in lec.jobs.defer("detail"):
        tables = u.tables_du_job(j)
        vues = {}
        for t in tables:  # une table par job, même citée par plusieurs composants
            vues.setdefault((t["schema"], t["table"], t["nom"]), t["lien"]["statut"])
        statuts.update(vues.values())
        masques += job_hors_perimetre([t["lien"]["statut"] for t in tables])
    return {"total": sum(statuts.values()), "par_statut": dict(statuts.most_common()), "jobs_masques": masques}
