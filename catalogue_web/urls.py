from django.urls import path

from donnees import views as donnees
from jobs import views as jobs
from noyau import views as noyau
from orchestration import views as orchestration

urlpatterns = [
    path("", noyau.accueil, name="accueil"),
    path("recherche/", noyau.recherche, name="recherche"),
    path("donnees/", donnees.catalogue, name="donnees"),
    path("donnees/<path:cle>/", donnees.fiche, name="fiche_table"),
    path("jobs/", jobs.liste, name="jobs"),
    path("jobs/image/<str:fichier>", jobs.image, name="image_job"),
    path("jobs/analyse/", jobs.analyse_projet, name="analyse_projet"),
    path("jobs/<path:cle>/", jobs.fiche, name="fiche_job"),
    path("lineage/", donnees.lineage, name="lineage"),
    path("lineage/ensemble/", donnees.lineage_ensemble, name="lineage_ensemble"),
    path("orchestration/", orchestration.planifie, name="orchestration"),
    path("orchestration/audit/", orchestration.audit, name="audit"),
]
