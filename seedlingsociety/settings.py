from pathlib import Path
from decouple import config

BASE_DIR = Path(__file__).resolve().parent.parent

SECRET_KEY = config('SECRET_KEY')
DEBUG = config('DEBUG', default=False, cast=bool)
ALLOWED_HOSTS = config('ALLOWED_HOSTS', default='').split(',')

INSTALLED_APPS = [
    'django.contrib.admin',
    'django.contrib.auth',
    'django.contrib.contenttypes',
    'django.contrib.sessions',
    'django.contrib.messages',
    'django.contrib.staticfiles',
    'shop',
    'accounts',
    'swap',
]

MIDDLEWARE = [
    'django.middleware.security.SecurityMiddleware',
    'django.contrib.sessions.middleware.SessionMiddleware',
    'django.middleware.common.CommonMiddleware',
    'django.middleware.csrf.CsrfViewMiddleware',
    'django.contrib.auth.middleware.AuthenticationMiddleware',
    'django.contrib.messages.middleware.MessageMiddleware',
    'django.middleware.clickjacking.XFrameOptionsMiddleware',
]

ROOT_URLCONF = 'seedlingsociety.urls'

TEMPLATES = [
    {
        'BACKEND': 'django.template.backends.django.DjangoTemplates',
        'DIRS': [BASE_DIR / 'templates'],
        'APP_DIRS': True,
        'OPTIONS': {
            'context_processors': [
                'django.template.context_processors.debug',
                'django.template.context_processors.request',
                'django.contrib.auth.context_processors.auth',
                'django.contrib.messages.context_processors.messages',
                'shop.context_processors.site_settings',
            ],
        },
    },
]

WSGI_APPLICATION = 'seedlingsociety.wsgi.application'

DATABASES = {
    'default': {
        'ENGINE': 'django.db.backends.sqlite3',
        'NAME': BASE_DIR / 'db.sqlite3',
    }
}

AUTH_PASSWORD_VALIDATORS = [
    {'NAME': 'django.contrib.auth.password_validation.UserAttributeSimilarityValidator'},
    {'NAME': 'django.contrib.auth.password_validation.MinimumLengthValidator'},
    {'NAME': 'django.contrib.auth.password_validation.CommonPasswordValidator'},
    {'NAME': 'django.contrib.auth.password_validation.NumericPasswordValidator'},
]

LANGUAGE_CODE = 'en-us'
TIME_ZONE = 'UTC'
USE_I18N = True
USE_TZ = True

STATIC_URL = '/static/'
STATICFILES_DIRS = [BASE_DIR / 'static']
STATIC_ROOT = BASE_DIR / 'staticfiles'

MEDIA_URL = '/media/'
MEDIA_ROOT = BASE_DIR / 'media'

DEFAULT_AUTO_FIELD = 'django.db.models.BigAutoField'

CSRF_TRUSTED_ORIGINS = config('CSRF_TRUSTED_ORIGINS', default='').split(',')

PRINTFUL_API_TOKEN = config('PRINTFUL_API_TOKEN', default='')
PRINTFUL_STORE_ID = config('PRINTFUL_STORE_ID', default='')

HELCIM_API_TOKEN = config('HELCIM_API_TOKEN', default='')

NOWPAYMENTS_API_KEY = config('NOWPAYMENTS_API_KEY', default='')
NOWPAYMENTS_PUBLIC_KEY = config('NOWPAYMENTS_PUBLIC_KEY', default='')
NOWPAYMENTS_IPN_SECRET = config('NOWPAYMENTS_IPN_SECRET', default='')
NOWPAYMENTS_IPN_URL = config('NOWPAYMENTS_IPN_URL', default='')

# Email alerts (The Swap). Falls back to the console backend when no SMTP host
# is configured so the app never breaks; set EMAIL_HOST+ in .env to go live.
EMAIL_HOST         = config('EMAIL_HOST', default='')
EMAIL_PORT         = config('EMAIL_PORT', default=587, cast=int)
EMAIL_HOST_USER    = config('EMAIL_HOST_USER', default='')
EMAIL_HOST_PASSWORD = config('EMAIL_HOST_PASSWORD', default='')
EMAIL_USE_TLS      = config('EMAIL_USE_TLS', default=True, cast=bool)
DEFAULT_FROM_EMAIL = config('DEFAULT_FROM_EMAIL',
                            default='Seedling Society <no-reply@seedlingsociety.com>')
EMAIL_BACKEND = 'django.core.mail.backends.console.EmailBackend'
if EMAIL_HOST:
    EMAIL_BACKEND = 'accounts.email_backend.LocalEmailBackend'

SECURE_PROXY_SSL_HEADER = ('HTTP_X_FORWARDED_PROTO', 'https')

# Sign-in is now email-only (mailer.py) — see EMAIL_HOST above. This Twilio
# block is unused but left in place in case real SMS is wanted later; sms.py
# still no-ops to the console without these creds.
TWILIO_SID   = config('TWILIO_SID', default='')
TWILIO_TOKEN = config('TWILIO_TOKEN', default='')
TWILIO_FROM  = config('TWILIO_FROM', default='')

# Stay signed in on this device once verified — that's the point of a code
# login instead of a password: see it once per device, not every visit.
SESSION_COOKIE_AGE = 60 * 60 * 24 * 365
SESSION_EXPIRE_AT_BROWSER_CLOSE = False
SESSION_SAVE_EVERY_REQUEST = True

# The site is served over HTTPS (see SECURE_PROXY_SSL_HEADER above), so neither
# cookie should ever be sent over plain HTTP. This matters most for the session
# cookie, which is valid for a year.
SESSION_COOKIE_SECURE = True
CSRF_COOKIE_SECURE = True

# HSTS — tells browsers to refuse plain HTTP for this domain. Deliberately
# STAGED: browsers cache this directive for the full max-age and there is no
# way to reach back and clear it, so a certificate problem while a long
# max-age is cached locks visitors out until it expires.
#
#   Step 1 (now)  : 3600  = 1 hour. Worst case, wrong for one hour.
#   Step 2 (~a day, once nothing has broken): 2592000 = 30 days.
#   Step 3 (later): 31536000 = 1 year, the value preload lists expect.
#
# INCLUDE_SUBDOMAINS stays False: it would cover every *.seedlingsociety.com,
# and any subdomain that is ever served over plain HTTP would break. Only
# `www` resolves today, but this is the half that is hardest to undo.
# PRELOAD stays False — submitting to the browser preload list is effectively
# permanent and must not happen by accident.
SECURE_HSTS_SECONDS = 3600
SECURE_HSTS_INCLUDE_SUBDOMAINS = False
SECURE_HSTS_PRELOAD = False

# Web push (new Swap messages/matches). VAPID keypair generated once and
# committed to disk (gitignored, not to .env) since it's a fixed identity,
# not a rotating secret; blank admin email still works, just less polite to
# push relays.
VAPID_PRIVATE_KEY_PATH = BASE_DIR / 'seedlingsociety' / 'vapid_private.pem'
VAPID_PUBLIC_KEY  = 'BLkLrUM1DDvx5il6Hwl-eifFxpA7W0LMcRaYCbBWXAikJe3z9GTlElFr_RKx1thDqJ0wl9SuBPy-ETW8gKGwB6o'
VAPID_ADMIN_EMAIL = config('VAPID_ADMIN_EMAIL', default='hello@seedlingsociety.com')

# Auto-post new Swap listings to social. All blank by default — each channel
# silently no-ops until real credentials are set, same pattern as EMAIL_HOST
# above. See swap/social.py.
BLUESKY_HANDLE        = config('BLUESKY_HANDLE', default='')
BLUESKY_APP_PASSWORD  = config('BLUESKY_APP_PASSWORD', default='')
DISCORD_WEBHOOK_SWAP  = config('DISCORD_WEBHOOK_SWAP', default='')
BUFFER_ACCESS_TOKEN   = config('BUFFER_ACCESS_TOKEN', default='')
