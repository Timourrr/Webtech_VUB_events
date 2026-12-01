from .models import OrganisationApplication


def review_count(request):
    """Organisations waiting for review, shown to site owners in the menu."""
    user = getattr(request, "user", None)
    if not (user and user.is_authenticated and user.is_staff):
        return {}
    pending = OrganisationApplication.objects.filter(status=OrganisationApplication.Status.PENDING)
    return {"pending_reviews": pending.count()}
