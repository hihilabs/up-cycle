import requests
from django.conf import settings

PRINTFUL_API_URL = "https://api.printful.com"

def _headers():
    return {
        "Authorization": f"Bearer {settings.PRINTFUL_API_TOKEN}",
        "X-PF-Store-Id": str(settings.PRINTFUL_STORE_ID),
        "Content-Type": "application/json",
    }

def get_products():
    r = requests.get(f"{PRINTFUL_API_URL}/store/products", headers=_headers())
    r.raise_for_status()
    return r.json()["result"]

def get_product(product_id):
    r = requests.get(f"{PRINTFUL_API_URL}/store/products/{product_id}", headers=_headers())
    r.raise_for_status()
    return r.json()["result"]

def create_order(order_data):
    r = requests.post(f"{PRINTFUL_API_URL}/orders", json=order_data, headers=_headers())
    r.raise_for_status()
    return r.json()["result"]
