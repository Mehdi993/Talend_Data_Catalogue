"""Réglages de l'application web du catalogue.

L'application ne fait que montrer et stocker : les collecteurs (collecte_tmc.py) et l'audit
(audit_tmc.py) restent des scripts Python indépendants. Aucun secret ici : tout ce qui est
sensible passe par des variables d'environnement.
"""
import os
from pathlib import Path

from django.core.management.utils import get_random_secret_key

BASE_DIR = Path(__file__).resolve().parent.parent

# Clé de signature Django (sessions, CSRF). Sans variable d'environnement, une clé aléatoire
# est tirée à chaque démarrage : suffisant tant qu'il n'y a pas de comptes utilisateurs.
SECRET_KEY = os.environ.get("CATALOGUE_SECRET_KEY") or get_random_secret_key()
DEBUG = os.environ.get("CATALOGUE_DEBUG", "1") == "1"
ALLOWED_HOSTS = [h for h in os.environ.get("CATALOGUE_HOTES", "127.0.0.1,localhost").split(",") if h]

# Nom affiché dans l'en-tête (nom du client).
CATALOGUE_CLIENT = os.environ.get("CATALOGUE_CLIENT", "Plateforme Talend")

INSTALLED_APPS = [
    "django.contrib.staticfiles",
    "noyau",
    "orchestration",
    "jobs",
    "donnees",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "catalogue_web.urls"
WSGI_APPLICATION = "catalogue_web.wsgi.application"

TEMPLATES = [{
    "BACKEND": "django.template.backends.django.DjangoTemplates",
    "DIRS": [],
    "APP_DIRS": True,
    "OPTIONS": {"context_processors": [
        "django.template.context_processors.request",
        "noyau.context_processors.perimetre",
    ]},
}]

# La base du catalogue contient des données du client : elle reste hors de Git (.gitignore).
DATABASES = {"default": {
    "ENGINE": "django.db.backends.sqlite3",
    "NAME": os.environ.get("CATALOGUE_BASE") or BASE_DIR / "catalogue.sqlite3",
}}
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

LANGUAGE_CODE = "fr-fr"
TIME_ZONE = os.environ.get("CATALOGUE_FUSEAU", "Europe/Paris")
USE_I18N = True
USE_TZ = True

STATIC_URL = "static/"
