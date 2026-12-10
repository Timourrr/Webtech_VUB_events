import re

from django.core import mail
from django.test import TestCase
from django.urls import reverse

from .forms import VUB_ADDRESS_ERROR
from .models import Circle, OrganisationApplication, User

PASSWORD = "Sterk-wachtwoord-123"


def make_user(username, email="", account_type="guest", email_verified=False, application=None, **fields):
    """application: the review status of an organisation host ("pending", "approved", "rejected")."""
    user = User.objects.create_user(
        username, email=email, password=PASSWORD,
        account_type=account_type, email_verified=email_verified, **fields,
    )
    if application:
        OrganisationApplication.objects.create(
            user=user, kind="other", official_channels="instagram.com/example",
            contact_person="Jan Peeters, praeses", status=application,
        )
    return user


def register_data(**overrides):
    data = {
        "username": "nieuw", "email": "jan.peeters@vub.be", "password1": PASSWORD, "password2": PASSWORD,
        "account_type": "guest", "host_kind": "", "organisation_name": "", "organisation_kind": "",
        "circle": "", "official_channels": "", "contact_person": "",
    }
    data.update(overrides)
    return data


def organisation_data(**overrides):
    data = register_data(
        username="wk_nieuw", email="info@wk.example", account_type="host", host_kind="organisation",
        organisation_name="Wetenschappelijke Kring", organisation_kind="other",
        official_channels="instagram.com/wk_vub", contact_person="Jan Peeters, praeses",
    )
    data.update(overrides)
    return data


def profile_data(user, **overrides):
    data = {"first_name": user.first_name, "last_name": user.last_name, "email": user.email, "circle": "", "bio": ""}
    data.update(overrides)
    return data


def link_from(message):
    """The confirmation link in an email, as a path the test client can open."""
    return re.search(r"http://testserver(/accounts/verify/\S+)", message.body).group(1)


class RegisterStudentTests(TestCase):
    def test_any_address_is_active_right_away(self):
        response = self.client.post(reverse("register"), register_data(email="jan@gmail.com"))
        self.assertRedirects(response, reverse("home"))
        user = User.objects.get(username="nieuw")
        self.assertTrue(user.can_participate)
        self.assertFalse(user.has_vub_badge)
        self.assertEqual(len(mail.outbox), 0)

    def test_vub_address_gets_the_badge_after_the_link(self):
        self.client.post(reverse("register"), register_data())
        self.assertEqual(mail.outbox[0].to, ["jan.peeters@vub.be"])
        self.assertFalse(User.objects.get(username="nieuw").has_vub_badge)

        self.client.get(link_from(mail.outbox[0]))
        user = User.objects.get(username="nieuw")
        self.assertTrue(user.has_vub_badge)
        self.assertTrue(user.is_verified)


class RegisterHostTests(TestCase):
    def test_individual_host_needs_a_vub_address(self):
        response = self.client.post(reverse("register"), register_data(
            email="jan@gmail.com", account_type="host", host_kind="individual",
        ))
        self.assertFormError(response.context["form"], "email", VUB_ADDRESS_ERROR)
        self.assertFalse(User.objects.filter(username="nieuw").exists())

    def test_individual_host_can_host_after_the_link(self):
        response = self.client.post(reverse("register"), register_data(account_type="host", host_kind="individual"))
        self.assertRedirects(response, reverse("check_email"))
        self.assertFalse(User.objects.get(username="nieuw").can_host)

        self.client.get(link_from(mail.outbox[0]))
        user = User.objects.get(username="nieuw")
        self.assertTrue(user.can_host)
        self.assertFalse(user.is_organisation)

    def test_host_must_choose_individual_or_organisation(self):
        response = self.client.post(reverse("register"), register_data(account_type="host"))
        self.assertIn("host_kind", response.context["form"].errors)

    def test_organisation_waits_for_review_and_site_owners_get_an_email(self):
        make_user("happy", email="happy@example.com", is_staff=True)
        response = self.client.post(reverse("register"), organisation_data())
        self.assertRedirects(response, reverse("check_email"))
        user = User.objects.get(username="wk_nieuw")
        self.assertEqual(user.display_name, "Wetenschappelijke Kring")
        self.assertEqual(user.organisation_application.status, "pending")
        self.assertCountEqual([m.to[0] for m in mail.outbox], ["info@wk.example", "happy@example.com"])

        confirmation = next(m for m in mail.outbox if m.to == ["info@wk.example"])
        self.client.get(link_from(confirmation))
        user = User.objects.get(username="wk_nieuw")
        self.assertTrue(user.email_verified)
        self.assertFalse(user.can_host)  # still needs the review

    def test_organisation_must_tell_us_how_to_check_it(self):
        response = self.client.post(reverse("register"), organisation_data(official_channels="", contact_person=""))
        errors = response.context["form"].errors
        self.assertIn("official_channels", errors)
        self.assertIn("contact_person", errors)

    def test_circle_needs_its_circle_and_gets_only_one_account(self):
        wk = Circle.objects.create(name="Wetenschappelijke Kring", short_name="WK")
        response = self.client.post(reverse("register"), organisation_data(organisation_kind="circle"))
        self.assertIn("circle", response.context["form"].errors)

        self.client.post(reverse("register"), organisation_data(organisation_kind="circle", circle=wk.pk))
        self.assertEqual(User.objects.get(username="wk_nieuw").circle, wk)

        self.client.logout()
        response = self.client.post(reverse("register"), organisation_data(
            username="wk_tweede", email="wk2@example.com", organisation_kind="circle", circle=wk.pk,
        ))
        self.assertIn("circle", response.context["form"].errors)


class VerificationLinkTests(TestCase):
    def setUp(self):
        self.user = make_user("jan", email="jan.peeters@vub.be")
        self.client.force_login(self.user)

    def send_link(self):
        self.client.post(reverse("resend_verification"))
        return link_from(mail.outbox[-1])

    def test_link_works_once(self):
        link = self.send_link()
        self.client.get(link)
        self.assertTrue(User.objects.get(pk=self.user.pk).email_verified)
        self.assertEqual(self.client.get(link).status_code, 400)

    def test_link_stops_working_when_the_address_changes(self):
        link = self.send_link()
        User.objects.filter(pk=self.user.pk).update(email="jan.janssens@vub.be")
        self.assertEqual(self.client.get(link).status_code, 400)
        self.assertFalse(User.objects.get(pk=self.user.pk).email_verified)

    def test_made_up_link(self):
        self.assertEqual(self.client.get(reverse("verify_email", args=["MQ", "made-up"])).status_code, 400)

    def test_new_link_at_most_once_a_minute(self):
        self.client.post(reverse("resend_verification"))
        self.client.post(reverse("resend_verification"))
        self.assertEqual(len(mail.outbox), 1)

    def test_no_link_for_other_addresses(self):
        self.client.force_login(make_user("piet", email="piet@gmail.com"))
        self.client.post(reverse("resend_verification"))
        self.assertEqual(len(mail.outbox), 0)


class ProfileTests(TestCase):
    def test_new_address_loses_the_badge_until_confirmed(self):
        user = make_user("jan", email="jan.peeters@vub.be", email_verified=True)
        self.client.force_login(user)
        self.client.post(reverse("profile"), profile_data(user, email="jan.janssens@vub.be"))
        self.assertFalse(User.objects.get(pk=user.pk).has_vub_badge)
        self.assertEqual(mail.outbox[0].to, ["jan.janssens@vub.be"])

    def test_individual_host_keeps_a_vub_address(self):
        host = make_user("jan", email="jan.peeters@vub.be", account_type="host", email_verified=True)
        self.client.force_login(host)
        response = self.client.post(reverse("profile"), profile_data(host, email="jan@gmail.com"))
        self.assertFormError(response.context["form"], "email", VUB_ADDRESS_ERROR)
        self.assertTrue(User.objects.get(pk=host.pk).can_host)

    def test_organisation_cannot_rename_itself_after_the_review(self):
        org = make_user("wk", email="info@wk.example", account_type="host", email_verified=True,
                        first_name="Wetenschappelijke Kring", application="approved")
        self.client.force_login(org)
        self.client.post(reverse("profile"), profile_data(org, first_name="Polytechnische Kring", bio="Hallo"))
        org = User.objects.get(pk=org.pk)
        self.assertEqual(org.display_name, "Wetenschappelijke Kring")
        self.assertEqual(org.bio, "Hallo")


class ReviewPageTests(TestCase):
    def setUp(self):
        self.owner = make_user("happy", email="happy@example.com", is_staff=True)
        self.org = make_user("wk", email="info@wk.example", account_type="host", email_verified=True,
                             first_name="Wetenschappelijke Kring", application="pending")
        self.application = self.org.organisation_application
        self.url = reverse("review_detail", args=[self.application.pk])

    def decide(self, decision, note="Confirmed by the praeses in an Instagram DM"):
        self.client.force_login(self.owner)
        return self.client.post(self.url, {"decision": decision, "review_note": note})

    def test_only_for_site_owners(self):
        self.client.force_login(make_user("piet"))
        self.assertEqual(self.client.get(reverse("review_list")).status_code, 403)
        self.assertEqual(self.client.get(self.url).status_code, 403)

    def test_site_owners_see_who_is_waiting(self):
        self.client.force_login(self.owner)
        response = self.client.get(reverse("review_list"))
        self.assertContains(response, "Wetenschappelijke Kring")
        self.assertContains(response, "Review (1)")

    def test_approve(self):
        response = self.decide("approved")
        self.assertRedirects(response, reverse("review_list"))
        self.application.refresh_from_db()
        self.assertEqual(self.application.status, "approved")
        self.assertEqual(self.application.reviewed_by, self.owner)
        self.assertIsNotNone(self.application.reviewed_at)
        self.assertTrue(User.objects.get(pk=self.org.pk).can_host)
        self.assertEqual(mail.outbox[0].to, ["info@wk.example"])
        self.assertIn("approved", mail.outbox[0].subject)

    def test_reject(self):
        self.decide("rejected")
        self.application.refresh_from_db()
        self.assertEqual(self.application.status, "rejected")
        self.assertFalse(User.objects.get(pk=self.org.pk).can_host)

    def test_note_is_required(self):
        response = self.decide("approved", note="")
        self.assertEqual(response.status_code, 200)
        self.application.refresh_from_db()
        self.assertEqual(self.application.status, "pending")
