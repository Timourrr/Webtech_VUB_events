from django.urls import path

from . import views

urlpatterns = [
    path("connections/", views.connections, name="connections"),
    path("users/<str:username>/", views.user_page, name="user_page"),
    path("users/<str:username>/friend/", views.friend_add, name="friend_add"),
    path("users/<str:username>/unfriend/", views.friend_remove, name="friend_remove"),
    path("users/<str:username>/follow/", views.follow_toggle, name="follow_toggle"),
]
