"""
URL configuration for config project.

The `urlpatterns` list routes URLs to views. For more information please see:
    https://docs.djangoproject.com/en/4.2/topics/http/urls/
Examples:
Function views
    1. Add an import:  from my_app import views
    2. Add a URL to urlpatterns:  path('', views.home, name='home')
Class-based views
    1. Add an import:  from other_app.views import Home
    2. Add a URL to urlpatterns:  path('', Home.as_view(), name='home')
Including another URLconf
    1. Import the include() function: from django.urls import include, path
    2. Add a URL to urlpatterns:  path('blog/', include('blog.urls'))
"""
from django.contrib import admin
from django.shortcuts import redirect
from django.templatetags.static import static
from django.urls import path, include


def favicon(request):
    """Browsers ask for /favicon.ico on every site, also on pages without our <head> (like the admin)."""
    return redirect(static("favicon/favicon.ico"))


urlpatterns = [
    path("favicon.ico", favicon),
    path('admin/', admin.site.urls),
    path("", include("events.urls")),
    path("accounts/", include("accounts.urls")),
    path("", include("league.urls")),
    path("", include("social.urls")),
]
