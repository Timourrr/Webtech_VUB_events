from datetime import timedelta
from io import StringIO
from unittest.mock import patch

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


OSRM_ANSWER = {
    "code": "Ok",
    "routes": [{
        "distance": 812.4, "duration": 650.2,
        "geometry": {"type": "LineString", "coordinates": [[4.3721, 50.8275], [4.3800, 50.8250], [4.3955, 50.8225]]},
        "legs": [{"steps": [
            {"distance": 120.0, "name": "Flageyplein", "maneuver": {"type": "depart", "bearing_after": 90, "location": [4.3721, 50.8275]}},
            {"distance": 690.0, "name": "Triomflaan", "maneuver": {"type": "turn", "modifier": "left", "location": [4.3800, 50.8250]}},
            {"distance": 0, "name": "", "maneuver": {"type": "arrive", "location": [4.3955, 50.8225]}},
        ]}],
    }],
}


class RouteTests(TestCase):
    """Routing in the event map. The free services are replaced by a mock: no internet needed."""
    def setUp(self):
        from django.core.cache import cache
        cache.clear()
        host = make_user("wk", account_type="host", email_verified=True, application="approved")
        self.event = make_event(host)
        self.url = reverse("api_event_route", args=[self.event.pk])

    def get_route(self, answer=OSRM_ANSWER, **params):
        params = {"from": "50.8275,4.3721", "mode": "foot", **params}
        with patch("events.routing.get_json", return_value=answer) as api:
            return self.client.get(self.url, params), api

    def test_route_with_turn_by_turn_steps(self):
        response, api = self.get_route()
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual((data["status"], data["distance_m"], data["duration_s"]), ("ok", 812, 650))
        self.assertEqual(data["path"][0], [50.8275, 4.3721])
        self.assertEqual([s["instruction"] for s in data["steps"]],
                         ["Head east on Flageyplein", "Turn left onto Triomflaan", "Arrive at Kultuurkaffee"])
        self.assertIn("routed-foot/route/v1/driving/4.372100,50.827500;4.395500,50.822500", api.call_args.args[0])

    def test_each_way_of_travelling_has_its_own_profile(self):
        for mode in ("bike", "car"):
            _, api = self.get_route(mode=mode)
            self.assertIn(f"routed-{mode}/", api.call_args.args[0])

    def test_the_same_route_twice_comes_from_the_cache(self):
        with patch("events.routing.get_json", return_value=OSRM_ANSWER) as api:
            self.client.get(self.url, {"from": "50.8275,4.3721"})
            self.client.get(self.url, {"from": "50.8275,4.3721"})
        self.assertEqual(api.call_count, 1)

    def test_wrong_input_is_refused(self):
        for params in ({"from": "abc"}, {"from": "91,0"}, {"from": "nan,4.3"}, {"mode": "plane"},
                       {"from": "48.8566,2.3522"}):  # Paris: too far
            response, api = self.get_route(**params)
            self.assertEqual(response.status_code, 400, params)
            api.assert_not_called()

    def test_service_down(self):
        from urllib.error import URLError
        with patch("events.routing.get_json", side_effect=URLError("down")):
            response = self.client.get(self.url, {"from": "50.8275,4.3721"})
        self.assertEqual(response.status_code, 503)
        self.assertEqual(response.json()["status"], "unavailable")

    def test_no_route_found(self):
        response, _ = self.get_route(answer={"code": "NoRoute", "routes": []})
        self.assertEqual(response.json()["status"], "no_route")

    def test_instructions(self):
        from .routing import instruction
        cases = [
            ({"type": "roundabout", "exit": 2}, "Generaal Jacqueslaan", "At the roundabout, take exit 2 onto Generaal Jacqueslaan"),
            ({"type": "fork", "modifier": "slight right"}, "", "Keep right at the fork"),
            ({"type": "end of road", "modifier": "left"}, "Pleinlaan", "At the end of the road, turn left onto Pleinlaan"),
            ({"type": "new name", "modifier": "straight"}, "Waversesteenweg", "Continue on Waversesteenweg"),
            ({"type": "turn", "modifier": "slight left"}, "", "Bear left"),
            ({"type": "turn", "modifier": "right"}, "Boulevard de la Plaine - Pleinlaan", "Turn right onto Pleinlaan"),
        ]
        for maneuver, road, expected in cases:
            self.assertEqual(instruction({"maneuver": maneuver, "name": road}, "Fuse"), expected)

    def test_address_search(self):
        url = reverse("api_geocode")
        self.assertEqual(self.client.get(url, {"q": "ab"}).status_code, 400)
        answer = [
            {"display_name": "Eugène Flageyplein, Flagey, Elsene, Brussel-Hoofdstad, België", "lat": "50.8278557", "lon": "4.3721520"},
            {"display_name": "Eugène Flageyplein, Flagey, Elsene, Brussel, België", "lat": "50.8279", "lon": "4.3722"},
        ]
        with patch("events.routing.get_json", return_value=answer):
            data = self.client.get(url, {"q": "Flagey"}).json()
        self.assertEqual(data["results"], [{"label": "Eugène Flageyplein, Flagey, Elsene", "lat": 50.827856, "lng": 4.372152}])

    def test_event_page_routes_inside_the_site(self):
        response = self.client.get(reverse("event_detail", args=[self.event.pk]))
        self.assertContains(response, 'id="route"')
        self.assertContains(response, f'data-route-url="{self.url}"')
        self.assertNotContains(response, "openstreetmap.org/directions")


class FaviconTests(TestCase):
    def test_every_page_has_the_vub_tab_icon(self):
        response = self.client.get(reverse("event_list"))
        self.assertContains(response, 'rel="icon" href="/static/favicon/favicon.ico')

    def test_favicon_ico_at_the_root_points_to_the_icon(self):
        response = self.client.get("/favicon.ico")
        self.assertEqual(response.status_code, 302)
        self.assertTrue(response["Location"].startswith("/static/favicon/favicon.ico"))


class ShareTests(TestCase):
    def setUp(self):
        host = make_user("wk", account_type="host", email_verified=True, application="approved",
                         first_name="Wetenschappelijke Kring")
        self.event = make_event(host, price=8)
        self.response = self.client.get(reverse("event_detail", args=[self.event.pk]))
        self.url = f"http://testserver{self.event.get_absolute_url()}"

    def test_link_preview_shows_the_event(self):
        self.assertContains(self.response, '<meta property="og:title" content="Openingscantus">', html=True)
        self.assertContains(self.response, f'<meta property="og:url" content="{self.url}">', html=True)
        self.assertContains(self.response, '<meta name="twitter:card" content="summary_large_image">', html=True)
        description = self.response.context["share_description"]
        for part in ("Kultuurkaffee", "€8", "By Wetenschappelijke Kring", "Zingen tot laat."):
            self.assertIn(part, description)

    def test_preview_image_is_an_absolute_link_that_exists(self):
        self.assertContains(self.response, "http://testserver/static/events/images/share-card.jpg")
        from django.contrib.staticfiles import finders
        self.assertIsNotNone(finders.find("events/images/share-card.jpg"))

    def test_share_links_for_whatsapp_and_x(self):
        encoded = "http%3A%2F%2Ftestserver%2Fevents%2F" + str(self.event.pk) + "%2F"
        self.assertContains(self.response, f"https://wa.me/?text=")
        self.assertContains(self.response, f"%0A{encoded}")
        self.assertContains(self.response, f"https://x.com/intent/post?text=")
        self.assertContains(self.response, f"url={encoded}")
        self.assertContains(self.response, 'data-share="instagram"')
        self.assertContains(self.response, 'data-share="copy"')

    def test_other_pages_get_the_general_preview(self):
        response = self.client.get(reverse("home"))
        self.assertContains(response, '<meta property="og:title" content="VUB Events">', html=True)


class SearchTests(TestCase):
    def setUp(self):
        self.infogroep = make_user("InfoGroep", account_type="host", email_verified=True,
                                   application="approved", first_name="InfoGroep")
        self.waiting = make_user("info_waiting", account_type="host", email_verified=True,
                                 application="pending", first_name="Info Waiting")
        self.hackathon = make_event(self.infogroep, title="Hackathon")
        self.cantus = make_event(self.infogroep, title="Openingscantus")
        self.past = make_event(self.infogroep, title="Old Hackathon", starts_at=timezone.now() - timedelta(days=3))

    def search(self, q):
        return self.client.get(reverse("search"), {"q": q})

    def test_host_name_finds_the_host_and_its_upcoming_events(self):
        response = self.search("infogr")
        self.assertEqual(response.context["hosts"], [self.infogroep])
        self.assertCountEqual(response.context["events"], [self.hackathon, self.cantus])

    def test_words_with_a_space_still_find_the_host(self):
        self.assertEqual(self.search("info groep").context["hosts"], [self.infogroep])

    def test_event_title_finds_only_that_event(self):
        response = self.search("hackath")
        self.assertEqual(response.context["events"], [self.hackathon])
        self.assertEqual(response.context["hosts"], [])

    def test_hosts_waiting_for_review_are_not_shown(self):
        self.assertNotIn(self.waiting, self.search("info").context["hosts"])

    def test_too_short_query_shows_no_results(self):
        response = self.search("i")
        self.assertTrue(response.context["too_short"])
        self.assertEqual(response.context["events"], [])

    def test_search_bar_is_on_every_page(self):
        response = self.client.get(reverse("home"))
        self.assertContains(response, f'action="{reverse("search")}"')


class CommentReplyTests(TestCase):
    def setUp(self):
        self.event = make_event(make_user("wk", account_type="host", email_verified=True, application="approved"))
        self.anna = make_user("anna")
        self.comment = Comment.objects.create(event=self.event, author=self.anna, body="Is er een codex nodig?")
        self.client.force_login(make_user("bert"))

    def reply(self, reply_to, body="Ja, breng hem mee!", event=None):
        url = reverse("event_detail", args=[(event or self.event).pk])
        return self.client.post(url, {"body": body, "reply_to": reply_to})

    def test_reply_is_saved_under_the_comment(self):
        response = self.reply(self.comment.pk)
        reply = Comment.objects.get(parent=self.comment)
        self.assertRedirects(response, f"{self.event.get_absolute_url()}#comment-{reply.pk}", fetch_redirect_response=False)
        page = self.client.get(self.event.get_absolute_url())
        self.assertEqual(list(page.context["comments"]), [self.comment])  # replies aren't top comments
        self.assertEqual(page.context["comment_count"], 2)
        self.assertContains(page, "Ja, breng hem mee!")

    def test_reply_to_a_reply_stays_in_the_same_thread(self):
        first = Comment.objects.create(event=self.event, author=self.anna, body="Ja!", parent=self.comment)
        self.reply(first.pk, body="Top, dank je")
        self.assertEqual(Comment.objects.get(body="Top, dank je").parent, self.comment)

    def test_cannot_reply_to_a_comment_of_another_event(self):
        other = make_event(self.event.host, title="TD")
        self.reply(self.comment.pk, event=other)
        self.assertFalse(Comment.objects.filter(event=other).exists())
        self.reply(999999)
        self.assertEqual(Comment.objects.count(), 1)

    def test_invalid_reply_keeps_the_text_in_its_own_form(self):
        response = self.reply(self.comment.pk, body="x")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["reply_to_id"], self.comment.pk)
        self.assertIn("body", response.context["reply_form"].errors)
        self.assertFalse(response.context["comment_form"].is_bound)


class CommentApiTests(TestCase):
    """The comments are user-generated content, so the public API exports them too."""

    def setUp(self):
        self.event = make_event(make_user("wk", account_type="host", email_verified=True, application="approved"))
        self.ann = make_user("ann")
        self.comment = Comment.objects.create(event=self.event, author=self.ann, body="Who's going?")
        Comment.objects.create(event=self.event, author=make_user("bert"), parent=self.comment, body="Me!")

    def test_event_detail_includes_comments_with_replies(self):
        data = self.client.get(reverse("api_event_detail", args=[self.event.pk])).json()
        self.assertEqual(data["comment_count"], 2)
        [comment] = data["comments"]
        self.assertEqual((comment["author_username"], comment["body"]), ("ann", "Who's going?"))
        self.assertEqual([r["body"] for r in comment["replies"]], ["Me!"])

    def test_comments_endpoint(self):
        response = self.client.get(reverse("api_event_comments", args=[self.event.pk]))
        self.assertEqual(response["Access-Control-Allow-Origin"], "*")
        self.assertEqual(response.json()["count"], 2)
        self.assertEqual(response.json()["results"][0]["replies"][0]["author_username"], "bert")
