"""Filtres de gabarit du catalogue."""

import os
import re

from django import template
from django.contrib.staticfiles import finders
from django.templatetags.static import static
from django.utils.html import escape
from django.utils.safestring import mark_safe

register = template.Library()


@register.simple_tag
def statique(chemin):
    """Comme {% static %}, avec la date du fichier en paramètre (?v=…) : après une mise à jour du produit, le
    navigateur recharge le CSS et le JavaScript au lieu de garder l'ancienne version en cache."""
    fichier = finders.find(chemin)
    try:
        return f"{static(chemin)}?v={int(os.path.getmtime(fichier))}"
    except (TypeError, OSError):
        return static(chemin)


@register.filter
def surligner(valeur, terme):
    """Entoure le terme recherché de <mark>, sans tenir compte de la casse. Le texte reste échappé."""
    texte = escape(valeur or "")
    if not terme:
        return mark_safe(texte)
    motif = re.compile(re.escape(escape(terme)), re.IGNORECASE)
    return mark_safe(motif.sub(lambda m: f"<mark>{m.group(0)}</mark>", texte))


@register.filter
def milliers(valeur):
    """2500000 → « 2 500 000 » (espace fine insécable), vide si inconnu."""
    if valeur is None or valeur == "":
        return ""
    return f"{int(valeur):,}".replace(",", " ")


@register.filter
def get(dico, cle):
    """Valeur d'un dictionnaire par sa clé : {{ urls|get:"amont" }}."""
    return (dico or {}).get(cle, "")
