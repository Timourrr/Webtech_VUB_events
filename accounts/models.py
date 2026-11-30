from django.contrib.auth.models import AbstractUser
from django.core.validators import RegexValidator
from django.db import models


class Circle(models.Model):
    """A VUB student circle ("kring"), e.g. WK or PK. Students earn Kringpunten for it."""
    name = models.CharField(max_length=80, unique=True)
    short_name = models.CharField(max_length=10, unique=True)
    color = models.CharField(
        max_length=7, default="#003399",
        validators=[RegexValidator(r"^#[0-9a-fA-F]{6}$", "Use a hex colour like #ff6600.")],
    )

    class Meta:
        ordering = ["short_name"]

    def __str__(self):
        return f"{self.short_name} – {self.name}"


class User(AbstractUser):
    class AccountType(models.TextChoices):
        GUEST = "guest", "Student (join events)"
        HOST = "host", "Host (organise events)"

    account_type = models.CharField(max_length=10, choices=AccountType.choices, default=AccountType.GUEST)
    is_verified = models.BooleanField(default=False)
    bio = models.TextField(blank=True, max_length=500)
    circle = models.ForeignKey(
        Circle, on_delete=models.SET_NULL, null=True, blank=True, related_name="members",
        help_text="Your check-ins earn Kringpunten for this circle.",
    )

    @property
    def is_host(self):
        return self.account_type == self.AccountType.HOST

    @property
    def display_name(self):
        """Hosts (student circles) show their full name, students their username."""
        return self.get_full_name() or self.username
