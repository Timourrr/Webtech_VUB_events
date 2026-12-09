from django import forms
from django.utils import timezone

from .models import BRUSSELS_LAT, BRUSSELS_LNG, Comment, Event

DATETIME_FORMAT = "%Y-%m-%dT%H:%M"


class DateTimeLocalInput(forms.DateTimeInput):
    """HTML5 <input type="datetime-local">."""
    input_type = "datetime-local"

    def __init__(self, attrs=None):
        super().__init__(attrs=attrs, format=DATETIME_FORMAT)


class EventForm(forms.ModelForm):
    starts_at = forms.DateTimeField(widget=DateTimeLocalInput(), input_formats=[DATETIME_FORMAT])
    ends_at = forms.DateTimeField(widget=DateTimeLocalInput(), input_formats=[DATETIME_FORMAT], required=False)

    class Meta:
        model = Event
        fields = [
            "title", "category", "description", "starts_at", "ends_at",
            "location_name", "address", "latitude", "longitude", "is_outdoor", "price", "capacity",
        ]
        labels = {
            "starts_at": "Starts", "ends_at": "Ends (optional)",
            "location_name": "Venue", "price": "Price (€)",
        }
        widgets = {
            "title": forms.TextInput(attrs={"minlength": 3, "placeholder": "e.g. Openingscantus"}),
            "description": forms.Textarea(attrs={"rows": 6, "minlength": 10}),
            "location_name": forms.TextInput(attrs={"placeholder": "e.g. Kultuurkaffee"}),
            "address": forms.TextInput(attrs={"placeholder": "Pleinlaan 2, 1050 Elsene"}),
            "latitude": forms.NumberInput(attrs={
                "step": "any", "min": BRUSSELS_LAT[0], "max": BRUSSELS_LAT[1], "readonly": True,
            }),
            "longitude": forms.NumberInput(attrs={
                "step": "any", "min": BRUSSELS_LNG[0], "max": BRUSSELS_LNG[1], "readonly": True,
            }),
            "price": forms.NumberInput(attrs={"step": "0.50", "min": 0}),
            "capacity": forms.NumberInput(attrs={"min": 1}),
        }
        help_texts = {
            "latitude": "Click on the map to place the event.",
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if not self.instance.pk:
            self.fields["starts_at"].widget.attrs["min"] = timezone.localtime().strftime(DATETIME_FORMAT)

    def clean_starts_at(self):
        starts_at = self.cleaned_data["starts_at"]
        # New events can't be in the past; editing an old event is still allowed.
        if not self.instance.pk and starts_at < timezone.now():
            raise forms.ValidationError("The event can't start in the past.")
        return starts_at

    def clean(self):
        cleaned = super().clean()
        starts_at, ends_at = cleaned.get("starts_at"), cleaned.get("ends_at")
        if starts_at and ends_at and ends_at <= starts_at:
            self.add_error("ends_at", "The event must end after it starts.")
        return cleaned


class CommentForm(forms.ModelForm):
    """A new comment, or a reply when `reply_to` holds the id of another comment on the same event."""
    reply_to = forms.IntegerField(required=False, widget=forms.HiddenInput)

    def __init__(self, *args, event=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.event = event

    class Meta:
        model = Comment
        fields = ["body"]
        labels = {"body": "Add a comment"}
        widgets = {
            "body": forms.Textarea(attrs={
                "rows": 3, "maxlength": 1000, "minlength": 2,
                "placeholder": "Ask a question or tell others you're coming…",
            }),
        }

    def clean_body(self):
        body = self.cleaned_data["body"].strip()
        if len(body) < 2:
            raise forms.ValidationError("A comment needs at least 2 characters.")
        return body

    def clean_reply_to(self):
        """Returns the comment this replies to (or None). Replies stay one level deep:
        answering a reply puts the answer under the same top comment."""
        comment_id = self.cleaned_data.get("reply_to")
        if not comment_id:
            return None
        parent = Comment.objects.filter(pk=comment_id, event=self.event).first()
        if parent is None:
            raise forms.ValidationError("The comment you're replying to doesn't exist anymore.")
        return parent.parent or parent


class EventFilterForm(forms.Form):
    """Search / filter form on the Discover page (GET, never saved)."""
    q = forms.CharField(required=False, label="Search", widget=forms.TextInput(attrs={
        "type": "search", "placeholder": "Title, venue or host…", "autocomplete": "off",
    }))
    category = forms.ChoiceField(required=False, choices=[("", "All categories")] + Event.Category.choices)
    date_from = forms.DateField(required=False, label="From", widget=forms.DateInput(attrs={"type": "date"}))
    date_to = forms.DateField(required=False, label="Until", widget=forms.DateInput(attrs={"type": "date"}))
    free = forms.BooleanField(required=False, label="Free only")
    past = forms.BooleanField(required=False, label="Include past events")

    def clean(self):
        cleaned = super().clean()
        d_from, d_to = cleaned.get("date_from"), cleaned.get("date_to")
        if d_from and d_to and d_to < d_from:
            self.add_error("date_to", "'Until' must be after 'From'.")
        return cleaned
