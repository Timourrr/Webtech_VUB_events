from django.urls import path

from . import views

urlpatterns = [
    path("kringpunten/", views.leaderboard, name="leaderboard"),
    path("checkin/", views.checkin, name="checkin"),
    path("api/kringpunten/", views.api_league, name="api_league"),
]
