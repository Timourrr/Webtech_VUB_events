from .models import Friendship
from .services import can_have_friends


def friend_requests(request):
    """Friend requests waiting for an answer, shown next to "My connections" in the menu."""
    user = getattr(request, "user", None)
    if not can_have_friends(user):
        return {}
    pending = Friendship.objects.filter(to_user=user, status=Friendship.Status.PENDING)
    return {"friend_requests_count": pending.count()}
