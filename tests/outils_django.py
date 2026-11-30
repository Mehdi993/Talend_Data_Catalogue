"""Prépare Django pour les tests lancés par « python -m unittest discover -s tests ».

La base de test est créée en mémoire : la vraie base catalogue.sqlite3 n'est jamais touchée.
"""
import os

import django

_pret = False


def preparer():
    global _pret
    if _pret:
        return
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "catalogue_web.settings")
    django.setup()
    from django.db import connection
    from django.test.utils import setup_test_environment
    setup_test_environment()
    connection.creation.create_test_db(verbosity=0)
    _pret = True
