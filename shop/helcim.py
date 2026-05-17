"""
Helcim Hosted Checkout integration.
Docs: https://devdocs.helcim.com/reference/create-checkout-session
"""
import hmac
import hashlib
import requests
from django.conf import settings

HELCIM_API_URL = 'https://api.helcim.com/v2'


def _headers():
    return {
        'api-token':    settings.HELCIM_API_TOKEN,
        'Content-Type': 'application/json',
        'Accept':       'application/json',
    }


def create_checkout_session(order, success_url, cancel_url):
    """
    Create a Helcim Hosted Checkout session.
    Returns the checkoutToken and the redirect URL.
    """
    payload = {
        'paymentType':   'purchase',
        'amount':        float(order.amount_usd),
        'currency':      'USD',
        'customerCode':  str(order.id),
        'invoiceNumber': f'BNS-{order.id}',
        'checkoutUri':   success_url,
        'billing': {
            'name':    order.shipping_name,
            'email':   order.email,
            'street1': order.shipping_address,
            'city':    order.shipping_city,
            'province': order.shipping_state,
            'postalCode': order.shipping_zip,
            'country': order.shipping_country,
        },
        'shipping': {
            'name':    order.shipping_name,
            'street1': order.shipping_address,
            'city':    order.shipping_city,
            'province': order.shipping_state,
            'postalCode': order.shipping_zip,
            'country': order.shipping_country,
        },
    }
    r = requests.post(f'{HELCIM_API_URL}/helcim-pay/initialize',
                      json=payload, headers=_headers(), timeout=20)
    r.raise_for_status()
    data = r.json()
    token = data.get('checkoutToken', '')
    return token, f'https://checkout.helcim.com/{token}'


def verify_webhook(payload_bytes, signature_header):
    """Verify Helcim webhook HMAC-SHA256 signature."""
    secret = settings.HELCIM_WEBHOOK_SECRET.encode()
    expected = hmac.new(secret, payload_bytes, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, signature_header or '')
