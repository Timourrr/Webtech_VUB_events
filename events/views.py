from functools import wraps

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.contrib.auth.views import redirect_to_login
from django.core.exceptions import PermissionDenied
from django.db.models import Count, Q
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.template.loader import render_to_string
from django.utils import timezone
from django.views.decorators.http import require_GET, require_POST

from .forms import CommentForm, EventFilterForm, EventForm
from . import weather
from .models import Attendance, Event


# ---------- helpers ----------

def host_required(view):
    """Only logged-in users with a host account may use this view."""
    @wraps(view)
    @login_required
    def wrapper(request, *args, **kwargs):
        if not request.user.is_host:
            raise PermissionDenied("Only hosts can do this.")
        return view(request, *args, **kwargs)
    return wrapper


def base_queryset():
    return Event.objects.select_related("host").annotate(going_count=Count("attendance", distinct=True))


def filter_events(params):
    """Apply the Discover filters to the queryset. Returns (form, queryset)."""
    form = EventFilterForm(params)
    events = base_queryset()
    if not form.is_valid():
        return form, events.filter(starts_at__gte=timezone.now())

    data = form.cleaned_data
    if not data["past"]:
        events = events.filter(starts_at__gte=timezone.now())
    if data["q"]:
        q = data["q"]
        events = events.filter(
            Q(title__icontains=q) | Q(description__icontains=q) | Q(location_name__icontains=q)
            | Q(address__icontains=q) | Q(host__username__icontains=q) | Q(host__first_name__icontains=q)
        )
    if data["category"]:
        events = events.filter(category=data["category"])
    if data["date_from"]:
        events = events.filter(starts_at__date__gte=data["date_from"])
    if data["date_to"]:
        events = events.filter(starts_at__date__lte=data["date_to"])
    if data["free"]:
        events = events.filter(price=0)
    return form, events


def serialize_event(event, request=None):
    url = event.get_absolute_url()
    return {
        "id": event.pk,
        "title": event.title,
        "category": event.category,
        "category_label": event.get_category_display(),
        "description": event.description,
        "starts_at": event.starts_at.isoformat(),
        "ends_at": event.ends_at.isoformat() if event.ends_at else None,
        "location_name": event.location_name,
        "address": event.address,
        "latitude": float(event.latitude),
        "longitude": float(event.longitude),
        "price": float(event.price),
        "capacity": event.capacity,
        "is_outdoor": event.is_outdoor,
        "going": getattr(event, "going_count", None),
        "host": event.host.display_name,
        "url": request.build_absolute_uri(url) if request else url,
    }


# ---------- pages ----------

def home(request):
    upcoming = base_queryset().filter(starts_at__gte=timezone.now())[:6]
    context = {"upcoming": upcoming}
    if request.user.is_authenticated and request.user.is_host:
        context["my_events"] = base_queryset().filter(host=request.user, starts_at__gte=timezone.now())[:3]
    return render(request, "events/home.html", context)


def event_list(request):
    form, events = filter_events(request.GET)
    events = list(events)

    # AJAX: the filter form re-renders only the list + map markers.
    if request.headers.get("x-requested-with") == "XMLHttpRequest":
        html = render_to_string("events/_event_grid.html", {"events": events}, request=request)
        return JsonResponse({
            "count": len(events),
            "html": html,
            "events": [serialize_event(e) for e in events],
            "errors": form.errors.get_json_data() if form.errors else {},
        })

    return render(request, "events/event_list.html", {
        "form": form,
        "events": events,
        "events_json": [serialize_event(e) for e in events],
    })


def event_detail(request, pk):
    event = get_object_or_404(base_queryset(), pk=pk)
    comment_form = CommentForm()

    if request.method == "POST":
        if not request.user.is_authenticated:
            return redirect_to_login(event.get_absolute_url())
        comment_form = CommentForm(request.POST)
        if comment_form.is_valid():
            comment = comment_form.save(commit=False)
            comment.event = event
            comment.author = request.user
            comment.save()
            messages.success(request, "Comment posted.")
            return redirect(f"{event.get_absolute_url()}#comments")
        # invalid → fall through and re-render with errors + the typed text

    is_going = request.user.is_authenticated and Attendance.objects.filter(user=request.user, event=event).exists()
    return render(request, "events/event_detail.html", {
        "event": event,
        "comments": event.comments.select_related("author"),
        "comment_form": comment_form,
        "is_going": is_going,
        "is_owner": request.user == event.host,
        "has_checked_in": request.user.is_authenticated and event.checkins.filter(user=request.user).exists(),
        "event_json": serialize_event(event),
    })


@require_POST
@login_required
def toggle_attendance(request, pk):
    event = get_object_or_404(Event, pk=pk)
    attendance = Attendance.objects.filter(user=request.user, event=event).first()
    error = None
    if attendance:
        attendance.delete()
        going = False
    elif event.is_full:
        going, error = False, "Sorry, this event is full."
    elif event.is_past:
        going, error = False, "This event already took place."
    else:
        Attendance.objects.create(user=request.user, event=event)
        going = True

    count = event.attendees.count()
    if request.headers.get("x-requested-with") == "XMLHttpRequest":
        return JsonResponse({"going": going, "count": count, "error": error}, status=400 if error else 200)
    if error:
        messages.error(request, error)
    return redirect(event)


@host_required
def event_create(request):
    if request.method == "POST":
        form = EventForm(request.POST)
        if form.is_valid():
            event = form.save(commit=False)
            event.host = request.user
            event.save()
            messages.success(request, "Your event is live!")
            return redirect(event)
    else:
        form = EventForm()
    return render(request, "events/event_form.html", {"form": form, "is_new": True})


@host_required
def event_edit(request, pk):
    event = get_object_or_404(Event, pk=pk)
    if event.host != request.user:
        raise PermissionDenied("You can only edit your own events.")
    if request.method == "POST":
        form = EventForm(request.POST, instance=event)
        if form.is_valid():
            form.save()
            messages.success(request, "Event updated.")
            return redirect(event)
    else:
        form = EventForm(instance=event)
    return render(request, "events/event_form.html", {"form": form, "is_new": False, "event": event})


# ---------- public REST API (publishes our content to third parties) ----------

@require_GET
def api_events(request):
    form, events = filter_events(request.GET)
    data = [serialize_event(e, request) for e in events]
    response = JsonResponse({"count": len(data), "results": data})
    response["Access-Control-Allow-Origin"] = "*"
    return response


@require_GET
def api_event_detail(request, pk):
    event = get_object_or_404(base_queryset(), pk=pk)
    response = JsonResponse(serialize_event(event, request))
    response["Access-Control-Allow-Origin"] = "*"
    return response


# ---------- weather (Open-Meteo web service) ----------

@require_GET
def api_weather(request):
    """Forecasts for a comma-separated list of event ids: /api/weather/?ids=1,2,3"""
    try:
        ids = [int(i) for i in request.GET.get("ids", "").split(",") if i.strip()][:50]
    except ValueError:
        return JsonResponse({"error": "ids must be numbers"}, status=400)
    events = Event.objects.filter(pk__in=ids)
    return JsonResponse({str(k): v for k, v in weather.forecasts(events).items()})


@require_GET
def api_event_weather(request, pk):
    event = get_object_or_404(Event, pk=pk)
    return JsonResponse(weather.forecasts([event])[event.pk])
