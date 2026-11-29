from django.contrib import admin
from django.contrib.auth.admin import UserAdmin

from .models import Circle, User


@admin.register(User)
class CustomUserAdmin(UserAdmin):
    list_display = ("username", "email", "account_type", "circle", "is_verified", "is_staff")
    list_filter = ("account_type", "is_verified", "is_staff")
    fieldsets = UserAdmin.fieldsets + (
        ("VUB Events", {"fields": ("account_type", "is_verified", "bio", "circle")}),
    )


@admin.register(Circle)
class CircleAdmin(admin.ModelAdmin):
    list_display = ("short_name", "name", "color")
