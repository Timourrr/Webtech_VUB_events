from django.contrib import messages
from django.contrib.auth.views import redirect_to_login
from django.core.exceptions import PermissionDenied
from django.db.models import Count, Prefetch, Q
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.template.defaultfilters import floatformat
from django.template.loader import render_to_string
from django.utils import formats, timezone
from django.utils.text import Truncator
from django.views.decorators.http import require_GET, require_POST

from accounts.decorators import host_required, not_active_reason, participant_required
from accounts.models import User
from social.services import active_people, can_have_friends, followed_hosts, friend_ids, with_friends_going

from .forms import CommentForm, EventFilterForm, EventForm
from . import routing, weather
from .models import Attendance, Comment, Event


# ---------- helpers ----------

def base_queryset(user=None):
    """Events with `going_count`, and `friends_going` for the given user (0 without friends)."""
    events = Event.objects.select_related("host").annotate(going_count=Count("attendance", distinct=True))
    # Django ignores Meta.ordering in queries with Count(), so sort explicitly (soonest first)
    return with_friends_going(events, user).order_by("starts_at")


def filter_events(params, user=None):
    """Apply the Discover filters to the queryset. Returns (form, queryset)."""
    form = EventFilterForm(params)
    events = base_queryset(user)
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


SEARCH_MIN_LENGTH = 2


def name_matches(query, *fields):
    """Every word of the query is in one of the fields (case ignored).
    The words glued together count too, so "info groep" also finds "InfoGroep"."""
    words = query.split()
    every_word = Q()
    for word in words:
        in_a_field = Q()
        for field in fields:
            in_a_field |= Q(**{f"{field}__icontains": word})
        every_word &= in_a_field
    glued = Q()
    for field in fields:
        glued |= Q(**{f"{field}__icontains": "".join(words)})
    return every_word | glued


def share_info(event, request):
    """Texts for the share menu and for the link preview (the og: tags in base.html)
    that WhatsApp, X, Instagram DMs, Messenger, Teams... show when someone pastes the link."""
    date = formats.date_format(timezone.localtime(event.starts_at), "D j M Y, H:i")
    price = "Free" if event.is_free else f"€{floatformat(event.price, -2)}"
    details = f"📅 {date} · 📍 {event.location_name} · 🎟️ {price} · By {event.host.display_name}"
    return {
        "share_title": event.title,
        "share_description": f"{details}. {Truncator(event.description).chars(160)}",
        "share_url": request.build_absolute_uri(event.get_absolute_url()),
        "share_text": f"{event.title} · {date} · {event.location_name}",
    }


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


def serialize_comment(comment):
    """A comment for the API, with its replies (oldest first) when it's a top comment."""
    data = {
        "id": comment.pk,
        "author": comment.author.display_name,
        "author_username": comment.author.username,
        "body": comment.body,
        "created_at": comment.created_at.isoformat(),
    }
    if comment.parent_id is None:
        data["replies"] = [serialize_comment(r) for r in comment.replies.all()]
    return data


def event_comments(event):
    """Top comments of an event (newest first), with their replies and authors in 2 queries."""
    replies = Prefetch("replies", queryset=Comment.objects.select_related("author").order_by("created_at"))
    comments = event.comments.filter(parent=None).select_related("author").prefetch_related(replies)
    return [serialize_comment(c) for c in comments.order_by("-created_at")]


# ---------- pages ----------

def home(request):
    upcoming = base_queryset(request.user).filter(starts_at__gte=timezone.now())[:6]
    context = {"upcoming": upcoming}
    if request.user.is_authenticated and request.user.is_host:
        context["my_events"] = base_queryset().filter(host=request.user, starts_at__gte=timezone.now())[:3]
    return render(request, "events/home.html", context)


def event_list(request):
    form, events = filter_events(request.GET, request.user)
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


@require_GET
def search(request):
    """The search bar in the top bar: upcoming events by title or host name, and host accounts by name."""
    query = " ".join(request.GET.get("q", "").split())[:80]
    context = {"query": query, "too_short": 0 < len(query) < SEARCH_MIN_LENGTH, "hosts": [], "events": []}
    if len(query) < SEARCH_MIN_LENGTH:
        return render(request, "events/search.html", context)

    now = timezone.now()
    # Only hosts that passed their check, like "Find people" on My connections
    hosts = list(
        active_people().filter(account_type=User.AccountType.HOST)
        .filter(name_matches(query, "first_name", "username"))
        .annotate(upcoming_count=Count("hosted_events", filter=Q(hosted_events__starts_at__gte=now), distinct=True))
        .order_by("first_name", "username")[:12]
    )
    following = set(followed_hosts(request.user).values_list("pk", flat=True)) if can_have_friends(request.user) else set()
    for host in hosts:
        host.is_followed = host.pk in following  # not "following": that's User's own follows relation

    context.update({
        "hosts": hosts,
        "can_follow": can_have_friends(request.user),
        "events": list(
            base_queryset(request.user).filter(starts_at__gte=now)
            .filter(name_matches(query, "title", "host__first_name", "host__username"))[:30]
        ),
    })
    return render(request, "events/search.html", context)


def event_detail(request, pk):
    # organisation_application: for the host's ✔ (User.is_verified)
    event = get_object_or_404(base_queryset().select_related("host__organisation_application"), pk=pk)
    comment_form = CommentForm(event=event)
    reply_form, reply_to_id = None, None

    if request.method == "POST":
        if not request.user.is_authenticated:
            return redirect_to_login(event.get_absolute_url())
        if not request.user.can_participate:
            messages.error(request, not_active_reason(request.user))
            return redirect(event)
        form = CommentForm(request.POST, event=event)
        if form.is_valid():
            comment = form.save(commit=False)
            comment.event = event
            comment.author = request.user
            comment.parent = form.cleaned_data["reply_to"]
            comment.save()
            messages.success(request, "Reply posted." if comment.parent else "Comment posted.")
            return redirect(f"{event.get_absolute_url()}#comment-{comment.pk}")
        if "reply_to" in form.errors:
            messages.error(request, form.errors["reply_to"][0])
            return redirect(f"{event.get_absolute_url()}#comments")
        # Invalid text: show the form again with the error and what was typed
        if request.POST.get("reply_to"):
            reply_form, reply_to_id = form, int(request.POST["reply_to"])
        else:
            comment_form = form

    is_going = request.user.is_authenticated and Attendance.objects.filter(user=request.user, event=event).exists()
    # Top comments, newest first; their replies oldest first, like a conversation
    comments = (event.comments.filter(parent=None).select_related("author")
                .prefetch_related(Prefetch("replies", queryset=Comment.objects.select_related("author").order_by("created_at"))))
    ids = friend_ids(request.user)
    return render(request, "events/event_detail.html", {
        "event": event,
        "comments": comments,
        "comment_count": event.comments.count(),
        "comment_form": comment_form,
        "reply_form": reply_form,
        "reply_to_id": reply_to_id,
        "show_friends": can_have_friends(request.user),
        "friends_going": list(User.objects.filter(pk__in=ids, attending_events=event).order_by("username")) if ids else [],
        "is_going": is_going,
        "is_owner": request.user == event.host,
        "has_checked_in": request.user.is_authenticated and event.checkins.filter(user=request.user).exists(),
        "event_json": serialize_event(event),
        **share_info(event, request),
    })


@require_POST
@participant_required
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
    """One event, with its comments and their replies (the user-generated content of the event)."""
    event = get_object_or_404(base_queryset(), pk=pk)
    comments = event_comments(event)
    data = {**serialize_event(event, request), "comment_count": count_comments(comments), "comments": comments}
    response = JsonResponse(data)
    response["Access-Control-Allow-Origin"] = "*"
    return response


@require_GET
def api_event_comments(request, pk):
    """Only the comments of one event: /api/events/1/comments/"""
    event = get_object_or_404(Event, pk=pk)
    comments = event_comments(event)
    response = JsonResponse({"event": event.pk, "count": count_comments(comments), "results": comments})
    response["Access-Control-Allow-Origin"] = "*"
    return response


def count_comments(comments):
    """Top comments + all their replies."""
    return len(comments) + sum(len(c["replies"]) for c in comments)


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


@require_GET
def api_event_route(request, pk):
    """Route to an event inside our map: /api/events/1/route/?from=50.8225,4.3955&mode=foot|bike|car"""
    event = get_object_or_404(Event, pk=pk)
    start = routing.parse_point(request.GET.get("from", ""))
    mode = request.GET.get("mode", "foot")
    if start is None:
        return JsonResponse({"status": "error", "error": "from must be a position like 50.8225,4.3955"}, status=400)
    if mode not in routing.MODES:
        return JsonResponse({"status": "error", "error": f"mode must be one of: {', '.join(routing.MODES)}"}, status=400)
    end = (float(event.latitude), float(event.longitude))
    if routing.distance_km(start, end) > routing.MAX_DISTANCE_KM:
        return JsonResponse({"status": "error", "error": "That start point is too far from the event."}, status=400)

    result = routing.route(start, end, mode, destination=event.location_name)
    return JsonResponse(result, status=503 if result["status"] == "unavailable" else 200)


@require_GET
def api_geocode(request):
    """A typed start address → places: /api/geocode/?q=Flagey"""
    query = " ".join(request.GET.get("q", "").split())[:120]
    if len(query) < 3:
        return JsonResponse({"status": "error", "error": "Type at least 3 characters."}, status=400)
    places = routing.geocode(query)
    if places is None:
        return JsonResponse({"status": "unavailable", "results": []}, status=503)
    return JsonResponse({"status": "ok", "results": places})
