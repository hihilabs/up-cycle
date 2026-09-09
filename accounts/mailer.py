"""Sends the sign-in code by email. Uses the app's configured EMAIL_BACKEND —
console (log only) until EMAIL_HOST is set in .env, same fallback pattern as
swap/notify.py and sms.py."""
import logging

from django.conf import settings
from django.core.mail import send_mail

logger = logging.getLogger(__name__)


def send_login_code(email, code):
    body = f'Your Seedling Society code is {code}. It expires in 10 minutes.'
    try:
        send_mail(
            subject='Your Seedling Society sign-in code',
            message=body,
            from_email=settings.DEFAULT_FROM_EMAIL,
            recipient_list=[email],
            fail_silently=False,
        )
        return True
    except Exception as e:
        logger.error('[email login] send failed for %s: %s', email, e)
        return False
