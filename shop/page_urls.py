from django.urls import path
from . import views

urlpatterns = [
    path('help/',     views.page_help,     name='page-help'),
    path('shipping/', views.page_shipping, name='page-shipping'),
    path('faq/',      views.page_faq,      name='page-faq'),
    path('about/',    views.page_about,    name='page-about'),
    path('contact/',  views.page_contact,  name='page-contact'),
]
