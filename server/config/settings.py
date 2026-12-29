import os
import secrets

from pathlib import Path
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[2]
load_dotenv(ROOT / '.env')
MEDIA_ROOT = ROOT / 'server/var/objects'
DEFAULT_AUTO_FIELD = 'django.db.models.BigAutoField'
USE_TZ = True
TIME_ZONE = 'UTC'
DATA_UPLOAD_MAX_MEMORY_SIZE = 5 * 1024 * 1024
SECRET_KEY = os.environ.get('DJANGO_SECRET_KEY') or secrets.token_urlsafe(48)
DEBUG = False
ALLOWED_HOSTS = ['localhost', '127.0.0.1', '[::1]', *os.getenv('LAN_HOSTS','').split()]
ROOT_URLCONF = 'config.urls'
INSTALLED_APPS = ['django.contrib.auth', 'django.contrib.contenttypes', 'channels', 'rest_framework', 'accounts', 'chat', 'files', 'collab', 'ops']
MIDDLEWARE = ['config.middleware.DesktopHeaders', 'ops.monitoring.RequestStatsMiddleware', 'django.middleware.common.CommonMiddleware',
              'whitenoise.middleware.WhiteNoiseMiddleware']
STATIC_URL = '/static/'
WHITENOISE_ROOT = ROOT / 'client/dist' if (ROOT / 'client/dist').exists() else None
WHITENOISE_INDEX_FILE = True
REST_FRAMEWORK = {
    'DEFAULT_AUTHENTICATION_CLASSES': ['accounts.authentication.Authentication'],
    'DEFAULT_PERMISSION_CLASSES': ['rest_framework.permissions.IsAuthenticated'],
    'DEFAULT_RENDERER_CLASSES': ['rest_framework.renderers.JSONRenderer'],
}
ASGI_APPLICATION = 'config.asgi.application'
CHANNEL_LAYERS = {'default': {'BACKEND': 'channels.layers.InMemoryChannelLayer'}}

DATABASES = {
    'default': {
        'ENGINE': 'django.db.backends.mysql',
        'NAME': os.getenv('MYSQL_DATABASE', 'luoxun'),
        'USER': os.getenv('MYSQL_USER', 'luoxun'),
        'PASSWORD': os.getenv('MYSQL_PASSWORD', ''),
        'HOST': os.getenv('MYSQL_HOST', '127.0.0.1'),
        'PORT': os.getenv('MYSQL_PORT', '3306'),
        'OPTIONS': {'charset': 'utf8mb4'},
    }
}
