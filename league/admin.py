from django.contrib import admin

from .models import CheckIn


@admin.register(CheckIn)
class CheckInAdmin(admin.ModelAdmin):
    list_display = ("user", "event", "circle", "points", "created_at")
    list_filter = ("circle",)
    search_fields = ("user__username", "event__title")
