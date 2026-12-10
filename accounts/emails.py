"""The emails VUB Events sends. Locally they are printed in the runserver terminal."""
from django.core.mail import send_mail
from django.template.loader import render_to_string
from django.urls import reverse
from django.utils.encoding import force_bytes
from django.utils.http import urlsafe_base64_encode

from .models import User
from .tokens import email_verification_token


def needs_verification_email(user):
    """Hosts must confirm their address. Students only to get the VUB badge."""
    if user.email_verified or not user.email:
        return False
    return user.is_host or user.has_vub_email


def _send(subject, template, context, recipients):
    body = render_to_string(f"accounts/emails/{template}", context)
    send_mail(subject, body, None, recipients)


def send_verification_email(request, user):
    uid = urlsafe_base64_encode(force_bytes(user.pk))
    token = email_verification_token.make_token(user)
    link = request.build_absolute_uri(reverse("verify_email", args=[uid, token]))
    _send("Confirm your email address", "verify_email.txt", {"user": user, "link": link}, [user.email])


def notify_reviewers(request, application):
    """Tell the site owners (staff accounts) that an organisation is waiting."""
    reviewers = list(
        User.objects.filter(is_staff=True, is_active=True).exclude(email="").values_list("email", flat=True)
    )
    if reviewers:
        link = request.build_absolute_uri(reverse("review_detail", args=[application.pk]))
        _send(f"New organisation to review: {application.user.display_name}", "new_application.txt",
              {"application": application, "link": link}, reviewers)


def send_review_decision(request, application):
    if not application.user.email:
        return
    subject = "Your host account was approved" if application.is_approved else "About your host account"
    link = request.build_absolute_uri(reverse("profile"))
    _send(subject, "review_decision.txt", {"application": application, "link": link}, [application.user.email])
