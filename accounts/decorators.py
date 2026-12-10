"""Who may do what. Students can join events right away; hosts only once they passed
their check (see User.is_verified); reviews are for the site owners (staff)."""
from functools import wraps

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.http import JsonResponse
from django.shortcuts import redirect


def not_active_reason(user):
    """Why a host can't do this yet (the banner at the top of each page says the same)."""
    if not user.email_verified:
        return "Confirm your email address first: we sent you a link."
    if user.is_organisation:
        if user.organisation_application.status == user.organisation_application.Status.REJECTED:
            return "Your organisation wasn't approved, so this account can't do that."
        return "We're still checking your organisation. You can do this once it's approved."
    return "Individual hosts need a confirmed VUB address (firstname.lastname@vub.be)."


def _refuse(request, reason):
    # Same JSON format the AJAX views already use for their errors
    if request.headers.get("x-requested-with") == "XMLHttpRequest":
        return JsonResponse({"ok": False, "error": reason}, status=403)
    messages.error(request, reason)
    return redirect("profile")


def participant_required(view):
    """Logged-in users who may join events, comment and check in."""
    @wraps(view)
    @login_required
    def wrapper(request, *args, **kwargs):
        if not request.user.can_participate:
            return _refuse(request, not_active_reason(request.user))
        return view(request, *args, **kwargs)
    return wrapper


def host_required(view):
    """Only hosts that passed their check may use this view."""
    @wraps(view)
    @login_required
    def wrapper(request, *args, **kwargs):
        if not request.user.is_host:
            raise PermissionDenied("Only hosts can do this.")
        if not request.user.can_host:
            return _refuse(request, not_active_reason(request.user))
        return view(request, *args, **kwargs)
    return wrapper


def superaccount_required(view):
    """Only the site owners (staff accounts) may review organisations."""
    @wraps(view)
    @login_required
    def wrapper(request, *args, **kwargs):
        if not request.user.is_staff:
            raise PermissionDenied("Only the site owners can review organisations.")
        return view(request, *args, **kwargs)
    return wrapper
