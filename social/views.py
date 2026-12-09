from collections import defaultdict

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST

from accounts.models import User
from events.models import Attendance
from events.views import base_queryset

from . import services
from .services import SocialError, can_have_friends

SEARCH_MIN_LENGTH = 2
SEARCH_RESULTS = 12


def _back(request, fallback_url):
    """After a button: go back to the page it was on (only pages of this site)."""
    next_url = request.POST.get("next", "")
    if url_has_allowed_host_and_scheme(next_url, allowed_hosts={request.get_host()}, require_https=request.is_secure()):
        return redirect(next_url)
    return redirect(fallback_url)


def _person(username):
    return get_object_or_404(User.objects.select_related("circle"), username=username, is_active=True)


# ---------- public pages ----------

def user_page(request, username):
    """Public page of a user. Students: friends count, and for friends also their friends and
    the events they're going to. Hosts: followers and the events they organise (always)."""
    person = _person(username)
    viewer = request.user
    now = timezone.now()
    is_self = viewer.is_authenticated and viewer.pk == person.pk
    events = base_queryset(viewer)
    context = {"person": person, "is_self": is_self}

    if person.is_host:
        context.update({
            "follower_count": person.followers.count(),
            "can_follow": can_have_friends(viewer),
            "is_following": services.is_following(viewer, person),
            "upcoming": events.filter(host=person, starts_at__gte=now),
            "past": events.filter(host=person, starts_at__lt=now).order_by("-starts_at")[:6],
        })
        return render(request, "social/user_page.html", context)

    friend_ids = services.friend_ids(person)
    state = services.friend_state(viewer, person) if can_have_friends(viewer) else None
    can_see_more = is_self or state == "friends"
    context.update({
        "friend_count": len(friend_ids),
        "friend_state": state,
        "can_see_more": can_see_more,
    })
    if can_see_more:
        context["friends"] = User.objects.filter(pk__in=friend_ids).select_related("circle").order_by("username")
        context["going"] = events.filter(
            starts_at__gte=now, pk__in=Attendance.objects.filter(user=person).values("event_id"),
        )
    return render(request, "social/user_page.html", context)


# ---------- friend and follow buttons (POST) ----------

@require_POST
@login_required
def friend_add(request, username):
    other = _person(username)
    try:
        result = services.send_friend_request(request.user, other)
    except SocialError as error:
        messages.error(request, str(error))
    else:
        messages.success(request, {
            "sent": f"Friend request sent to {other.display_name}.",
            "accepted": f"You and {other.display_name} are friends now.",
            "friends": f"You're already friends with {other.display_name}.",
        }[result])
    return _back(request, other.get_absolute_url())


@require_POST
@login_required
def friend_remove(request, username):
    other = _person(username)
    before = services.remove_friendship(request.user, other)
    text = {
        "friends": f"You removed {other.display_name} from your friends.",
        "sent": "Friend request cancelled.",
        "received": "Friend request declined.",
    }.get(before)
    if text:
        messages.success(request, text)
    return _back(request, other.get_absolute_url())


@require_POST
@login_required
def follow_toggle(request, username):
    host = _person(username)
    try:
        following = services.toggle_follow(request.user, host)
    except SocialError as error:
        messages.error(request, str(error))
    else:
        messages.success(request, f"You follow {host.display_name} now." if following
                         else f"You unfollowed {host.display_name}.")
    return _back(request, host.get_absolute_url())


# ---------- My connections ----------

@login_required
def connections(request):
    """Friend requests, finding people, and two tabs: events friends go to / events of followed hosts."""
    user = request.user
    if not can_have_friends(user):
        messages.info(request, "Host accounts don't have friends: students follow you instead.")
        return redirect(user.get_absolute_url())

    tab = request.GET.get("tab", "friends")
    if tab not in ("friends", "hosts"):
        tab = "friends"
    now = timezone.now()
    friend_ids = services.friend_ids(user)
    hosts = services.followed_hosts(user)

    upcoming = base_queryset(user).filter(starts_at__gte=now)
    friends_events = upcoming.filter(pk__in=Attendance.objects.filter(user_id__in=friend_ids).values("event_id"))
    hosts_events = upcoming.filter(host__in=hosts)

    if tab == "friends":
        events = list(friends_events)
        # Which friends go to each event (shown under the card)
        going = defaultdict(list)
        for attendance in (Attendance.objects.filter(user_id__in=friend_ids, event__in=events)
                           .select_related("user").order_by("user__username")):
            going[attendance.event_id].append(attendance.user)
        for event in events:
            event.friends = going[event.pk]
    else:
        events = list(hosts_events)

    return render(request, "social/connections.html", {
        "tab": tab,
        "events": events,
        "tab_counts": {"friends": friends_events.count(), "hosts": hosts_events.count()},
        "friends": User.objects.filter(pk__in=friend_ids).order_by("username"),
        "hosts": hosts,
        "incoming": services.incoming_requests(user),
        "outgoing": services.outgoing_requests(user),
        **_search(request, user),
    })


def _search(request, user):
    """'Find people' box: students to add as friends and hosts to follow."""
    query = request.GET.get("q", "").strip()[:50]
    results = []
    if len(query) >= SEARCH_MIN_LENGTH:
        people = (services.active_people().exclude(pk=user.pk)
                  .filter(Q(username__icontains=query) | Q(first_name__icontains=query) | Q(last_name__icontains=query))
                  .order_by("account_type", "username")[:SEARCH_RESULTS])
        for person in people:
            if person.is_host:
                results.append({"person": person, "following": services.is_following(user, person)})
            else:
                results.append({"person": person, "state": services.friend_state(user, person)})
    return {"query": query, "results": results, "search_too_short": 0 < len(query) < SEARCH_MIN_LENGTH}
