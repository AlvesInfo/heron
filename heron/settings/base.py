"""Django settings for heron project."""

import sys
from pathlib import Path

from decouple import AutoConfig, Csv
from django.utils.translation import gettext_lazy as _

from heron.utils.directories import lazy_mkdir

BASE_DIR = Path(__file__).resolve().parent.parent.parent
PROJECT_DIR = Path(__file__).resolve().parent.parent
APPS_DIR = (Path(BASE_DIR) / "apps").resolve()
CORE_DIR = (Path(APPS_DIR) / "core").resolve()

sys.path.append(str(BASE_DIR))
sys.path.append(str(PROJECT_DIR))
sys.path.append(str(APPS_DIR))
sys.path.append(str(CORE_DIR))

path_env = (Path(PROJECT_DIR) / "env/.env").resolve()

config = AutoConfig(search_path=path_env)

SECRET_KEY = config("SECRET_KEY")
ENV_ROOT = path_env

EMAIL_HOST = config("EMAIL_HOST", default="localhost")
EMAIL_PORT = config("EMAIL_PORT", default=25, cast=int)
EMAIL_HOST_USER = config("EMAIL_HOST_USER", default="comptabilite@acuitis.com")
EMAIL_HOST_PASSWORD = config("EMAIL_HOST_PASSWORD", default=None)
EMAIL_USE_SSL = config("EMAIL_USE_SSL", default=True, cast=bool)
EMAIL_USE_TLS = config("EMAIL_USE_TLS", default=False, cast=bool)
DKIM_PEM_FILE = config("DKIM_PEM_FILE", default="")

EMAIL_DEV = config("EMAIL_HOST_USER", default="comptabilite@acuitis.com")
DEFAULT_FROM_EMAIL = config("DEFAULT_FROM_EMAIL", default="comptabilite@acuitis.com")

NAME_DATABASE = config("NAME_DATABASE")
USER_DATABASE = config("USER_DATABASE")
PASSWORD_DATABASE = config("PASSWORD_DATABASE")
HOST_DATABASE = config("HOST_DATABASE")
HOST_DATABASE_HERON = config("HOST_DATABASE_HERON")
NAME_DATABASE_HERON = config("NAME_DATABASE_HERON")
PORT_DATABASE = config("PORT_DATABASE")
PORT_DATABASE_HERON = config("PORT_DATABASE_HERON", default=PORT_DATABASE)
NAME_DATABASE_FORMATION = config("NAME_DATABASE_FORMATION")
HOST_DATABASE_FORMATION = config("HOST_DATABASE_FORMATION")
PORT_DATABASE_FORMATION = config("PORT_DATABASE_FORMATION")

# CNX_STRING pour le pool de connexion
CNX_STRING = (
    f"dbname={NAME_DATABASE} "
    f"user={USER_DATABASE} "
    f"password={PASSWORD_DATABASE} "
    f"host={HOST_DATABASE} "
    f"port={PORT_DATABASE}"
)

NAME_DATABASE_BI = config("NAME_DATABASE_BI")
USER_DATABASE_BI = config("USER_DATABASE_BI")
PASSWORD_DATABASE_BI = config("PASSWORD_DATABASE_BI")
HOST_DATABASE_BI = config("HOST_DATABASE_BI")
PORT_DATABASE_BI = config("PORT_DATABASE_BI")

REDIS_HOST = config("REDIS_HOST")
REDIS_PORT = config("REDIS_PORT")
REDIS_PASSWORD = config("REDIS_PASSWORD")

ALLOWED_HOSTS = config("ALLOWED_HOSTS", cast=Csv())

WHITELIST = config("ALLOWED_HOSTS", cast=Csv())

DOMAIN = config("DOMAIN", default="acuitis.com")
# Domaine servant les fichiers statiques (polices, logos) aux gabarits PDF WeasyPrint
PDF_STATIC_DOMAIN = config("PDF_STATIC_DOMAIN", default="http://127.0.0.1:3000")
# Domaine utilisé par les gabarits en mode debug (liens absolus), par défaut celui des statiques
DOMAIN_DEBUG = config("DOMAIN_DEBUG", default=PDF_STATIC_DOMAIN)

TYPE_OF_BASE = config("TYPE_OF_BASE", default="")

EMAIL_BACKEND = "django.core.mail.backends.smtp.EmailBackend"

# REPERTOIRE DES LOGS
LOG_DIR = (
    (Path(BASE_DIR) / config("LOG_BASE_PATH", default=None)).resolve()
    if config("LOG_BASE_PATH", default=None) is not None
    else Path(f"/var/log/{BASE_DIR.name}").resolve()
)
# Le répertoire sera créé à la première utilisation via ensure_directory(LOG_DIR)

# Application definition
DJANGO_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "django.contrib.sites",
    "django.contrib.humanize",
]

THIRD_PARTY_APPS = [
    "rest_framework",
    "rest_framework.authtoken",
    "django_filters",
    "django_extensions",
    "crispy_forms",
    "crispy_forms_semantic_ui",
    "axes",
    "tinymce",
    "chartjs",
    "dynamic_preferences",
    # comment the following line if you don't want to use user preferences
    "dynamic_preferences.users.apps.UserPreferencesConfig",
    "django_celery_results",
    "django_celery_beat",
]

LOCAL_APPS = [
    "heron",
    "apps.accountancy",
    "apps.articles",
    "apps.book",
    "apps.centers_clients",
    "apps.centers_purchasing",
    "apps.compta",
    "apps.core",
    "apps.data_flux",
    "apps.od",
    "apps.countries",
    "apps.edi",
    "apps.electronic_invoices",
    "apps.formations",
    "apps.groups",
    "apps.import_files",
    "apps.invoices",
    "apps.parameters",
    "apps.periods",
    "apps.permissions",
    "apps.rfa",
    "apps.traces",
    "apps.users",
    "apps.validation_purchases",
    "apps.validation_sales",
]

INSTALLED_APPS = DJANGO_APPS + THIRD_PARTY_APPS + LOCAL_APPS

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.locale.LocaleMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    "heron.middleware.login_middleware.LoginMiddleware",
    "axes.middleware.AxesMiddleware",
]

ROOT_URLCONF = "heron.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [
            Path(BASE_DIR) / "heron/templates/heron",
            Path(BASE_DIR) / "apps/data_flux/templates",
        ],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.debug",
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
                "dynamic_preferences.processors.global_preferences",
                "heron.processors.title",
                "heron.processors.user_group",
                "heron.processors.groups_processor",
                "heron.processors.groupes_processor",
                "heron.processors.date_du_jour",
                "heron.processors.annee_du_jour",
                "heron.processors.debug",
                "heron.processors.domain_site",
                "heron.processors.domain_debug",
                "heron.processors.user_paulo",
                "heron.processors.in_acuitis",
                "heron.processors.in_ari",
                "heron.processors.in_do",
                "heron.processors.in_ga",
                "heron.processors.in_maa",
                "heron.processors.in_unisson",
                "heron.processors.type_of_base",
                "heron.processors.unread_notifications_count",
                "heron.processors.billing_period",
            ]
        },
    }
]

WSGI_APPLICATION = "heron.wsgi.application"

DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.postgresql_psycopg2",
        "NAME": NAME_DATABASE,
        "USER": USER_DATABASE,
        "PASSWORD": PASSWORD_DATABASE,
        "HOST": HOST_DATABASE,
        "PORT": PORT_DATABASE,
        "client_encoding": "UTF8",
        # Gestion du pool de connexions par pgbouncer
        "CONN_MAX_AGE": 0,
        "OPTIONS": {
            "sslmode": "disable",
        },
    },
    "heron": {
        "ENGINE": "django.db.backends.postgresql_psycopg2",
        "NAME": NAME_DATABASE_HERON,
        "USER": USER_DATABASE,
        "PASSWORD": PASSWORD_DATABASE,
        "HOST": HOST_DATABASE_HERON,
        "PORT": PORT_DATABASE_HERON,
        "client_encoding": "UTF8",
        "CONN_MAX_AGE": 0,
    },
    "formation": {
        "ENGINE": "django.db.backends.postgresql_psycopg2",
        "NAME": NAME_DATABASE_FORMATION,
        "USER": USER_DATABASE,
        "PASSWORD": PASSWORD_DATABASE,
        "HOST": HOST_DATABASE_FORMATION,
        "PORT": PORT_DATABASE_FORMATION,
        "client_encoding": "UTF8",
        "CONN_MAX_AGE": 0,
    },
    "bi_bdd": {
        "ENGINE": "django.db.backends.postgresql_psycopg2",
        "NAME": NAME_DATABASE_BI,
        "USER": USER_DATABASE_BI,
        "PASSWORD": PASSWORD_DATABASE_BI,
        "HOST": HOST_DATABASE_BI,
        "PORT": PORT_DATABASE_BI,
        "client_encoding": "UTF8",
        "CONN_MAX_AGE": 300,
        "CONN_HEALTH_CHECKS": True,
    },
}

AUTHENTICATION_BACKENDS = [
    # AxesStandaloneBackend should be the first backend in the AUTHENTICATION_BACKENDS list.
    "axes.backends.AxesStandaloneBackend",
    # Django ModelBackend is the default authentication backend.
    "django.contrib.auth.backends.ModelBackend",
]

# django-axes câblé partout (contrôles système) mais actif seulement en production
AXES_ENABLED = False

# Password validation
# https://docs.djangoproject.com/en/2.2/ref/settings/#auth-password-validators

AUTH_PASSWORD_VALIDATORS = [
    {
        "NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator",
    },
    {
        "NAME": "django.contrib.auth.password_validation.MinimumLengthValidator",
    },
    {
        "NAME": "django.contrib.auth.password_validation.CommonPasswordValidator",
    },
    {
        "NAME": "django.contrib.auth.password_validation.NumericPasswordValidator",
    },
]

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

AUTH_USER_MODEL = "users.User"

SITE_ID = 2

LANGUAGE_CODE = "fr"
LANGUAGES = [("fr", _("French"))]
TIME_ZONE = "Europe/Paris"
SHORT_DATE_FORMAT = "d/m/Y"
DATE_FORMAT = "d/m/Y"
DATE_INPUT_FORMATS = [
    "%d-%m-%Y",
    "%d/%m/%Y",
    "%d/%m/%y",  # '2006-10-25', '10/25/2006', '10/25/06'
    "%d %b %Y",
    "%d %b, %Y",  # '25 Oct 2006', '25 Oct, 2006'
    "%d %B %Y",
    "%d %B, %Y",  # '25 October 2006', '25 October, 2006'
]

USE_I18N = True
USE_TZ = True

REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": ("rest_framework.authentication.TokenAuthentication",),
    "DEFAULT_PERMISSION_CLASSES": ("rest_framework.permissions.AllowAny",),
    "DEFAULT_PAGINATION_CLASS": "rest_framework.pagination.LimitOffsetPagination",
    "PAGE_SIZE": 20,
}

DATA_UPLOAD_MAX_NUMBER_FIELDS = 10000

# Les répertoires seront créés à la demande
STATICFILES_DIRS = [
    lazy_mkdir("files/static/css"),
    lazy_mkdir("files/static/js"),
    lazy_mkdir("files/static/img"),
    lazy_mkdir("files/static/images"),
    lazy_mkdir("files/static/fonts"),
    lazy_mkdir("files/static/vendor"),
]

MEDIA_URL = "/media/"
MEDIA_ROOT = (Path(BASE_DIR) / "files/media").resolve()

CRISPY_TEMPLATE_PACK = "semantic-ui"
CRISPY_ALLOWED_TEMPLATE_PACKS = ("uni_form", "bootstrap4", "semantic-ui")

CONTENT_TYPE_EXCEL = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"

# Éditeur de texte riche (django-tinymce, TinyMCE 7 sous licence GPL 2+ : license_key "gpl")
# Barre équivalente à l'ancienne barre complète de CKEditor 4 (build « full »), avec les
# plugins open source de TinyMCE 7 : source HTML, aperçu, recherche, listes avancées, alignements,
# sens d'écriture, liens et ancres, images par URL, tableaux, émoticônes, caractères spéciaux,
# saut de page, plein écran, blocs visibles, aide.
TINYMCE_DEFAULT_CONFIG = {
    "height": 170,
    "width": "100%",
    "menubar": False,
    "plugins": (
        "code preview searchreplace lists advlist directionality link anchor image table "
        "emoticons charmap pagebreak fullscreen visualblocks help wordcount autolink"
    ),
    "toolbar": (
        "code newdocument preview | cut copy paste pastetext | undo redo | searchreplace selectall | "
        "bold italic underline strikethrough subscript superscript removeformat | "
        "numlist bullist outdent indent blockquote alignleft aligncenter alignright alignjustify "
        "ltr rtl | link unlink anchor | image table hr emoticons charmap pagebreak | "
        "styles blocks fontfamily fontsize | forecolor backcolor | fullscreen visualblocks | help"
    ),
    "toolbar_mode": "sliding",
    "language": "fr_FR",
    "branding": False,
    "promotion": False,
    "license_key": "gpl",
}

# available settings with their default values
DYNAMIC_PREFERENCES = {
    "MANAGER_ATTRIBUTE": "preferences",
    "ENABLE_GLOBAL_MODEL_AUTO_REGISTRATION": True,
    "ENABLE_CACHE": True,
    "CACHE_NAME": "default",
    "VALIDATE_NAMES": True,
}

CELERY_RESULT_BACKEND = "django-db"
CELERY_TIMEZONE = TIME_ZONE
CELERY_TASK_TRACK_STARTED = True

# SERVEUR FACTUR-X (projet facturx_server, API de la bibliothèque facturx-fr)
FACTURX_SERVER_URL = config("FACTURX_SERVER_URL", default="http://127.0.0.1:8010")
FACTURX_API_KEY = config("FACTURX_API_KEY", default="")
FACTURX_PROFILE = config("FACTURX_PROFILE", default="EN16931")
FACTURX_TIMEOUT = config("FACTURX_TIMEOUT", default=180, cast=int)
FACTURX_VALIDATE = config("FACTURX_VALIDATE", default=True, cast=bool)

# API PENNYLANE (jeton en lecture seule, un jeton par société Pennylane)
PENNYLANE_API_TOKEN = config("PENNYLANE_API_TOKEN", default="")

CELERYD_MAX_MEMORY_PER_CHILD = 512000  # Limite mémoire en KB (500MB)
CELERYD_MAX_TASKS_PER_CHILD = 100  # Redémarre le worker après 100 tâches

# ============================================================================
# SYSTÈME DE PROGRESSION EN TEMPS RÉEL (AJAX Polling)
# ============================================================================
# Le système utilise du polling AJAX pour afficher la progression des tâches Celery
# Les progressions sont stockées dans le modèle SSEProgress (apps/core/models)
# Le frontend interroge l'API REST toutes les 500ms pour récupérer l'état
# Documentation dans apps/core/README_PROGRESS.md
