from datetime import timedelta

from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from accounts.tests import make_user
from events.tests import make_event


class CheckInTests(TestCase):
    def setUp(self):
        host = make_user("wk", account_type="host", email_verified=True, application="approved")
        start = timezone.now() - timedelta(minutes=30)
        self.event = make_event(host, starts_at=start, ends_at=start + timedelta(hours=3))

    def check_in(self, user):
        self.client.force_login(user)
        return self.client.post(reverse("checkin"), {"code": self.event.checkin_code},
                                HTTP_X_REQUESTED_WITH="XMLHttpRequest")

    def test_students_check_in_right_away(self):
        response = self.check_in(make_user("piet", email="piet@gmail.com"))
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.json()["ok"])

    def test_code_works_until_48_hours_after_the_start(self):
        student = make_user("piet", email="piet@gmail.com")
        self.event.starts_at = timezone.now() - timedelta(hours=47)  # long after it ended
        self.event.save()
        self.assertTrue(self.check_in(student).json()["ok"])

        self.event.starts_at = timezone.now() - timedelta(hours=49)
        self.event.save()
        response = self.check_in(make_user("jan", email="jan@gmail.com"))
        self.assertEqual(response.json()["error"], "Check-in for this event is closed.")

    def test_hosts_waiting_for_review_are_refused(self):
        response = self.check_in(make_user("pk", account_type="host", application="pending"))
        self.assertEqual(response.status_code, 403)
        self.assertFalse(response.json()["ok"])
