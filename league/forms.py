from django import forms

from events.models import CODE_ALPHABET, CODE_LENGTH


class CheckInForm(forms.Form):
    code = forms.CharField(
        label="Check-in code",
        min_length=CODE_LENGTH,
        max_length=CODE_LENGTH,
        widget=forms.TextInput(attrs={
            "pattern": f"[{CODE_ALPHABET}{CODE_ALPHABET.lower()}]{{{CODE_LENGTH}}}",
            "title": f"{CODE_LENGTH} letters or digits, as shown at the event",
            "autocomplete": "off",
            "autocapitalize": "characters",
            "spellcheck": "false",
            "inputmode": "text",
            "placeholder": "ABC123",
            "autofocus": True,
        }),
    )

    def clean_code(self):
        code = self.cleaned_data["code"].strip().upper()
        if any(ch not in CODE_ALPHABET for ch in code):
            raise forms.ValidationError("That isn't a valid code: use the letters and digits shown at the event.")
        return code
