import secrets
from datetime import timedelta

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.urls import reverse
from django.utils import timezone

# Check-in codes avoid look-alike characters (0/O, 1/I/L).
CODE_ALPHABET = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"
CODE_LENGTH = 6
CHECKIN_OPENS_BEFORE = timedelta(hours=1)
CHECKIN_WINDOW = timedelta(hours=48)  # the code works until 48 hours after the start


def generate_checkin_code():
    return "".join(secrets.choice(CODE_ALPHABET) for _ in range(CODE_LENGTH))


# Rough bounding box around Brussels; events must happen "in and around" the city.
BRUSSELS_LAT = (50.70, 51.00)
BRUSSELS_LNG = (4.15, 4.55)


class Event(models.Model):
    class Category(models.TextChoices):
        CANTUS = "cantus", "Cantus"
        TD = "td", "TD / Party"
        GALA = "gala", "Gala / Ball"
        TALK = "talk", "Talk"
        WORKSHOP = "workshop", "Workshop"
        SPORT = "sport", "Sport"
        CULTURE = "culture", "Culture"
        OTHER = "other", "Other"

    title = models.CharField(max_length=120)
    description = models.TextField(max_length=3000)
    category = models.CharField(max_length=20, choices=Category.choices, default=Category.OTHER)
    host = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="hosted_events",
        limit_choices_to={"account_type": "host"},
    )

    starts_at = models.DateTimeField()
    ends_at = models.DateTimeField(null=True, blank=True)

    location_name = models.CharField(max_length=120)
    address = models.CharField(max_length=200)
    latitude = models.DecimalField(
        max_digits=9, decimal_places=6,
        validators=[MinValueValidator(BRUSSELS_LAT[0]), MaxValueValidator(BRUSSELS_LAT[1])],
    )
    longitude = models.DecimalField(
        max_digits=9, decimal_places=6,
        validators=[MinValueValidator(BRUSSELS_LNG[0]), MaxValueValidator(BRUSSELS_LNG[1])],
    )

    price = models.DecimalField(max_digits=6, decimal_places=2, default=0, validators=[MinValueValidator(0)])
    capacity = models.PositiveIntegerField(null=True, blank=True, help_text="Leave empty for no limit.")
    is_outdoor = models.BooleanField(
        "Outdoor event", default=False, help_text="We'll warn visitors when rain is forecast.",
    )

    # Kringpunten: the host shows this code at the event, students type it in to check in.
    checkin_code = models.CharField(max_length=CODE_LENGTH, unique=True, null=True, blank=True, editable=False)

    attendees = models.ManyToManyField(
        settings.AUTH_USER_MODEL, through="Attendance", related_name="attending_events", blank=True,
    )

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["starts_at"]
        indexes = [
            models.Index(fields=["starts_at"]),
            models.Index(fields=["category", "starts_at"]),
        ]
        constraints = [
            models.CheckConstraint(
                check=models.Q(ends_at__isnull=True) | models.Q(ends_at__gt=models.F("starts_at")),
                name="event_ends_after_start",
            ),
        ]

    def __str__(self):
        return f"{self.title} ({self.starts_at:%d/%m/%Y})"

    def get_absolute_url(self):
        return reverse("event_detail", args=[self.pk])

    def save(self, *args, **kwargs):
        if not self.checkin_code:
            code = generate_checkin_code()
            while Event.objects.filter(checkin_code=code).exists():
                code = generate_checkin_code()
            self.checkin_code = code
        super().save(*args, **kwargs)

    def clean(self):
        if self.starts_at and self.ends_at and self.ends_at <= self.starts_at:
            raise ValidationError({"ends_at": "The event must end after it starts."})

    @property
    def is_free(self):
        return self.price == 0

    @property
    def is_past(self):
        return (self.ends_at or self.starts_at) < timezone.now()

    @property
    def checkin_opens_at(self):
        return self.starts_at - CHECKIN_OPENS_BEFORE

    @property
    def checkin_closes_at(self):
        return self.starts_at + CHECKIN_WINDOW

    @property
    def checkin_open(self):
        return self.checkin_opens_at <= timezone.now() <= self.checkin_closes_at

    @property
    def spots_left(self):
        if self.capacity is None:
            return None
        return max(self.capacity - self.attendees.count(), 0)

    @property
    def is_full(self):
        return self.spots_left == 0


class Attendance(models.Model):
    """A user saying 'I'm going' to an event."""
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    event = models.ForeignKey(Event, on_delete=models.CASCADE)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["user", "event"], name="unique_attendance")]

    def __str__(self):
        return f"{self.user} → {self.event}"


class Comment(models.Model):
    """A comment on an event, or a reply to one. Replies stay one level deep: a reply to a
    reply is stored under the same top comment (see CommentForm.clean_reply_to)."""
    event = models.ForeignKey(Event, on_delete=models.CASCADE, related_name="comments")
    author = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="comments")
    parent = models.ForeignKey(
        "self", on_delete=models.CASCADE, null=True, blank=True, related_name="replies",
        help_text="The comment this is a reply to.",
    )
    body = models.TextField(max_length=1000)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.author} on {self.event}"
