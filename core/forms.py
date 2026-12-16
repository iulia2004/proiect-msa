from allauth.account.forms import ChangePasswordForm, LoginForm, ResetPasswordKeyForm, SetPasswordForm, SignupForm
from django import forms
from django.contrib.auth import get_user_model
from django.utils import timezone

from .models import PET_LOCATIONS, PET_SPECIES, CareTask, Pet, Plant, Post, Comment, VaccineRule
from .validators import SPECIAL_CHARACTERS

INPUT = "w-full rounded-lg border border-stone-300 bg-white px-3 py-2"
DATE = forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d")
PHOTO = forms.FileInput(attrs={"accept": "image/*"})


class Styled:
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for f in self.fields.values():
            f.widget.attrs["class"] = INPUT


class PlantScanForm(Styled, forms.ModelForm):
    class Meta:
        model = Plant
        fields = ["photo", "name", "location"]
        widgets = {"photo": PHOTO}
        labels = {"name": "Name (optional)"}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["photo"].required = True


class PlantForm(Styled, forms.ModelForm):
    class Meta:
        model = Plant
        fields = ["name", "common_name", "species", "location", "photo"]
        widgets = {"photo": PHOTO}
        labels = {
            "name": "Plant name",
            "common_name": "Common name",
            "species": "Species (optional)",
            "photo": "Photo (optional)",
        }


class PetScanForm(Styled, forms.Form):
    photo = forms.ImageField(label="Photo of the pet", widget=PHOTO)


class PetForm(Styled, forms.ModelForm):
    class Meta:
        model = Pet
        fields = ["name", "species", "breed", "location", "birth_date", "weight_kg", "photo"]
        widgets = {"birth_date": DATE, "photo": PHOTO}
        labels = {"name": "Pet name"}


class SaveIdentifiedPetForm(Styled, forms.Form):
    name = forms.CharField(label="Pet name", max_length=120)
    species = forms.ChoiceField(label="Species", choices=PET_SPECIES)
    location = forms.ChoiceField(label="Where the pet lives", choices=PET_LOCATIONS)


class VaccineForm(Styled, forms.Form):
    rule = forms.ModelChoiceField(queryset=VaccineRule.objects.none(), label="Vaccine")
    given_on = forms.DateField(label="Date given", widget=DATE, initial=timezone.localdate)

    def __init__(self, pet, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["rule"].queryset = VaccineRule.objects.filter(species=pet.species)


class TaskForm(Styled, forms.ModelForm):
    class Meta:
        model = CareTask
        fields = ["kind", "title", "frequency_days", "next_due"]
        widgets = {"next_due": DATE}
        labels = {"frequency_days": "Repeat every (days)"}
        help_texts = {
            "frequency_days": "Optional: 1 = daily, 7 = weekly. Once you mark the reminder as done, it is rescheduled automatically. Leave empty for a one-time reminder."
        }

    def __init__(self, *args, kinds=None, **kwargs):
        super().__init__(*args, **kwargs)
        if kinds:
            self.fields["kind"].choices = kinds
        self.fields["title"].required = False
        self.fields["frequency_days"].required = False
        self.fields["frequency_days"].min_value = 1
        self.fields["frequency_days"].widget.attrs.update({
            "min": "1",
            "step": "1",
            "placeholder": "e.g. 1 for daily",
        })


class PostForm(Styled, forms.ModelForm):
    class Meta:
        model = Post
        fields = ["category", "title", "body"]
        widgets = {"body": forms.Textarea(attrs={"rows": 5})}


class CommentForm(Styled, forms.ModelForm):
    class Meta:
        model = Comment
        fields = ["body"]
        widgets = {"body": forms.Textarea(attrs={"rows": 3})}
        labels = {"body": "Write a comment"}


# --- allauth forms with friendlier labels ---

AUTH_LABELS = {
    "login": ("Email or username", "you@example.com or username"),
    "email": ("Email", "you@example.com"),
    "username": ("Username", "Choose a username"),
    "password": ("Password", "Your password"),
    "password1": ("Password", "Choose a password"),
    "password2": ("Confirm password", "Type the password again"),
    "remember": ("Remember me", None),
}


PASSWORD_HELP = (
    "At least 8 characters, with an uppercase letter, a lowercase letter, a number "
    f"and a special character ({' '.join(SPECIAL_CHARACTERS)})."
)


class AuthLabels:
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.label_suffix = ""
        for name, (label, placeholder) in AUTH_LABELS.items():
            if name in self.fields:
                self.fields[name].label = label
                if placeholder:
                    self.fields[name].widget.attrs["placeholder"] = placeholder
        if "password1" in self.fields:
            # One short line instead of Django's <ul> (a list inside the <p> from form.as_p breaks the layout).
            self.fields["password1"].help_text = PASSWORD_HELP


class FlaunaLoginForm(AuthLabels, LoginForm):
    pass


class FlaunaSignupForm(AuthLabels, SignupForm):
    first_name = forms.CharField(label="First name", max_length=150, widget=forms.TextInput(
        attrs={"placeholder": "Your first name", "autocomplete": "given-name"}))
    last_name = forms.CharField(label="Last name", max_length=150, widget=forms.TextInput(
        attrs={"placeholder": "Your last name", "autocomplete": "family-name"}))

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.order_fields(["first_name", "last_name", "username", "email", "password1", "password2"])

    def clean_first_name(self):
        return self.cleaned_data["first_name"].strip()

    def clean_last_name(self):
        return self.cleaned_data["last_name"].strip()

    def save(self, request):
        user = super().save(request)
        user.first_name = self.cleaned_data["first_name"]
        user.last_name = self.cleaned_data["last_name"]
        user.save(update_fields=["first_name", "last_name"])
        return user


class FlaunaResetPasswordKeyForm(AuthLabels, ResetPasswordKeyForm):
    pass


class NewPasswordLabels:
    """Labels for the change / set password forms on the account page."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.label_suffix = ""
        labels = {"oldpassword": "Current password", "password1": "New password", "password2": "Confirm new password"}
        for name, label in labels.items():
            if name in self.fields:
                self.fields[name].label = label
                self.fields[name].widget.attrs["placeholder"] = ""
        if "password1" in self.fields:
            self.fields["password1"].help_text = PASSWORD_HELP


class FlaunaChangePasswordForm(NewPasswordLabels, ChangePasswordForm):
    pass


class FlaunaSetPasswordForm(NewPasswordLabels, SetPasswordForm):
    pass


class AccountForm(Styled, forms.ModelForm):
    class Meta:
        model = get_user_model()
        fields = ["first_name", "last_name"]
        labels = {"first_name": "First name", "last_name": "Last name"}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for name in self.fields:
            self.fields[name].required = True

    def clean_first_name(self):
        return self.cleaned_data["first_name"].strip()

    def clean_last_name(self):
        return self.cleaned_data["last_name"].strip()
