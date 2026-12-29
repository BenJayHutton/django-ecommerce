import datetime
import dotenv
import os
from pathlib import Path

# Build paths inside the project like this: BASE_DIR / 'subdir'.
BASE_DIR = Path(__file__).resolve().parent.parent.parent

# Load env files from the project root or the nested ecommerce folder.
for env_path in [BASE_DIR / '.env', BASE_DIR / 'ecommerce' / '.env']:
    if env_path.exists():
        dotenv.load_dotenv(env_path, override=False)
        break

# Application definition

INSTALLED_APPS = [
    'django.contrib.admin',
    'django.contrib.auth',
    'django.contrib.contenttypes',
    'django.contrib.sessions',
    'django.contrib.sites',
    'django.contrib.messages',
    'django.contrib.staticfiles',

    #Third party apps
    'storages',
    'django_extensions',
    'tailwind',
    'theme',

    #our app
    'accounts',
    'addresses',
    'analytics',
    'billing',
    'blog',
    'bookkeeping',
    'carts',
    'currier',
    'marketing',
    'orders',
    'payment',
    'products',
    'search',
    'tags',
]
SITE_ID = 1

SECRET_KEY = os.environ.get("SECRET_KEY")
ALLOWED_HOSTS = [os.environ.get("ALLOWED_HOSTS")]
DEBUG = os.environ.get("DEBUG")
BASE_URL =  os.environ.get("BASE_URL")
PORT =  os.environ.get("PORT")

AUTH_USER_MODEL = 'accounts.User' #changes built-in user to ours
TAILWIND_APP_NAME = 'theme'
TAILWIND_CLI_DIST_CSS = "css/tailwind.css"

if DEBUG:
    INSTALLED_APPS += ["django_browser_reload"]

# Default primary key field type
# https://docs.djangoproject.com/en/5.0/ref/settings/#default-auto-field
DEFAULT_AUTO_FIELD = 'django.db.models.BigAutoField'

MIDDLEWARE = [
    'django.middleware.security.SecurityMiddleware',
    'whitenoise.middleware.WhiteNoiseMiddleware',
    'django.contrib.sessions.middleware.SessionMiddleware',
    'django.middleware.common.CommonMiddleware',
    'django.middleware.csrf.CsrfViewMiddleware',
    'django.contrib.auth.middleware.AuthenticationMiddleware',
    'django.contrib.messages.middleware.MessageMiddleware',
    'django.middleware.clickjacking.XFrameOptionsMiddleware',
    'ecommerce.middleware.GlobalExceptionLoggingMiddleware',
    "django_browser_reload.middleware.BrowserReloadMiddleware",
]

ROOT_URLCONF = 'ecommerce.urls'

TEMPLATES = [
    {
        'BACKEND': 'django.template.backends.django.DjangoTemplates',
        'DIRS': [os.path.join(BASE_DIR, 'templates')],
        'APP_DIRS': True,
        'OPTIONS': {
            'context_processors': [
                'django.template.context_processors.debug',
                'django.template.context_processors.request',
                'django.contrib.auth.context_processors.auth',
                'django.contrib.messages.context_processors.messages',
            ],
        },
    },
]

WSGI_APPLICATION = 'ecommerce.wsgi.application'

# Password validation
# https://docs.djangoproject.com/en/6.0/ref/settings/#auth-password-validators

AUTH_PASSWORD_VALIDATORS = [
    {
        'NAME': 'django.contrib.auth.password_validation.UserAttributeSimilarityValidator',
    },
    {
        'NAME': 'django.contrib.auth.password_validation.MinimumLengthValidator',
    },
    {
        'NAME': 'django.contrib.auth.password_validation.CommonPasswordValidator',
    },
    {
        'NAME': 'django.contrib.auth.password_validation.NumericPasswordValidator',
    },
]

# Internationalization
# https://docs.djangoproject.com/en/6.0/topics/i18n/

LANGUAGE_CODE = 'en-gb'

TIME_ZONE = 'UTC'

USE_I18N = True

USE_TZ = True

# Static files (CSS, JavaScript, Images)
# https://docs.djangoproject.com/en/6.0/howto/static-files/

STATIC_URL = "static/"
STATIC_ROOT = BASE_DIR / 'staticfiles'

STATICFILES_DIRS = [
    BASE_DIR / 'static',
]

MEDIA_URL = "media/"
MEDIA_ROOT = BASE_DIR / 'media'

TAILWIND_APP_NAME = 'theme'

#Amazon Setting
AWS_STORAGE_BUCKET_NAME = os.environ.get("AWS_STORAGE_BUCKET_NAME", False)
AWS_S3_CUSTOM_DOMAIN = os.environ.get("AWS_S3_CUSTOM_DOMAIN", False) 

AWS_ACCESS_KEY_ID = os.environ.get("AWS_ACCESS_KEY_ID", False)
AWS_SECRET_ACCESS_KEY = os.environ.get("AWS_SECRET_ACCESS_KEY", False)

#Email Settings
EMAIL_BACKEND = os.environ.get("EMAIL_BACKEND", False)
DEFAULT_FROM_EMAIL = os.environ.get("DEFAULT_FROM_EMAIL", False)
AWS_SES_REGION_NAME = os.environ.get("AWS_SES_REGION_NAME", False)
AWS_SES_REGION_ENDPOINT = os.environ.get("AWS_SES_REGION_ENDPOINT", False)
EMAIL_PORT = 587
EMAIL_USE_TLS = True

DEFAULT_ACTIVATION_DAYS = os.environ.get("DEFAULT_ACTIVATION_DAYS",False)
MANAGER = os.environ.get("MANAGER",False)
MANAGER_NAME = os.environ.get("MANAGER_NAME",False)

ADMINS =[
    (MANAGER_NAME, MANAGER),
]

#Stripe settings
STRIPE_PUB_KEY = os.environ.get("STRIPE_PUB_KEY")
STRIPE_SECRET_API_KEY = os.environ.get("STRIPE_SECRET_API_KEY")
STRIPE_WEBHOOK_SECRET = os.environ.get("STRIPE_WEBHOOK_SECRET")

# log settings
LOGGING = {
    'version': 1,
    'disable_existing_loggers': False,
    'handlers': {
        "access": {
                "level": "DEBUG",
                "class": "logging.FileHandler",
                "filename": f"{os.environ.get("LOG_LOCATION")}/access.log",
            },
        "critical": {
                "level": "DEBUG",
                "class": "logging.FileHandler",
                "filename": f"{os.environ.get("LOG_LOCATION")}/critical.log",
            },
        "debug": {
                "level": "DEBUG",
                "class": "logging.FileHandler",
                "filename": f"{os.environ.get("LOG_LOCATION")}/debug.log",
            },
        "error": {
                "level": "DEBUG",
                "class": "logging.FileHandler",
                "filename": f"{os.environ.get("LOG_LOCATION")}/error.log",
            },
        "stripe_access": {
                "level": "DEBUG",
                "class": "logging.FileHandler",
                "filename": f"{os.environ.get("LOG_LOCATION")}/stripe_access.log",
            },
        "stripe_critical": {
                "level": "DEBUG",
                "class": "logging.FileHandler",
                "filename": f"{os.environ.get("LOG_LOCATION")}/stripe_critical.log",
            },
        "stripe_debug": {
                "level": "DEBUG",
                "class": "logging.FileHandler",
                "filename": f"{os.environ.get("LOG_LOCATION")}/stripe_debug.log",
            },
        "stripe_error": {
                "level": "DEBUG",
                "class": "logging.FileHandler",
                "filename": f"{os.environ.get("LOG_LOCATION")}/stripe_error.log",
            },
        },
    'loggers': {
        'project_access_log': {
            'handlers': ['access'],
             'level': 'DEBUG',
             'propagate': True,
        },
        'project_critical_log': {
            'handlers': ['critical'],
             'level': 'DEBUG',
             'propagate': True,
        },
        'project_debug_log': {
            'handlers': ['debug'],
             'level': 'DEBUG',
             'propagate': True,
        },
        'project_error_log': {
            'handlers': ['error'],
             'level': 'DEBUG',
             'propagate': True,
        },
        'stripe_access': {
            'handlers': ['stripe_access'],
             'level': 'DEBUG',
             'propagate': True,
        },
        'stripe_critical': {
            'handlers': ['stripe_critical'],
             'level': 'DEBUG',
             'propagate': True,
        },
        'stripe_debug': {
            'handlers': ['stripe_debug'],
             'level': 'DEBUG',
             'propagate': True,
        },
        'stripe_error': {
            'handlers': ['stripe_error'],
             'level': 'DEBUG',
             'propagate': True,
        },
    },
}
