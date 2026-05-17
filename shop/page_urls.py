from django.urls import path
from . import views

urlpatterns = [
    path('shipping/', views.page_shipping, name='page-shipping'),
    path('faq/',      views.page_faq,      name='page-faq'),
    path('about/',    views.page_about,    name='page-about'),
    path('contact/',  views.page_contact,  name='page-contact'),
]
