"""The friend and follow rules, shared by the social pages, the event pages and the event cards."""
from django.conf import settings
from django.db import transaction
from django.db.models import Count, IntegerField, Q, Value
from django.utils import timezone

from accounts.models import User

from .models import Follow, Friendship


class SocialError(Exception):
    """An action that isn't allowed; the message is shown to the user."""


def can_have_friends(user):
    """Only individual students have friends and follow hosts. Hosts can only be followed."""
    return bool(user is not None and user.is_authenticated and not user.is_host)


# ---------- friends ----------

def friend_ids(user):
    """The ids of the user's friends (accepted requests, in either direction)."""
    if not can_have_friends(user):
        return set()
    pairs = (Friendship.objects.filter(status=Friendship.Status.ACCEPTED)
             .filter(Q(from_user=user) | Q(to_user=user))
             .values_list("from_user_id", "to_user_id"))
    return {to_id if from_id == user.pk else from_id for from_id, to_id in pairs}


def friends_of(user):
    return User.objects.filter(pk__in=friend_ids(user)).select_related("circle").order_by("username")


def friendship_between(a, b):
    return Friendship.objects.filter(Q(from_user=a, to_user=b) | Q(from_user=b, to_user=a)).first()


def friend_state(viewer, other):
    """How the viewer relates to another student: 'self', 'friends', 'sent' (viewer asked),
    'received' (the other asked) or 'none'."""
    if viewer.pk == other.pk:
        return "self"
    friendship = friendship_between(viewer, other)
    if friendship is None:
        return "none"
    if friendship.is_accepted:
        return "friends"
    return "sent" if friendship.from_user_id == viewer.pk else "received"


def send_friend_request(from_user, to_user):
    """Ask to be friends. If the other student already asked you, this accepts their request.
    Returns 'sent', 'accepted' or 'friends' (already friends)."""
    if not can_have_friends(from_user) or to_user.is_host:
        raise SocialError("Only students can be friends. You can follow hosts instead.")
    if from_user.pk == to_user.pk:
        raise SocialError("You can't add yourself as a friend.")

    with transaction.atomic():
        friendship = friendship_between(from_user, to_user)
        if friendship is None:
            Friendship.objects.create(from_user=from_user, to_user=to_user)
            return "sent"
        if friendship.is_accepted:
            return "friends"
        if friendship.from_user_id == to_user.pk:  # they asked first: accept
            friendship.status = Friendship.Status.ACCEPTED
            friendship.accepted_at = timezone.now()
            friendship.save(update_fields=["status", "accepted_at"])
            return "accepted"
        return "sent"


def remove_friendship(user, other):
    """Unfriend, cancel your own request or decline theirs. Returns what it was before."""
    state = friend_state(user, other)
    Friendship.objects.filter(Q(from_user=user, to_user=other) | Q(from_user=other, to_user=user)).delete()
    return state


def incoming_requests(user):
    return Friendship.objects.filter(to_user=user, status=Friendship.Status.PENDING).select_related("from_user")


def outgoing_requests(user):
    return Friendship.objects.filter(from_user=user, status=Friendship.Status.PENDING).select_related("to_user")


# ---------- follows ----------

def is_following(user, host):
    return can_have_friends(user) and Follow.objects.filter(follower=user, host=host).exists()


def toggle_follow(user, host):
    """Follow or unfollow a host. Returns True if the user follows the host now."""
    if not can_have_friends(user):
        raise SocialError("Only students can follow hosts.")
    if not host.is_host:
        raise SocialError("You can only follow hosts. Add students as friends instead.")
    deleted, _ = Follow.objects.filter(follower=user, host=host).delete()
    if deleted:
        return False
    if not host.can_host:  # unfollowing always works, following only once the host passed its check
        raise SocialError(f"{host.display_name} isn't checked yet, so you can't follow it.")
    Follow.objects.create(follower=user, host=host)
    return True


def active_people():
    """Users that "Find people" shows: students, and hosts that passed their check
    (the same rules as User.can_host). Hosts waiting for review or rejected stay hidden."""
    organisation_ok = Q(organisation_application__status="approved")
    individual_ok = Q(organisation_application__isnull=True, email__iendswith="@" + settings.VUB_EMAIL_DOMAIN)
    active_host = Q(account_type=User.AccountType.HOST, email_verified=True) & (organisation_ok | individual_ok)
    return User.objects.filter(is_active=True).filter(Q(account_type=User.AccountType.GUEST) | active_host)


def followed_hosts(user):
    return User.objects.filter(followers__follower=user).order_by("first_name", "username")


# ---------- events ----------

def with_friends_going(events, user):
    """Add `friends_going` to each event: how many of the user's friends said "I'm going"."""
    ids = friend_ids(user)
    if not ids:
        return events.annotate(friends_going=Value(0, output_field=IntegerField()))
    return events.annotate(friends_going=Count("attendance", filter=Q(attendance__user_id__in=ids), distinct=True))
