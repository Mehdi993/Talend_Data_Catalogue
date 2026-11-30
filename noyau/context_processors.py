from django.conf import settings

from .perimetre import perimetre_de


def perimetre(request):
    return {"perimetre": perimetre_de(request), "nom_client": settings.CATALOGUE_CLIENT}
