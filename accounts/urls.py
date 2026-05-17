from django.urls import path
from . import views

urlpatterns = [
    path('',           views.dashboard_view, name='account-dashboard'),
    path('login/',     views.login_view,     name='account-login'),
    path('logout/',    views.logout_view,    name='account-logout'),
    path('register/',  views.register_view,  name='account-register'),
    path('profile/',   views.profile_view,   name='account-profile'),
]
