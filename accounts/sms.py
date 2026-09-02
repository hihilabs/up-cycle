"""Sends the sign-in code by text. No Twilio creds configured → prints the
code to the console/log instead of sending, so login still works end-to-end
in dev and never 500s in prod before Andrew wires up a real Twilio number."""
import logging

from django.conf import settings

logger = logging.getLogger(__name__)


def send_login_code(phone, code):
    sid, token, from_number = settings.TWILIO_SID, settings.TWILIO_TOKEN, settings.TWILIO_FROM
    body = f'Your Seedling Society code is {code}. It expires in 10 minutes.'

    if not (sid and token and from_number):
        logger.info('[SMS login code — Twilio not configured] %s -> %s', phone, code)
        return True

    try:
        from twilio.rest import Client
        Client(sid, token).messages.create(body=body, from_=from_number, to=phone)
        return True
    except Exception as e:
        logger.error('[SMS] send failed for %s: %s', phone, e)
        return False
