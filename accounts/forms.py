from django import forms
from django.urls import reverse_lazy
from django.contrib.auth.forms import AuthenticationForm, UserCreationForm

from .models import User

USERNAME_PATTERN = r"[\w.@+\-]+"
USERNAME_TITLE = "3–150 characters: letters, digits and @ . + - _ only"


class RegisterForm(UserCreationForm):
    email = forms.EmailField(required=True)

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

    def clean_email(self):
        email = self.cleaned_data["email"].lower()
        if User.objects.filter(email__iexact=email).exclude(pk=self.instance.pk).exists():
            raise forms.ValidationError("An account with this email address already exists.")
        return email
