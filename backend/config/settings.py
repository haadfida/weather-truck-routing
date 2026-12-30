"""Small on purpose: the API has no database, logins, cookies or templates."""

import os
import secrets
from pathlib import Path

from dotenv import load_dotenv

# Local keys live in backend/.env, which git ignores. Hosting sets real variables.
load_dotenv(Path(__file__).resolve().parent.parent / ".env")

DEBUG = os.environ.get("DJANGO_DEBUG") == "1"
# Nothing is signed (no sessions or cookies), so a random key per process is safe.
SECRET_KEY = os.environ.get("DJANGO_SECRET_KEY") or secrets.token_urlsafe(50)
ALLOWED_HOSTS = os.environ.get("ALLOWED_HOSTS", "localhost,127.0.0.1,.vercel.app").split(",")

INSTALLED_APPS = ["trips"]
MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.middleware.common.CommonMiddleware",
]
ROOT_URLCONF = "config.urls"
WSGI_APPLICATION = "config.wsgi.application"
DATABASES = {}

USE_TZ = True
TIME_ZONE = "UTC"

TOMTOM_API_KEY = os.environ.get("TOMTOM_API_KEY", "")
