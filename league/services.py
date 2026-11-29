"""Kringpunten game rules: checking in, scoring, the leaderboard and venue ownership."""
from collections import defaultdict
from datetime import date

from django.db import IntegrityError, transaction
from django.db.models import Count, Sum
from django.utils import timezone

from accounts.models import Circle
from events.models import Attendance, Event

from .models import NEW_VENUE_BONUS, OTHER_CIRCLE_BONUS, POINTS_PER_CHECKIN, CheckIn


class CheckInError(Exception):
    pass


def semester_start(today=None):
    """Academic semesters at VUB: Sep–Jan and Feb–Aug."""
    today = today or timezone.localdate()
    if today.month >= 9:
        return date(today.year, 9, 1)
    if today.month == 1:
        return date(today.year - 1, 9, 1)
    return date(today.year, 2, 1)


def semester_checkins():
    return CheckIn.objects.filter(created_at__date__gte=semester_start())


def find_open_event(code):
    code = (code or "").strip().upper()
    event = Event.objects.select_related("host").filter(checkin_code=code).first()
    if event is None:
        raise CheckInError("That code doesn't exist. Check the screen at the event again.")
    if not event.checkin_open:
        if timezone.now() < event.checkin_opens_at:
            raise CheckInError("Check-in for this event hasn't opened yet (it opens 1 hour before the start).")
        raise CheckInError("Check-in for this event is closed.")
    return event


def calculate_points(user, event):
    points = POINTS_PER_CHECKIN
    if not CheckIn.objects.filter(user=user, event__location_name__iexact=event.location_name).exists():
        points += NEW_VENUE_BONUS
    host_circle = event.host.circle_id
    if user.circle_id and host_circle and host_circle != user.circle_id:
        points += OTHER_CIRCLE_BONUS
    return points


def check_in(user, code):
    """Validate the code and award points. Returns the CheckIn."""
    if user.is_host:
        raise CheckInError("Host accounts can't collect Kringpunten. Use your personal student account.")
    event = find_open_event(code)
    if event.host_id == user.pk:
        raise CheckInError("You can't check in at your own event.")
    if CheckIn.objects.filter(user=user, event=event).exists():
        raise CheckInError(f"You already checked in at {event.title}.")

    points = calculate_points(user, event)
    try:
        with transaction.atomic():
            checkin = CheckIn.objects.create(user=user, event=event, circle=user.circle, points=points)
            Attendance.objects.get_or_create(user=user, event=event)
    except IntegrityError:  # double submit
        raise CheckInError(f"You already checked in at {event.title}.")
    return checkin


def circle_standings():
    """All circles with this semester's points, best first."""
    totals = {
        row["circle"]: row
        for row in semester_checkins().filter(circle__isnull=False)
        .values("circle").annotate(points=Sum("points"), checkins=Count("id"))
    }
    standings = []
    for circle in Circle.objects.all():
        row = totals.get(circle.pk, {})
        standings.append({
            "id": circle.pk,
            "name": circle.name,
            "short_name": circle.short_name,
            "color": circle.color,
            "points": row.get("points") or 0,
            "checkins": row.get("checkins") or 0,
            "members": circle.members.count(),
        })
    standings.sort(key=lambda c: (-c["points"], c["short_name"]))
    return standings


def top_students(limit=10):
    rows = (
        semester_checkins()
        .values("user__username", "user__circle__short_name", "user__circle__color")
        .annotate(points=Sum("points"), checkins=Count("id"))
        .order_by("-points", "user__username")[:limit]
    )
    return [
        {
            "username": r["user__username"],
            "circle": r["user__circle__short_name"],
            "color": r["user__circle__color"],
            "points": r["points"],
            "checkins": r["checkins"],
        }
        for r in rows
    ]


def venue_ownership():
    """For every venue, which circle checked in there the most this semester."""
    rows = (
        semester_checkins()
        .filter(circle__isnull=False)
        .values("event__location_name", "event__latitude", "event__longitude",
                "circle__short_name", "circle__color")
        .annotate(n=Count("id"))
    )
    venues = defaultdict(lambda: {"counts": {}})
    for r in rows:
        key = r["event__location_name"].strip().lower()
        venue = venues[key]
        venue.setdefault("name", r["event__location_name"])
        # one marker per venue, at the first coordinates seen
        venue.setdefault("latitude", float(r["event__latitude"]))
        venue.setdefault("longitude", float(r["event__longitude"]))
        circle = r["circle__short_name"]
        entry = venue["counts"].setdefault(circle, {"circle": circle, "color": r["circle__color"], "n": 0})
        entry["n"] += r["n"]

    result = []
    for venue in venues.values():
        ranking = sorted(venue["counts"].values(), key=lambda c: -c["n"])
        tie = len(ranking) > 1 and ranking[0]["n"] == ranking[1]["n"]
        result.append({
            "name": venue["name"],
            "latitude": venue["latitude"],
            "longitude": venue["longitude"],
            "owner": None if tie else ranking[0]["circle"],
            "color": "#9ca3af" if tie else ranking[0]["color"],
            "total": sum(c["n"] for c in ranking),
            "ranking": ranking,
        })
    return result


def user_points(user):
    return semester_checkins().filter(user=user).aggregate(total=Sum("points"))["total"] or 0
