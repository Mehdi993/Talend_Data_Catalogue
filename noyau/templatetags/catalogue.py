"""Filtres de gabarit du catalogue."""

import re

from django import template
from django.utils.html import escape
from django.utils.safestring import mark_safe

register = template.Library()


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
