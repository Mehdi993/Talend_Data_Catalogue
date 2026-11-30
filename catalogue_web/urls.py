from django.urls import path

from noyau import views as noyau
from orchestration import views as orchestration

urlpatterns = [
    path("", noyau.accueil, name="accueil"),
    path("donnees/", noyau.a_venir, {"titre": "Données", "rubrique": "donnees"}, name="donnees"),
    path("jobs/", noyau.a_venir, {"titre": "Jobs", "rubrique": "jobs"}, name="jobs"),
    path("lineage/", noyau.a_venir, {"titre": "Lineage", "rubrique": "lineage"}, name="lineage"),
    path("orchestration/", orchestration.planifie, name="orchestration"),
    path("orchestration/audit/", orchestration.audit, name="audit"),
]
