#!/usr/bin/env python
"""Point d'entrée de l'application web du catalogue (Django).

Exemples :
    python manage.py migrate                                   crée ou met à jour la base catalogue.sqlite3
    python manage.py importer_tmc exports/tmc/<date>           charge une collecte TMC dans la base
    python manage.py runserver                                 ouvre l'application sur http://127.0.0.1:8000
"""
import os
import sys

if __name__ == "__main__":
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "catalogue_web.settings")
    from django.core.management import execute_from_command_line
    execute_from_command_line(sys.argv)
