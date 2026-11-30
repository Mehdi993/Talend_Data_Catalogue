"""Le périmètre choisi dans l'en-tête : environnement et projet Talend.

Il passe d'un écran à l'autre dans l'adresse (?env=…&projet=…). Vide = tous.
"""

from urllib.parse import urlencode

from jobs.models import LectureGit
from orchestration.models import Collecte


class Perimetre:
    def __init__(self, request):
        self.collecte = Collecte.derniere()
        c = self.collecte
        self.environnements = list(c.environnements.values_list("nom", flat=True)) if c else []
        self.projets = sorted(set(c.tasks.exclude(projet="").values_list("projet", flat=True))
                              | set(c.artefacts.exclude(projet="").values_list("projet", flat=True))) if c else []
        self.lecture_git = LectureGit.derniere()
        if self.lecture_git:
            self.projets = sorted(set(self.projets) | set(self.lecture_git.jobs.values_list("projet", flat=True)))
        env, projet = request.GET.get("env", ""), request.GET.get("projet", "")
        self.env = env if env in self.environnements else ""
        self.projet = projet if projet in self.projets else ""

    @property
    def qs(self):
        """Paramètres à recopier dans les liens du menu, pour garder le périmètre."""
        p = {k: v for k, v in (("env", self.env), ("projet", self.projet)) if v}
        return ("?" + urlencode(p)) if p else ""


def perimetre_de(request):
    if not hasattr(request, "_perimetre"):
        request._perimetre = Perimetre(request)
    return request._perimetre
