"""Web push senders — no third-party push service, just VAPID + the
browser's own push endpoint (Chrome/Firefox → Google/Mozilla, Safari →
Apple's). See app-shell.js SSPush.enable() for how a subscription is created."""
import json
import logging

from django.conf import settings

logger = logging.getLogger(__name__)


def send_push(user, title, body, url='/'):
    """Push to every device this user has notifications enabled on. Never
    raises — a push failure should never break the swap action that
    triggered it."""
    subs = list(user.push_subscriptions.all())
    if not subs:
        return

    try:
        from pywebpush import webpush, WebPushException
    except ImportError:
        logger.warning('pywebpush not installed — skipping push')
        return

    payload = json.dumps({'title': title, 'body': body, 'url': url})
    vapid_private_key = str(settings.VAPID_PRIVATE_KEY_PATH)
    claims = {'sub': f'mailto:{settings.VAPID_ADMIN_EMAIL}'}

    for sub in subs:
        try:
            webpush(
                subscription_info={
                    'endpoint': sub.endpoint,
                    'keys': {'p256dh': sub.p256dh, 'auth': sub.auth},
                },
                data=payload,
                vapid_private_key=vapid_private_key,
                vapid_claims=dict(claims),
            )
        except WebPushException as e:
            status = getattr(e.response, 'status_code', None)
            if status in (404, 410):
                sub.delete()  # subscription expired/revoked — stop trying
            else:
                logger.warning('push failed for %s: %s', user.get_username(), e)
        except Exception as e:
            logger.warning('push failed for %s: %s', user.get_username(), e)
