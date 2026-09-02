from django.conf import settings

from .models import SiteSettings

def site_settings(request):
    return {'site': SiteSettings.load(), 'vapid_public_key': settings.VAPID_PUBLIC_KEY}
