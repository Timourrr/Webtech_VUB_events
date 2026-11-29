"""Badges are computed from a student's check-ins (all time), so they never get out of sync."""
from dataclasses import dataclass

from django.utils import timezone

from .models import CheckIn

JETTE_LATITUDE = 50.87   # everything north of this is around the Jette campus


@dataclass
class Badge:
    key: str
    icon: str
    name: str
    description: str
    goal: int
    progress: int = 0

    @property
    def earned(self):
        return self.progress >= self.goal

    @property
    def percent(self):
        return min(100, round(100 * self.progress / self.goal))


def badges_for(user):
    checkins = list(CheckIn.objects.filter(user=user).select_related("event", "event__host"))
    events = [c.event for c in checkins]

    venues = {e.location_name.strip().lower() for e in events}
    host_circles = {e.host.circle_id for e in events if e.host.circle_id and e.host.circle_id != user.circle_id}

    return [
        Badge("first", "🎟️", "First check-in", "Check in at your first event.", 1, len(checkins)),
        Badge("cantus", "🍺", "Cantus regular", "Check in at 3 cantussen.", 3,
              sum(e.category == "cantus" for e in events)),
        Badge("sport", "⚽", "Sporty", "Check in at 3 sport events.", 3,
              sum(e.category == "sport" for e in events)),
        Badge("night", "🦉", "Night owl", "Check in at an event that starts at 22:00 or later.", 1,
              sum(timezone.localtime(e.starts_at).hour >= 22 for e in events)),
        Badge("jette", "🏥", "Jette explorer", "Check in at an event around the Jette campus.", 1,
              sum(float(e.latitude) >= JETTE_LATITUDE for e in events)),
        Badge("hopper", "🗺️", "Venue hopper", "Check in at 10 different venues.", 10, len(venues)),
        Badge("diplomat", "🤝", "Diplomat", "Visit events of 3 other circles.", 3, len(host_circles)),
    ]
