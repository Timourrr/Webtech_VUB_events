from django.contrib import messages
from django.http import JsonResponse
from django.shortcuts import redirect, render
from django.views.decorators.http import require_GET

from accounts.decorators import participant_required

from . import services
from .forms import CheckInForm


def _is_ajax(request):
    return request.headers.get("x-requested-with") == "XMLHttpRequest"


@participant_required
def checkin(request):
    form = CheckInForm(request.POST or None)
    if request.method == "POST":
        error = None
        if form.is_valid():
            try:
                result = services.check_in(request.user, form.cleaned_data["code"])
            except services.CheckInError as exc:
                error = str(exc)
                form.add_error("code", error)
        else:
            error = form.errors["code"][0]

        if _is_ajax(request):
            if error:
                return JsonResponse({"ok": False, "error": error}, status=400)
            return JsonResponse({
                "ok": True,
                "points": result.points,
                "event": result.event.title,
                "event_url": result.event.get_absolute_url(),
                "circle": result.circle.short_name if result.circle else None,
                "total": services.user_points(request.user),
            })
        if not error:
            circle = f" for {result.circle.short_name}" if result.circle else ""
            messages.success(request, f"Checked in at {result.event.title}: +{result.points} Kringpunten{circle}!")
            return redirect("leaderboard")

    return render(request, "league/checkin.html", {
        "form": form,
        "my_points": services.user_points(request.user),
    })


def leaderboard(request):
    return render(request, "league/leaderboard.html", {
        "standings": services.circle_standings(),
        "students": services.top_students(),
        "semester_start": services.semester_start(),
        "data": _league_data(),
    })


@require_GET
def api_league(request):
    """Live leaderboard data, polled by the leaderboard page (and open to third parties)."""
    response = JsonResponse(_league_data())
    response["Access-Control-Allow-Origin"] = "*"
    return response


def _league_data():
    return {
        "semester_start": services.semester_start().isoformat(),
        "circles": services.circle_standings(),
        "students": services.top_students(),
        "venues": services.venue_ownership(),
    }
