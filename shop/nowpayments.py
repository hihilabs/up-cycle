"""
NOWPayments API integration.
Docs: https://documenter.getpostman.com/view/7907941/2s93JqTRWN
"""
import hmac
import hashlib
import json
import requests
from django.conf import settings

NOWPAYMENTS_API_URL = 'https://api.nowpayments.io/v1'


def _headers():
    return {
        'x-api-key':    settings.NOWPAYMENTS_API_KEY,
        'Content-Type': 'application/json',
    }


def get_estimated_price(amount_usd, currency='sol'):
    """Get estimated crypto amount for a USD price."""
    r = requests.get(
        f'{NOWPAYMENTS_API_URL}/estimate',
        params={'amount': amount_usd, 'currency_from': 'usd', 'currency_to': currency},
        headers=_headers(),
        timeout=15,
    )
    r.raise_for_status()
    return r.json().get('estimated_amount')


def create_payment(order, currency='sol'):
    """
    Create a NOWPayments payment.
    Returns dict with payment_id, pay_address, pay_amount, pay_currency.
    """
    payload = {
        'price_amount':    float(order.amount_usd),
        'price_currency':  'usd',
        'pay_currency':    currency,
        'order_id':        str(order.id),
        'order_description': f'Binsky Shop — {order.product.name if order.product else "Order"}',
        'ipn_callback_url': settings.NOWPAYMENTS_IPN_URL,
    }
    r = requests.post(f'{NOWPAYMENTS_API_URL}/payment',
                      json=payload, headers=_headers(), timeout=20)
    r.raise_for_status()
    return r.json()


def verify_ipn(payload_bytes, sig_header):
    """
    Verify NOWPayments IPN signature.
    They sign with HMAC-SHA512 using the IPN secret.
    """
    secret = settings.NOWPAYMENTS_IPN_SECRET.encode()
    # NOWPayments signs the sorted JSON body
    try:
        body = json.loads(payload_bytes)
        sorted_body = json.dumps(body, sort_keys=True, separators=(',', ':'))
    except Exception:
        sorted_body = payload_bytes.decode()
    expected = hmac.new(secret, sorted_body.encode(), hashlib.sha512).hexdigest()
    return hmac.compare_digest(expected, sig_header or '')


def get_payment_status(payment_id):
    r = requests.get(f'{NOWPAYMENTS_API_URL}/payment/{payment_id}',
                     headers=_headers(), timeout=15)
    r.raise_for_status()
    return r.json()
