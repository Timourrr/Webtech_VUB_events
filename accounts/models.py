from django.conf import settings
from django.contrib.auth.models import AbstractUser
from django.core.validators import RegexValidator
from django.db import models
from django.urls import reverse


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
    email_verified = models.BooleanField(
        default=False, help_text="The user clicked the confirmation link we emailed to this address.",
    )
    bio = models.TextField(blank=True, max_length=500)
    circle = models.ForeignKey(
        Circle, on_delete=models.SET_NULL, null=True, blank=True, related_name="members",
        help_text="Your check-ins earn Kringpunten for this circle.",
    )

    @property
    def is_host(self):
        return self.account_type == self.AccountType.HOST

    @property
    def account_label(self):
        """Short name of the account type for pages ("Student (join events)" is for the register form)."""
        return "Host" if self.is_host else "Student"

    @property
    def is_organisation(self):
        """Hosts that signed up as a circle, student group or other organisation."""
        return self.is_host and hasattr(self, "organisation_application")

    @property
    def has_vub_email(self):
        return self.email.lower().endswith("@" + settings.VUB_EMAIL_DOMAIN)

    @property
    def has_vub_badge(self):
        """Confirmed a VUB email address (firstname.lastname@vub.be)."""
        return self.email_verified and self.has_vub_email

    @property
    def is_verified(self):
        """Hosts: passed their check. Students: have the VUB badge."""
        if self.is_staff:
            return True
        if self.is_organisation:
            return self.email_verified and self.organisation_application.is_approved
        # Students and individual hosts are checked through their VUB address
        return self.has_vub_badge

    @property
    def can_participate(self):
        """Join events, comment and check in. Students can right away, hosts once verified."""
        return not self.is_host or self.is_verified

    @property
    def can_host(self):
        return self.is_host and self.is_verified

    @property
    def display_name(self):
        """Hosts (student circles) show their full name, students their username."""
        return self.get_full_name() or self.username

    def get_absolute_url(self):
        """The public page: friends for students, organised events for hosts (social app)."""
        return reverse("user_page", args=[self.username])


class OrganisationApplication(models.Model):
    """A circle, student group or other organisation that wants to host events.
    A site owner checks it through one of the organisation's official channels."""

    class Kind(models.TextChoices):
        CIRCLE = "circle", "Student circle (kring)"
        STUDENT_GROUP = "student_group", "Student group"
        OTHER = "other", "Other organisation"

    class Status(models.TextChoices):
        PENDING = "pending", "Waiting for review"
        APPROVED = "approved", "Approved"
        REJECTED = "rejected", "Rejected"

    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name="organisation_application")
    kind = models.CharField(max_length=20, choices=Kind.choices)
    official_channels = models.TextField(
        max_length=500,
        help_text="Website, Instagram, official email address… where we can check that the account is really yours.",
    )
    contact_person = models.CharField(max_length=120, help_text="Your name and role, e.g. Jan Peeters, praeses.")
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.PENDING)
    review_note = models.TextField(
        blank=True, max_length=1000, help_text="Only for site owners: how was this organisation checked?",
    )
    reviewed_by = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, related_name="+")
    reviewed_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at"]

    def __str__(self):
        return f"{self.user.display_name} ({self.get_status_display()})"

    @property
    def is_approved(self):
        return self.status == self.Status.APPROVED
