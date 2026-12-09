"""Friendships between students, and students following hosts.

Students (individual accounts) add each other as friends: one sends a request, the
other accepts it. Hosts (circles, organisations) can't have friends: students follow them.
"""
from django.conf import settings
from django.db import models
from django.db.models import F, Q


class Friendship(models.Model):
    """A friend request from one student to another. Once accepted they are friends both ways,
    so there is only ever one row per pair (see services.send_friend_request)."""

    class Status(models.TextChoices):
        PENDING = "pending", "Request sent"
        ACCEPTED = "accepted", "Friends"

    from_user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="friend_requests_sent",
    )
    to_user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="friend_requests_received",
    )
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.PENDING)
    created_at = models.DateTimeField(auto_now_add=True)
    accepted_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(fields=["from_user", "to_user"], name="unique_friend_request"),
            models.CheckConstraint(check=~Q(from_user=F("to_user")), name="no_friending_yourself"),
        ]

    def __str__(self):
        return f"{self.from_user} → {self.to_user} ({self.get_status_display()})"

    @property
    def is_accepted(self):
        return self.status == self.Status.ACCEPTED


class Follow(models.Model):
    """A student following a host, to see the events the host organises."""
    follower = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="following")
    host = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="followers",
        limit_choices_to={"account_type": "host"},
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(fields=["follower", "host"], name="unique_follow"),
            models.CheckConstraint(check=~Q(follower=F("host")), name="no_following_yourself"),
        ]

    def __str__(self):
        return f"{self.follower} follows {self.host}"
