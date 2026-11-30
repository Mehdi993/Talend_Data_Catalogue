from django.shortcuts import render

from .perimetre import perimetre_de


def accueil(request):
    p = perimetre_de(request)
    chiffres = None
    if p.collecte:
        c = p.collecte
        filtre = {"environnement": p.env} if p.env else {}
        chiffres = {"plans": c.plans.filter(**filtre).count(), "tasks": c.tasks.filter(**filtre).count(),
                    "artefacts": c.artefacts.filter(**filtre).count(),
                    "constats": c.constats.filter(**filtre).count()}
    return render(request, "noyau/accueil.html", {"rubrique": "accueil", "chiffres": chiffres})


def a_venir(request, titre, rubrique):
    return render(request, "noyau/a_venir.html", {"rubrique": rubrique, "titre": titre})
