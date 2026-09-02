from django.urls import path
from . import views

app_name = 'swap'

urlpatterns = [
    path('',                     views.board,               name='board'),
    path('wants/',               views.wants,               name='wants'),
    path('me/',                  views.mine,                name='mine'),
    path('garden/',              views.garden,              name='garden'),
    path('garden/add/',          views.add_garden_entry,    name='garden-add'),
    path('garden/<int:pk>/edit/',   views.edit_garden_entry,   name='garden-edit'),
    path('garden/<int:pk>/delete/', views.delete_garden_entry, name='garden-delete'),
    path('new/',                 views.new_listing,         name='new'),
    path('listings/<int:pk>-<slug:slug>/', views.listing_detail, name='listing'),
    path('listings/<int:pk>/edit/',       views.edit_listing,    name='listing-edit'),
    path('listings/<int:pk>/close/',      views.close_listing,   name='listing-close'),
    path('listings/<int:pk>/reopen/',     views.reopen_listing,  name='listing-reopen'),
    path('listings/<int:pk>/propose/',    views.propose_swap,    name='propose'),
    path('threads/<int:pk>/',        views.thread_detail,   name='thread'),
    path('threads/<int:pk>/accept/',  views.accept_thread,   name='thread-accept'),
    path('threads/<int:pk>/decline/', views.decline_thread,  name='thread-decline'),
    path('threads/<int:pk>/complete/', views.complete_thread, name='thread-complete'),
    path('threads/<int:pk>/cancel/',   views.cancel_thread,   name='thread-cancel'),
]