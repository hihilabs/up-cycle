from django.urls import path
from . import views

urlpatterns = [
    path('',                                    views.index,          name='shop'),
    path('<int:printful_id>/',                  views.detail,         name='product-detail'),
    path('<int:printful_id>/checkout/',         views.checkout,       name='shop-checkout'),
    # Card (Helcim) — redirect to hosted checkout, return lands here
    path('pay/card/<int:order_id>/',            views.card_pay,       name='shop-card-pay'),
    path('pay/card/<int:order_id>/return/',     views.helcim_return,  name='shop-card-return'),
    # Crypto (NOWPayments)
    path('pay/crypto/<int:order_id>/',          views.crypto_pay,     name='shop-crypto-pay'),
    path('pay/crypto/<int:order_id>/status/',   views.crypto_status,  name='shop-crypto-status'),
    # Confirmation
    path('order/<int:order_id>/confirm/',       views.order_confirm,  name='shop-order-confirm'),
    # NOWPayments IPN webhook (no CSRF)
    path('webhooks/nowpayments/',               views.nowpayments_ipn, name='shop-webhook-nowpayments'),
]
