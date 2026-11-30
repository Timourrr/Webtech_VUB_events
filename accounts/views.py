from django.contrib import messages
from django.contrib.auth import login
from django.contrib.auth.decorators import login_required
from django.http import JsonResponse
from django.shortcuts import redirect, render
from django.utils import timezone
from django.views.decorators.http import require_GET

from league.badges import badges_for
from league.services import user_points

from .forms import ProfileForm, RegisterForm
from .models import User


def register(request):
    if request.method == "POST":
        form = RegisterForm(request.POST)
        if form.is_valid():
            user = form.save()
            login(request, user)
            messages.success(request, f"Welcome, {user.username}!")
            return redirect("home")
    else:
        form = RegisterForm()
    return render(request, "registration/register.html", {"form": form})


@require_GET
def check_username(request):
    """AJAX: is this username still free?"""
    username = request.GET.get("username", "").strip()
    taken = User.objects.filter(username__iexact=username).exists()
    return JsonResponse({"username": username, "available": bool(username) and not taken})


@login_required
def profile(request):
    user = request.user
    if request.method == "POST":
        form = ProfileForm(request.POST, instance=user)
        if form.is_valid():
            form.save()
            messages.success(request, "Your profile was updated.")
            return redirect("profile")
    else:
        form = ProfileForm(instance=user)

    now = timezone.now()
    context = {
        "form": form,
        "going_upcoming": user.attending_events.filter(starts_at__gte=now).select_related("host"),
        "going_past": user.attending_events.filter(starts_at__lt=now).select_related("host")[:10],
        "hosted": user.hosted_events.all() if user.is_host else None,
        "badges": badges_for(user),
        "points": user_points(user),
    }
    return render(request, "accounts/profile.html", context)
