from datetime import timedelta

from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from accounts.tests import make_user
from events.models import Attendance
from events.tests import make_event

from .models import Follow, Friendship
from .services import friend_ids


def make_friends(a, b):
    return Friendship.objects.create(from_user=a, to_user=b, status=Friendship.Status.ACCEPTED, accepted_at=timezone.now())


def make_host(username="wk"):
    return make_user(username, account_type="host", email_verified=True, application="approved", first_name="WK VUB")


class FriendRequestTests(TestCase):
    def setUp(self):
        self.anna = make_user("anna")
        self.bert = make_user("bert")

    def post(self, user, name, username):
        self.client.force_login(user)
        return self.client.post(reverse(name, args=[username]))

    def test_request_then_accept(self):
        self.post(self.anna, "friend_add", "bert")
        request = Friendship.objects.get()
        self.assertEqual((request.from_user, request.to_user, request.status), (self.anna, self.bert, "pending"))
        self.assertEqual(friend_ids(self.anna), set())

        self.post(self.bert, "friend_add", "anna")  # accepting = adding back
        self.assertEqual(Friendship.objects.count(), 1)
        self.assertEqual(Friendship.objects.get().status, "accepted")
        self.assertEqual(friend_ids(self.anna), {self.bert.pk})
        self.assertEqual(friend_ids(self.bert), {self.anna.pk})

    def test_decline_cancel_and_remove(self):
        self.post(self.anna, "friend_add", "bert")
        self.post(self.bert, "friend_remove", "anna")  # decline
        self.assertFalse(Friendship.objects.exists())

        make_friends(self.anna, self.bert)
        self.post(self.bert, "friend_remove", "anna")  # unfriend works from both sides
        self.assertFalse(Friendship.objects.exists())

    def test_hosts_cannot_be_friends(self):
        host = make_host()
        self.post(self.anna, "friend_add", host.username)
        self.post(host, "friend_add", "anna")
        self.assertFalse(Friendship.objects.exists())

    def test_cannot_add_yourself(self):
        self.post(self.anna, "friend_add", "anna")
        self.assertFalse(Friendship.objects.exists())

    def test_requests_need_login_and_post(self):
        response = self.client.post(reverse("friend_add", args=["bert"]))
        self.assertEqual(response.status_code, 302)
        self.client.force_login(self.anna)
        self.assertEqual(self.client.get(reverse("friend_add", args=["bert"])).status_code, 405)
        self.assertFalse(Friendship.objects.exists())

    def test_redirect_only_to_this_site(self):
        self.client.force_login(self.anna)
        response = self.client.post(reverse("friend_add", args=["bert"]), {"next": "https://evil.example/"})
        self.assertRedirects(response, reverse("user_page", args=["bert"]), fetch_redirect_response=False)

    def test_menu_shows_open_requests(self):
        self.post(self.anna, "friend_add", "bert")
        self.client.force_login(self.bert)
        self.assertEqual(self.client.get(reverse("home")).context["friend_requests_count"], 1)


class FollowTests(TestCase):
    def setUp(self):
        self.anna = make_user("anna")
        self.host = make_host()

    def test_follow_and_unfollow_a_host(self):
        self.client.force_login(self.anna)
        url = reverse("follow_toggle", args=[self.host.username])
        self.client.post(url)
        self.assertTrue(Follow.objects.filter(follower=self.anna, host=self.host).exists())
        self.client.post(url)
        self.assertFalse(Follow.objects.exists())

    def test_hosts_waiting_for_review_cannot_be_followed_or_found(self):
        waiting = make_user("ascom", account_type="host", email_verified=True, application="pending", first_name="ASCOM")
        self.client.force_login(self.anna)
        self.client.post(reverse("follow_toggle", args=[waiting.username]))
        self.assertFalse(Follow.objects.exists())
        response = self.client.get(reverse("connections"), {"q": "ascom"})
        self.assertEqual(response.context["results"], [])
        response = self.client.get(reverse("connections"), {"q": "wk"})
        self.assertEqual([r["person"] for r in response.context["results"]], [self.host])

    def test_students_cannot_be_followed_and_hosts_cannot_follow(self):
        bert = make_user("bert")
        self.client.force_login(self.anna)
        self.client.post(reverse("follow_toggle", args=["bert"]))
        self.client.force_login(self.host)
        self.client.post(reverse("follow_toggle", args=[make_host("pk").username]))
        self.assertFalse(Follow.objects.exists())
        self.assertIsNotNone(bert)


class UserPageTests(TestCase):
    def setUp(self):
        self.host = make_host()
        self.event = make_event(self.host, title="Openingscantus")
        self.anna = make_user("anna")
        self.bert = make_user("bert")
        self.carl = make_user("carl")
        make_friends(self.anna, self.carl)
        Attendance.objects.create(user=self.anna, event=self.event)

    def page(self, viewer, username):
        if viewer:
            self.client.force_login(viewer)
        return self.client.get(reverse("user_page", args=[username]))

    def test_menu_shows_your_username_linking_to_your_public_page(self):
        url = reverse("user_page", args=["anna"])
        response = self.page(self.anna, "anna")
        self.assertContains(response, f'<a href="{url}" title="Your public page" class="active" aria-current="page">anna</a>', html=True)
        self.assertContains(response, '<button type="submit">Log out</button>', html=True)
        # On someone else's page your own name isn't the active tab
        response = self.page(self.anna, "bert")
        self.assertContains(response, f'<a href="{url}" title="Your public page">anna</a>', html=True)

    def test_strangers_only_see_the_friend_count(self):
        response = self.page(self.bert, "anna")
        self.assertEqual(response.context["friend_count"], 1)
        self.assertNotIn("going", response.context)
        self.assertNotContains(response, "Openingscantus")
        self.assertNotContains(response, "carl")
        self.assertContains(response, "Only for friends")

    def test_friends_see_events_and_other_friends(self):
        make_friends(self.bert, self.anna)
        response = self.page(self.bert, "anna")
        self.assertContains(response, "Openingscantus")
        self.assertContains(response, "carl")

    def test_logged_out_visitors_see_the_public_part(self):
        response = self.page(None, "anna")
        self.assertEqual(response.status_code, 200)
        self.assertNotContains(response, "Openingscantus")

    def test_host_page_always_shows_organised_events(self):
        Follow.objects.create(follower=self.bert, host=self.host)
        response = self.page(None, self.host.username)
        self.assertContains(response, "Openingscantus")
        self.assertEqual(response.context["follower_count"], 1)


class ConnectionsTests(TestCase):
    def setUp(self):
        self.host = make_host()
        self.other_host = make_host("pk")
        self.anna = make_user("anna")
        self.bert = make_user("bert")
        make_friends(self.anna, self.bert)
        Follow.objects.create(follower=self.anna, host=self.host)
        self.friend_event = make_event(self.other_host, title="TD Neon Night")
        self.host_event = make_event(self.host, title="Openingscantus")
        make_event(self.other_host, title="Old party", starts_at=timezone.now() - timedelta(days=3))
        Attendance.objects.create(user=self.bert, event=self.friend_event)
        self.client.force_login(self.anna)

    def test_friends_tab_lists_events_friends_go_to(self):
        response = self.client.get(reverse("connections"))
        self.assertEqual([e.title for e in response.context["events"]], ["TD Neon Night"])
        self.assertEqual(response.context["events"][0].friends, [self.bert])
        self.assertEqual(response.context["tab_counts"], {"friends": 1, "hosts": 1})

    def test_hosts_tab_lists_events_of_followed_hosts(self):
        response = self.client.get(reverse("connections"), {"tab": "hosts"})
        self.assertEqual([e.title for e in response.context["events"]], ["Openingscantus"])

    def test_find_people(self):
        response = self.client.get(reverse("connections"), {"q": "ber"})
        self.assertEqual(response.context["results"], [{"person": self.bert, "state": "friends"}])
        response = self.client.get(reverse("connections"), {"q": "b"})
        self.assertTrue(response.context["search_too_short"])

    def test_hosts_have_no_connections_page(self):
        self.client.force_login(self.host)
        response = self.client.get(reverse("connections"))
        self.assertRedirects(response, reverse("user_page", args=[self.host.username]))


class FriendsGoingTests(TestCase):
    def setUp(self):
        self.event = make_event(make_host(), title="Openingscantus")
        self.anna = make_user("anna")
        self.bert = make_user("bert")
        self.carl = make_user("carl")
        make_friends(self.anna, self.bert)
        Attendance.objects.create(user=self.bert, event=self.event)
        Attendance.objects.create(user=self.carl, event=self.event)  # not a friend
        self.client.force_login(self.anna)

    def test_event_page_shows_friends_going(self):
        response = self.client.get(reverse("event_detail", args=[self.event.pk]))
        self.assertEqual(response.context["friends_going"], [self.bert])
        self.assertContains(response, "Friends going: <strong>1</strong>", html=False)

    def test_cards_show_the_number(self):
        response = self.client.get(reverse("event_list"))
        event = response.context["events"][0]
        self.assertEqual((event.going_count, event.friends_going), (2, 1))
        self.assertContains(response, 'class="friends-going"')

    def test_without_friends_no_number(self):
        self.client.force_login(self.carl)
        response = self.client.get(reverse("event_list"))
        self.assertEqual(response.context["events"][0].friends_going, 0)
        self.assertNotContains(response, 'class="friends-going"')
