from django.conf import settings
from django.db import models

POINTS_PER_CHECKIN = 10
NEW_VENUE_BONUS = 5          # first time this student checks in at this venue
OTHER_CIRCLE_BONUS = 5       # visiting an event hosted by another circle


class CheckIn(models.Model):
    """Proof that a student was physically at an event (they typed the host's code)."""
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="checkins")
    event = models.ForeignKey("events.Event", on_delete=models.CASCADE, related_name="checkins")
    # The circle the points went to, frozen at check-in time so switching circles
    # later doesn't move points between circles.
    circle = models.ForeignKey(
        "accounts.Circle", on_delete=models.SET_NULL, null=True, blank=True, related_name="checkins",
    )
    points = models.PositiveSmallIntegerField(default=POINTS_PER_CHECKIN)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [models.UniqueConstraint(fields=["user", "event"], name="unique_checkin")]
        indexes = [models.Index(fields=["created_at"])]

    def __str__(self):
        return f"{self.user} @ {self.event} (+{self.points})"
