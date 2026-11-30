"""Images d'un job enregistrées par le Studio dans le fichier .screenshot (à côté du .item, dans Git).

Le .screenshot est un XML dont chaque entrée (key, value) contient une image PNG encodée en base64 :
- key="process" : le job tel qu'il apparaît dans le Studio ;
- key="tMap_1"… : la fenêtre de mapping de chaque tMap.
On garde l'image du job et celles des tMap actifs (une capture de tMap supprimé ou désactivé peut rester dans le
fichier). Rien n'est exécuté ; les images sont des données du client, écrites hors de Git (exports/).
"""

import base64
import binascii
import hashlib
import re
import struct

ENTREE = re.compile(rb'key="([^"]*)"\s+value="([^"]*)"')
SIGNATURE_PNG = b"\x89PNG\r\n\x1a\n"


def _ordre(nom):
    """process d'abord, puis tMap_1, tMap_2, … tMap_10 dans l'ordre des numéros."""
    m = re.search(r"(\d+)$", nom)
    return (nom != "process", int(m.group(1)) if m else 0, nom)


def extraire_images(contenu, tmaps=None):
    """contenu : octets du .screenshot ; tmaps : noms des tMap actifs (None = tous). Renvoie [(nom, png, l, h)]."""
    images = []
    for cle, valeur in ENTREE.findall(contenu or b""):
        nom = cle.decode("utf-8", "replace")
        if nom != "process" and tmaps is not None and nom not in tmaps:
            continue
        try:
            png = base64.b64decode(valeur, validate=False)
        except (binascii.Error, ValueError):
            continue
        if not png.startswith(SIGNATURE_PNG) or len(png) < 24:
            continue
        largeur, hauteur = struct.unpack(">II", png[16:24])
        images.append((nom, png, largeur, hauteur))
    return sorted(images, key=lambda x: _ordre(x[0]))


def nom_fichier(cle_job, nom):
    """Nom de fichier stable et sûr (pas de chemin du client dans le nom) : empreinte de la clé et du nom."""
    return hashlib.sha1(f"{cle_job}|{nom}".encode("utf-8")).hexdigest()[:20] + ".png"
