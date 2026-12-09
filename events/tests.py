from datetime import timedelta
from io import StringIO

from django.core.management import call_command
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from accounts.models import User
from accounts.tests import make_user

from .models import Attendance, Comment, Event


def make_event(host, **fields):
    data = {
        "title": "Openingscantus", "description": "Zingen tot laat.", "starts_at": timezone.now() + timedelta(days=3),
        "location_name": "Kultuurkaffee", "address": "Pleinlaan 2, 1050 Elsene",
        "latitude": 50.8225, "longitude": 4.3955,
    }
    data.update(fields)
    return Event.objects.create(host=host, **data)


class ParticipationTests(TestCase):
    def setUp(self):
        self.event = make_event(make_user("wk", account_type="host", email_verified=True, application="approved"))

    def attend(self, user):
        self.client.force_login(user)
        return self.client.post(reverse("toggle_attendance", args=[self.event.pk]), HTTP_X_REQUESTED_WITH="XMLHttpRequest")

    def comment(self, user):
        self.client.force_login(user)
        return self.client.post(reverse("event_detail", args=[self.event.pk]), {"body": "Ik kom!"})

    def test_students_join_and_comment_right_away(self):
        student = make_user("piet", email="piet@gmail.com")
        self.assertEqual(self.attend(student).status_code, 200)
        self.comment(student)
        self.assertTrue(Attendance.objects.filter(user=student, event=self.event).exists())
        self.assertTrue(Comment.objects.filter(author=student, event=self.event).exists())

    def test_hosts_waiting_for_review_cannot_join_or_comment(self):
        waiting = make_user("pk", account_type="host", email_verified=True, application="pending")
        response = self.attend(waiting)
        self.assertEqual(response.status_code, 403)
        self.assertIn("still checking your organisation", response.json()["error"])
        self.comment(waiting)
        self.assertFalse(Attendance.objects.filter(user=waiting).exists())
        self.assertFalse(Comment.objects.filter(author=waiting).exists())


class HostingTests(TestCase):
    def can_create_events(self, user):
        self.client.force_login(user)
        return self.client.get(reverse("event_create")).status_code == 200

    def test_approved_organisation_can_host(self):
        user = make_user("wk", account_type="host", email_verified=True, application="approved")
        self.assertTrue(self.can_create_events(user))

    def test_organisation_waiting_or_rejected_cannot_host(self):
        for status in ("pending", "rejected"):
            user = make_user(f"org_{status}", account_type="host", email_verified=True, application=status)
            self.assertFalse(self.can_create_events(user), status)

    def test_approved_organisation_still_needs_its_email_confirmed(self):
        user = make_user("wk", account_type="host", application="approved")
        self.assertFalse(self.can_create_events(user))

    def test_individual_host_needs_a_confirmed_vub_address(self):
        user = make_user("jan", email="jan.peeters@vub.be", account_type="host")
        self.assertFalse(self.can_create_events(user))
        User.objects.filter(pk=user.pk).update(email_verified=True)
        self.assertTrue(self.can_create_events(User.objects.get(pk=user.pk)))

    def test_students_cannot_host(self):
        self.client.force_login(make_user("piet"))
        self.assertEqual(self.client.get(reverse("event_create")).status_code, 403)

    def test_waiting_host_is_told_why(self):
        self.client.force_login(make_user("pk", account_type="host", email_verified=True, application="pending"))
        response = self.client.get(reverse("event_create"), follow=True)
        self.assertRedirects(response, reverse("profile"))
        self.assertContains(response, "still checking your organisation")


class SeedTests(TestCase):
    def test_demo_hosts_can_host(self):
        call_command("seed_events", stdout=StringIO())
        for username in ("wk_vub", "pk_vub", "tk_vub", "vub_sport"):
            self.assertTrue(User.objects.get(username=username).can_host, username)
