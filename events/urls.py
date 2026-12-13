from django.urls import path

from . import views

urlpatterns = [
    path("", views.home, name="home"),
    path("events/", views.event_list, name="event_list"),
    path("search/", views.search, name="search"),
    path("events/new/", views.event_create, name="event_create"),
    path("events/<int:pk>/", views.event_detail, name="event_detail"),
    path("events/<int:pk>/edit/", views.event_edit, name="event_edit"),
    path("events/<int:pk>/attend/", views.toggle_attendance, name="toggle_attendance"),
    path("api/events/", views.api_events, name="api_events"),
    path("api/events/<int:pk>/", views.api_event_detail, name="api_event_detail"),
    path("api/events/<int:pk>/comments/", views.api_event_comments, name="api_event_comments"),
    path("api/events/<int:pk>/weather/", views.api_event_weather, name="api_event_weather"),
    path("api/events/<int:pk>/route/", views.api_event_route, name="api_event_route"),
    path("api/geocode/", views.api_geocode, name="api_geocode"),
    path("api/weather/", views.api_weather, name="api_weather"),
]
