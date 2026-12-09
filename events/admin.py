from django.contrib import admin

from .models import Attendance, Comment, Event


class AttendanceInline(admin.TabularInline):
    model = Attendance
    extra = 0


@admin.register(Event)
class EventAdmin(admin.ModelAdmin):
    list_display = ("title", "category", "host", "starts_at", "location_name", "price")
    list_filter = ("category", "starts_at")
    search_fields = ("title", "description", "location_name", "host__username")
    date_hierarchy = "starts_at"
    inlines = [AttendanceInline]


@admin.register(Comment)
class CommentAdmin(admin.ModelAdmin):
    list_display = ("event", "author", "parent", "created_at")
    search_fields = ("body", "author__username", "event__title")
    raw_id_fields = ("parent",)
