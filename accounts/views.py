import time

from django.contrib import messages
from django.contrib.auth import login, update_session_auth_hash
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.db.models import Count
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.utils.encoding import force_str
from django.utils.http import urlsafe_base64_decode
from django.views.decorators.http import require_GET, require_POST

from league.badges import badges_for
from league.services import user_points
from social.services import with_friends_going

from .decorators import superaccount_required
from .emails import needs_verification_email, notify_reviewers, send_review_decision, send_verification_email
from .forms import PasswordForm, ProfileForm, RegisterForm, ReviewForm
from .models import OrganisationApplication, User
from .tokens import email_verification_token

RESEND_WAIT_SECONDS = 60


def _send_link(request, user):
    send_verification_email(request, user)
    request.session["verification_sent_at"] = time.time()


def register(request):
    if request.method == "POST":
        form = RegisterForm(request.POST)
        if form.is_valid():
            with transaction.atomic():
                user = form.save()
            login(request, user)
            if needs_verification_email(user):
                _send_link(request, user)
            if user.is_organisation:
                notify_reviewers(request, user.organisation_application)
            if user.is_host:
                return redirect("check_email")
            if user.has_vub_email:
                messages.success(request, f"Welcome, {user.username}! Click the link we emailed you to get the ✔ VUB badge.")
            else:
                messages.success(request, f"Welcome, {user.username}!")
            return redirect("home")
    else:
        form = RegisterForm()
    return render(request, "registration/register.html", {"form": form})


@login_required
def check_email(request):
    """After a host registers: confirm your email (and wait for the review)."""
    return render(request, "accounts/check_email.html")


def verify_email(request, uidb64, token):
    try:
        user = User.objects.get(pk=force_str(urlsafe_base64_decode(uidb64)))
    except (TypeError, ValueError, OverflowError, User.DoesNotExist):
        user = None
    if user is None or not email_verification_token.check_token(user, token):
        return render(request, "accounts/verify_failed.html", status=400)

    user.email_verified = True
    user.save(update_fields=["email_verified"])
    if not user.is_host:
        messages.success(request, "Email confirmed: you now have the ✔ VUB badge.")
    elif user.can_host:
        messages.success(request, "Email confirmed: your host account is active. You can create events now.")
    elif user.is_organisation:
        messages.success(request, "Email confirmed. We'll check your organisation and email you when it's approved.")
    else:
        messages.success(request, "Email confirmed.")
    return redirect("profile" if request.user.is_authenticated else "login")


@require_POST
@login_required
def resend_verification(request):
    user = request.user
    if not needs_verification_email(user):
        messages.info(request, "There's nothing to confirm for this email address.")
    elif time.time() - request.session.get("verification_sent_at", 0) < RESEND_WAIT_SECONDS:
        messages.error(request, "We just sent you a link. Wait a minute before asking for a new one.")
    else:
        _send_link(request, user)
        messages.success(request, f"We sent a new link to {user.email}.")
    return redirect("profile")


@require_GET
def check_username(request):
    """AJAX: is this username still free? (Your own name counts as free: My events can change its capitals.)"""
    username = request.GET.get("username", "").strip()
    taken = User.objects.filter(username__iexact=username).exclude(pk=request.user.pk).exists()
    return JsonResponse({"username": username, "available": bool(username) and not taken})


@login_required
def profile(request):
    """My events. Two forms post here: the Account details (✎ → Apply) and Change password."""
    user = request.user
    form = ProfileForm(instance=user)
    password_form = PasswordForm(user)
    editing = "edit" in request.GET  # ✎ without JavaScript, or "Edit my profile" on your public page

    if request.method == "POST" and request.POST.get("form") == "password":
        password_form = PasswordForm(user, request.POST)
        if password_form.is_valid():
            password_form.save()
            update_session_auth_hash(request, user)  # a new password logs out every session, but not this one
            messages.success(request, "Your password was changed.")
            return redirect("profile")
    elif request.method == "POST":
        # A copy of the account: if Apply fails, the rest of the page still shows the saved data
        form = ProfileForm(request.POST, instance=User.objects.get(pk=user.pk))
        if form.is_valid():
            if form.has_changed():
                email_changed = "email" in form.changed_data
                if email_changed:
                    form.instance.email_verified = False  # the new address isn't confirmed yet
                account = form.save()
                messages.success(request, "Your account details were updated.")
                if "username" in form.changed_data:
                    messages.info(request, f"From now on you log in as {account.username}.")
                if email_changed and needs_verification_email(account):
                    _send_link(request, account)
                    messages.info(request, f"We sent a link to {account.email} to confirm your new address.")
            return redirect("profile")
        editing = True

    now = timezone.now()
    context = {
        "form": form,
        "password_form": password_form,
        "editing": editing,
        "going_upcoming": with_friends_going(user.attending_events.filter(starts_at__gte=now).select_related("host"), user),
        "going_past": user.attending_events.filter(starts_at__lt=now).select_related("host")[:10],
        "hosted": user.hosted_events.all() if user.is_host else None,
        "badges": badges_for(user),
        "points": user_points(user),
    }
    return render(request, "accounts/profile.html", context)


# ---------- reviews (site owners only) ----------

@superaccount_required
def review_list(request):
    status = request.GET.get("status", OrganisationApplication.Status.PENDING)
    if status not in OrganisationApplication.Status.values:
        status = OrganisationApplication.Status.PENDING
    counts = dict(OrganisationApplication.objects.values_list("status").annotate(n=Count("pk")))
    return render(request, "accounts/review_list.html", {
        "status": status,
        "tabs": [(value, label, counts.get(value, 0)) for value, label in OrganisationApplication.Status.choices],
        "applications": OrganisationApplication.objects.filter(status=status)
                        .select_related("user", "user__circle", "reviewed_by"),
    })


@superaccount_required
def review_detail(request, pk):
    application = get_object_or_404(
        OrganisationApplication.objects.select_related("user", "user__circle", "reviewed_by"), pk=pk,
    )
    form = ReviewForm(request.POST or None, initial={"review_note": application.review_note})
    if request.method == "POST" and form.is_valid():
        application.status = form.cleaned_data["decision"]
        application.review_note = form.cleaned_data["review_note"]
        application.reviewed_by = request.user
        application.reviewed_at = timezone.now()
        application.save()
        send_review_decision(request, application)
        messages.success(request, f"{application.user.display_name}: {application.get_status_display().lower()}.")
        return redirect("review_list")
    return render(request, "accounts/review_detail.html", {"application": application, "form": form})
