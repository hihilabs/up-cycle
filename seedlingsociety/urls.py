from django.contrib import admin
from django.urls import path, include
from django.conf import settings
from django.conf.urls.static import static
from django.views.generic import TemplateView

from shop import views as shop_views

urlpatterns = [
    path('admin/', admin.site.urls),
    path('account/', include('accounts.urls')),
    path('swap/', include('swap.urls')),
    path('pages/', include('shop.page_urls')),
    path('shop/', include('shop.urls')),
    # Shop tab of the app shell — a simple card grid, separate from the full
    # storefront pages at /shop/ so checkout/payment flows stay untouched.
    path('app/shop/', shop_views.app_shop_tab, name='shop-tab'),
    # Root scope required for push to work across the whole app — /static/sw.js
    # would only ever control requests under /static/.
    path('sw.js', TemplateView.as_view(template_name='sw.js', content_type='application/javascript'),
         name='service-worker'),
    # Root is the front door, not the storefront. shop.urls used to be
    # included here as well as at /shop/, which registered every shop URL
    # name twice and made {% url 'shop' %} resolve to '/'.
    path('', shop_views.home, name='home'),
] + static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
