from django.urls import path
from . import views

urlpatterns = [
    path('',              views.dashboard_view,     name='account-dashboard'),
    path('login/',        views.login_view,         name='account-login'),
    path('login/verify/', views.verify_view,        name='account-verify'),
    path('login/resend/', views.resend_code_view,   name='account-resend'),
    path('login/finish/', views.finish_setup_view,  name='account-finish-setup'),
    path('logout/',       views.logout_view,        name='account-logout'),
    path('push/subscribe/', views.push_subscribe_view, name='account-push-subscribe'),
    path('profile/',      views.profile_view,       name='account-profile'),
    path('invite/',       views.invite_view,        name='account-invite'),
]
