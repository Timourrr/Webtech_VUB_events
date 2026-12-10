from django.contrib import admin
from django.contrib.auth.admin import UserAdmin

from .models import Circle, OrganisationApplication, User


@admin.register(User)
class CustomUserAdmin(UserAdmin):
    list_display = ("username", "email", "account_type", "circle", "email_verified", "is_staff")
    list_filter = ("account_type", "email_verified", "is_staff")
    fieldsets = UserAdmin.fieldsets + (
        ("VUB Events", {"fields": ("account_type", "email_verified", "bio", "circle")}),
    )


@admin.register(OrganisationApplication)
class OrganisationApplicationAdmin(admin.ModelAdmin):
    """Backup only: site owners review organisations on /accounts/review/."""
    list_display = ("user", "kind", "status", "reviewed_by", "reviewed_at", "created_at")
    list_filter = ("status", "kind")


@admin.register(Circle)
class CircleAdmin(admin.ModelAdmin):
    list_display = ("short_name", "name", "color")
