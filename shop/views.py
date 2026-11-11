import json
import logging

from django.conf import settings
from django.http import JsonResponse, HttpResponse
from django.shortcuts import render, get_object_or_404, redirect
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_POST

from .models import Product, ProductVariant, Order
from .printful import create_order as printful_create_order

logger = logging.getLogger(__name__)


# ── Storefront ────────────────────────────────────────────────────────────────

def index(request):
    products = Product.objects.filter(
        is_active=True,
        brand__in=[Product.BRAND_SS, Product.BRAND_ALL],
    )
    return render(request, 'shop/index.html', {'products': products})


def app_shop_tab(request):
    """Shop tab inside the app shell — a simple card grid linking into the
    existing (unchanged) product detail/checkout flow below."""
    products = Product.objects.filter(
        is_active=True,
        brand__in=[Product.BRAND_SS, Product.BRAND_ALL],
    )
    return render(request, 'shop/app_shop.html', {'products': products, 'active_tab': 'shop'})


def detail(request, printful_id):
    product  = get_object_or_404(Product, printful_id=printful_id, is_active=True)
    variants = list(product.variants.filter(in_stock=True).order_by('name'))
    currencies = [('sol', 'SOL'), ('usdc', 'USDC'), ('eth', 'ETH'), ('btc', 'BTC')]
    return render(request, 'shop/detail.html', {
        'product':    product,
        'variants':   variants,
        'currencies': currencies,
    })


# ── Checkout ──────────────────────────────────────────────────────────────────

def checkout(request, printful_id):
    """
    GET  → show checkout form
    POST → collect shipping info + payment choice → route to processor
    """
    product = get_object_or_404(Product, printful_id=printful_id, is_active=True)

    variants = list(product.variants.filter(in_stock=True).order_by('name'))

    if request.method == 'GET':
        preselect = request.GET.get('variant_id', '')
        return render(request, 'shop/checkout.html', {
            'product':    product,
            'variants':   variants,
            'preselect':  preselect,
        })

    # ── Build order from form ──
    raw_variant = request.POST.get('variant_id', '')
    try:
        selected_variant_id = int(raw_variant)
    except (TypeError, ValueError):
        selected_variant_id = None

    order = Order(
        product             = product,
        quantity            = int(request.POST.get('quantity', 1)),
        amount_usd          = product.price_usdt,
        selected_variant_id = selected_variant_id,
        shipping_name       = request.POST.get('name', '').strip(),
        email               = request.POST.get('email', '').strip(),
        shipping_address    = request.POST.get('address', '').strip(),
        shipping_city       = request.POST.get('city', '').strip(),
        shipping_state      = request.POST.get('state', '').strip(),
        shipping_zip        = request.POST.get('zip', '').strip(),
        shipping_country    = request.POST.get('country', 'US').strip(),
        payment_method      = request.POST.get('payment_method', Order.PAYMENT_CARD),
    )
    order.save()

    if order.payment_method == Order.PAYMENT_CRYPTO:
        currency = request.POST.get('crypto_currency', 'sol')
        return redirect(f'/shop/pay/crypto/{order.id}/?currency={currency}')
    else:
        return redirect('shop-card-pay', order_id=order.id)


# ── Card payment (Helcim) ─────────────────────────────────────────────────────
#
# Helcim HelcimPay hosted checkout flow:
#   1. We create a checkout session → get checkoutToken
#   2. Redirect customer to https://checkout.helcim.com/{token}
#   3. Helcim redirects back to our checkoutUri with query params:
#        ?transactionId=X&approvalCode=Y&customerCode=Z
#   4. helcim_return() reads those params, marks order paid, submits to Printful
#
# No webhook URL needed in the Helcim dashboard.

def card_pay(request, order_id):
    order = get_object_or_404(Order, id=order_id, status=Order.STATUS_PENDING)
    helcim_enabled = bool(getattr(settings, 'HELCIM_API_TOKEN', ''))

    if not helcim_enabled:
        return render(request, 'shop/payment_unavailable.html', {
            'reason': 'Card payments are not yet configured.',
            'order':  order,
        })

    try:
        from .helcim import create_checkout_session
        # Helcim will redirect back here with transaction params
        return_url = request.build_absolute_uri(f'/shop/pay/card/{order.id}/return/')
        token, checkout_url = create_checkout_session(order, return_url, return_url)
        order.helcim_checkout_token = token
        order.save(update_fields=['helcim_checkout_token'])
        return redirect(checkout_url)
    except Exception as exc:
        logger.error('Helcim checkout failed for order %s: %s', order_id, exc)
        return render(request, 'shop/payment_unavailable.html', {
            'reason': 'Card checkout is temporarily unavailable. Please try crypto.',
            'order':  order,
        })


def helcim_return(request, order_id):
    """
    Helcim redirects here after payment attempt.
    Params: transactionId, approvalCode, customerCode, transactionType, amount
    """
    order = get_object_or_404(Order, id=order_id)

    transaction_id = request.GET.get('transactionId', '')
    approval_code  = request.GET.get('approvalCode', '')

    if order.status == Order.STATUS_PENDING and (transaction_id or approval_code):
        order.helcim_transaction_id = transaction_id
        order.status = Order.STATUS_PAID
        order.save(update_fields=['helcim_transaction_id', 'status'])
        _submit_printful_order(order)
        logger.info('Helcim return: order #%s paid, txn %s', order_id, transaction_id)

    return redirect('shop-order-confirm', order_id=order.id)


# ── Crypto payment (NOWPayments) ──────────────────────────────────────────────

def crypto_pay(request, order_id):
    order = get_object_or_404(Order, id=order_id, status=Order.STATUS_PENDING)
    nowpay_enabled = bool(getattr(settings, 'NOWPAYMENTS_API_KEY', ''))

    if not nowpay_enabled:
        return render(request, 'shop/payment_unavailable.html', {
            'reason': 'Crypto payments are not yet configured.',
            'order':  order,
        })

    currency = request.GET.get('currency', 'sol')

    try:
        from .nowpayments import create_payment
        result = create_payment(order, currency=currency)
        order.nowpayments_payment_id   = result.get('payment_id', '')
        order.nowpayments_pay_address  = result.get('pay_address', '')
        order.nowpayments_pay_amount   = str(result.get('pay_amount', ''))
        order.nowpayments_pay_currency = result.get('pay_currency', currency).upper()
        order.save(update_fields=[
            'nowpayments_payment_id', 'nowpayments_pay_address',
            'nowpayments_pay_amount', 'nowpayments_pay_currency',
        ])
    except Exception as exc:
        logger.error('NOWPayments create failed for order %s: %s', order_id, exc)
        order.nowpayments_pay_address  = ''
        order.nowpayments_pay_amount   = ''
        order.nowpayments_pay_currency = currency.upper()

    currencies = [('sol', 'SOL'), ('usdc', 'USDC'), ('eth', 'ETH'), ('btc', 'BTC')]
    return render(request, 'shop/crypto_pay.html', {
        'order':      order,
        'currencies': currencies,
        'selected':   currency,
    })


def crypto_status(request, order_id):
    """AJAX polling endpoint — returns current payment status."""
    order = get_object_or_404(Order, id=order_id)
    if order.nowpayments_payment_id:
        try:
            from .nowpayments import get_payment_status
            data   = get_payment_status(order.nowpayments_payment_id)
            status = data.get('payment_status', '')
            if status in ('finished', 'confirmed') and order.status == Order.STATUS_PENDING:
                order.status = Order.STATUS_PAID
                order.save(update_fields=['status'])
                _submit_printful_order(order)
        except Exception as exc:
            logger.warning('NOWPayments status poll failed: %s', exc)
    return JsonResponse({'status': order.status, 'paid': order.status != Order.STATUS_PENDING})


# ── Order confirmation ────────────────────────────────────────────────────────

def order_confirm(request, order_id):
    order = get_object_or_404(Order, id=order_id)
    return render(request, 'shop/order_confirm.html', {'order': order})


# ── Webhooks ──────────────────────────────────────────────────────────────────

@csrf_exempt
@require_POST
def nowpayments_ipn(request):
    """NOWPayments IPN callback."""
    body = request.body
    sig  = request.headers.get('x-nowpayments-sig', '')

    try:
        from .nowpayments import verify_ipn
        if not verify_ipn(body, sig):
            logger.warning('NOWPayments IPN: invalid signature')
            return HttpResponse(status=400)
    except Exception:
        pass  # skip in dev

    try:
        data       = json.loads(body)
        payment_id = str(data.get('payment_id', ''))
        status     = data.get('payment_status', '')

        order = Order.objects.filter(nowpayments_payment_id=payment_id).first()
        if not order:
            return HttpResponse(status=404)

        if status in ('finished', 'confirmed') and order.status == Order.STATUS_PENDING:
            order.status = Order.STATUS_PAID
            order.save(update_fields=['status'])
            _submit_printful_order(order)
        elif status in ('failed', 'refunded', 'expired'):
            order.status = Order.STATUS_FAILED
            order.save(update_fields=['status'])
    except Exception as exc:
        logger.error('NOWPayments IPN error: %s', exc)
        return HttpResponse(status=500)

    return HttpResponse(status=200)


# ── Internal: create Printful order on payment ───────────────────────────────

def _submit_printful_order(order):
    """Create a Printful order after a successful payment."""
    if order.printful_order_id:
        return  # already submitted
    if not order.product:
        return

    try:
        # Prefer the variant the customer selected; fall back to first sync_variant
        variant_id = None
        if order.selected_variant_id:
            pv = ProductVariant.objects.filter(
                sync_variant_id=order.selected_variant_id
            ).first()
            if pv:
                variant_id = pv.printful_variant_id

        if not variant_id:
            from .printful import get_product as pf_get_product
            detail     = pf_get_product(order.product.printful_id)
            raw_vars   = detail.get('sync_variants', [])
            if not raw_vars:
                logger.error('No variants for product %s', order.product.printful_id)
                return
            variant_id = raw_vars[0]['variant_id']

        order_data = {
            'recipient': {
                'name':         order.shipping_name,
                'email':        order.email,
                'address1':     order.shipping_address,
                'city':         order.shipping_city,
                'state_code':   order.shipping_state,
                'country_code': order.shipping_country,
                'zip':          order.shipping_zip,
            },
            'items': [{
                'variant_id': variant_id,
                'quantity':   order.quantity,
            }],
            'retail_costs': {
                'currency':  'USD',
                'subtotal':  str(order.amount_usd),
                'total':     str(order.amount_usd),
            },
        }
        result = printful_create_order(order_data)
        order.printful_order_id = str(result.get('id', ''))
        order.status = Order.STATUS_CONFIRMED
        order.save(update_fields=['printful_order_id', 'status'])
        logger.info('Printful order %s created for order #%s',
                    order.printful_order_id, order.id)
    except Exception as exc:
        logger.error('Printful order creation failed for #%s: %s', order.id, exc)


# ── Static pages ──────────────────────────────────────────────────────────────

def home(request):
    """Front door. Members go straight to the Swap board — that is what the
    site is for. Signed-out visitors get the welcome page instead: the board
    is @login_required, so sending them there would bounce them into a login
    form without ever explaining what they were signing in to."""
    if request.user.is_authenticated:
        return redirect('swap:board')
    return render(request, 'pages/welcome.html')


def page_help(request):
    """One Help page, replacing the separate shipping / FAQ / about / contact
    pages. Those were four shop-centric pages on a site whose purpose is the
    Swap — all nine old FAQ entries were about orders and none about swapping."""
    return render(request, 'pages/help.html')


# The four old info URLs are kept as permanent redirects so existing links,
# bookmarks and search results still land somewhere useful.
def page_shipping(request):
    return redirect('page-help', permanent=True)

def page_faq(request):
    return redirect('page-help', permanent=True)

def page_about(request):
    return redirect('page-help', permanent=True)

def page_contact(request):
    return redirect('page-help', permanent=True)
