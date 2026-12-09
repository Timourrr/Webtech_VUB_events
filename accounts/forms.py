from django import forms
from django.conf import settings
from django.urls import reverse_lazy
from django.contrib.auth.forms import AuthenticationForm, UserCreationForm

from .models import OrganisationApplication, User

USERNAME_PATTERN = r"[\w.@+\-]+"
USERNAME_TITLE = "3–150 characters: letters, digits and @ . + - _ only"
VUB_ADDRESS_ERROR = f"Individual hosts need their VUB address (firstname.lastname@{settings.VUB_EMAIL_DOMAIN})."


def is_vub_address(email):
    return email.lower().endswith("@" + settings.VUB_EMAIL_DOMAIN)


class RegisterForm(UserCreationForm):
    INDIVIDUAL, ORGANISATION = "individual", "organisation"

    email = forms.EmailField(
        required=True,
        help_text="Students: a confirmed VUB address gives you the ✔ VUB badge.",
    )
    # Only for hosts (auth.js shows them when they're needed; clean() checks them)
    host_kind = forms.ChoiceField(
        label="I'm hosting as", required=False,
        choices=[("", "Choose…"), (INDIVIDUAL, "Myself (VUB student or staff)"),
                 (ORGANISATION, "A circle, student group or organisation")],
    )
    organisation_name = forms.CharField(label="Name of the organisation", max_length=150, required=False)
    organisation_kind = forms.ChoiceField(
        label="Type of organisation", required=False,
        choices=[("", "Choose…")] + OrganisationApplication.Kind.choices,
    )
    official_channels = forms.CharField(
        label="Official channels", max_length=500, required=False,
        widget=forms.Textarea(attrs={"rows": 3}),
        help_text="Website, Instagram, official email address… We contact you there to check the account is really yours.",
    )
    contact_person = forms.CharField(
        label="Your name and role", max_length=120, required=False,
        help_text="e.g. Jan Peeters, praeses",
    )

    field_order = [
        "username", "email", "password1", "password2", "account_type", "host_kind",
        "organisation_name", "organisation_kind", "circle", "official_channels", "contact_person",
    ]

    class Meta:
        model = User
        fields = ["username", "email", "account_type", "circle"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["account_type"].label = "I want to"
        self.fields["circle"].label = "My student circle (optional)"
        self.fields["circle"].empty_label = "No circle"
        self.fields["username"].widget.attrs.update({
            "minlength": "3",
            "pattern": USERNAME_PATTERN,
            "title": USERNAME_TITLE,
            "autocomplete": "username",
            # AJAX availability check (see auth.js)
            "data-check-url": reverse_lazy("check_username"),
        })
        self.fields["email"].widget.attrs.update({"placeholder": "name@vub.be", "autocomplete": "email"})
        self.fields["password1"].widget.attrs.update({"minlength": "8"})
        self.fields["password2"].widget.attrs.update({"minlength": "8"})

    def clean_email(self):
        email = self.cleaned_data["email"].lower()
        if User.objects.filter(email__iexact=email).exists():
            raise forms.ValidationError("An account with this email address already exists.")
        return email

    @property
    def is_organisation(self):
        data = self.cleaned_data
        return data.get("account_type") == User.AccountType.HOST and data.get("host_kind") == self.ORGANISATION

    def clean(self):
        data = super().clean()
        if data.get("account_type") != User.AccountType.HOST:
            return data  # students can use any address

        host_kind = data.get("host_kind")
        if not host_kind:
            self.add_error("host_kind", "Choose whether you host as yourself or as an organisation.")
        elif host_kind == self.INDIVIDUAL:
            if data.get("email") and not is_vub_address(data["email"]):
                self.add_error("email", VUB_ADDRESS_ERROR)
        else:
            for name in ("organisation_name", "organisation_kind", "official_channels", "contact_person"):
                if not data.get(name):
                    self.add_error(name, "We need this to check your organisation.")
            if data.get("organisation_kind") == OrganisationApplication.Kind.CIRCLE:
                circle = data.get("circle")
                if not circle:
                    self.add_error("circle", "Choose the circle you represent.")
                elif OrganisationApplication.objects.filter(
                    kind=OrganisationApplication.Kind.CIRCLE, user__circle=circle,
                ).exclude(status=OrganisationApplication.Status.REJECTED).exists():
                    self.add_error("circle", "This circle already has a host account. Ask your board for the login.")
        return data

    def save(self, commit=True):
        user = super().save(commit=False)
        if self.is_organisation:
            user.first_name = self.cleaned_data["organisation_name"]
            if self.cleaned_data["organisation_kind"] != OrganisationApplication.Kind.CIRCLE:
                user.circle = None  # only circles represent a circle
        if commit:
            user.save()
            self.save_m2m()
            if self.is_organisation:
                OrganisationApplication.objects.create(
                    user=user,
                    kind=self.cleaned_data["organisation_kind"],
                    official_channels=self.cleaned_data["official_channels"],
                    contact_person=self.cleaned_data["contact_person"],
                )
        return user


class LoginForm(AuthenticationForm):
    """Login form with HTML5 constraint attributes so the browser validates it
    before it is sent. Django still validates it again on the server."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["username"].widget.attrs.update({
            "required": True,
            "minlength": "3",
            "maxlength": "150",
            "pattern": USERNAME_PATTERN,
            "title": USERNAME_TITLE,
            "autocomplete": "username",
            "autofocus": True,
        })
        self.fields["password"].widget.attrs.update({
            "required": True,
            "autocomplete": "current-password",
        })


class ProfileForm(forms.ModelForm):
    class Meta:
        model = User
        fields = ["first_name", "last_name", "email", "circle", "bio"]
        labels = {"first_name": "First name / organisation name"}
        widgets = {"bio": forms.Textarea(attrs={"rows": 4, "maxlength": 500})}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if self.instance.is_organisation:
            # Checked in the review: changing them would skip that check
            for name in ("first_name", "last_name", "circle"):
                self.fields[name].disabled = True
                self.fields[name].help_text = "Checked in our review. Email us to change it."

    def clean_email(self):
        email = self.cleaned_data["email"].lower()
        if User.objects.filter(email__iexact=email).exclude(pk=self.instance.pk).exists():
            raise forms.ValidationError("An account with this email address already exists.")
        if self.instance.is_host and not self.instance.is_organisation and not is_vub_address(email):
            raise forms.ValidationError(VUB_ADDRESS_ERROR)
        return email


class ReviewForm(forms.Form):
    """A site owner approves or rejects an organisation (the two submit buttons send `decision`)."""
    decision = forms.ChoiceField(choices=[
        (OrganisationApplication.Status.APPROVED, "Approve"),
        (OrganisationApplication.Status.REJECTED, "Reject"),
    ])
    review_note = forms.CharField(
        label="How did you check this?", max_length=1000,
        widget=forms.Textarea(attrs={"rows": 3, "maxlength": 1000}),
        help_text="e.g. Confirmed by the praeses in an Instagram DM to @wk_vub on 2 December.",
    )
