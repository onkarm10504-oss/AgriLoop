import re
from django import forms
from django.contrib.auth.forms import UserCreationForm
from django.contrib.auth.models import User
from .locations_data import (
    DISTRICT_SUBDISTRICTS,
    get_all_subdistrict_choices,
    get_district_choices,
)

EQUIPMENT_TYPE_CHOICES = [
    ("tractor", "Tractor"),
    ("sprayer", "Sprayer"),
    ("tiller", "Tiller"),
    ("seed_drill", "Seed Drill"),
    ("other", "Other Machinery"),
]

MATERIAL_TYPE_CHOICES = [
    ("straw", "Straw"),
    ("husk", "Husk"),
    ("crop_residue", "Crop Residue"),
    ("other", "Other Farm By-Product"),
]

CONDITION_CHOICES = [
    ("dry_baled", "Dry & Baled"),
    ("clean_dry", "Clean & Dry"),
    ("loose_raw", "Loose / Raw"),
]

REQUEST_TYPE_CHOICES = [
    ("material_exchange", "Material Exchange"),
    ("equipment_booking", "Equipment Booking"),
]

RATING_CHOICES = [
    (5, "5 — Excellent"),
    (4, "4 — Good"),
    (3, "3 — Fair"),
    (2, "2 — Below Average"),
    (1, "1 — Poor"),
]


class UserRegistrationForm(UserCreationForm):
    full_name = forms.CharField(
        max_length=120,
        widget=forms.TextInput(attrs={"class": "form-control", "placeholder": "Full Name"}),
    )
    phone = forms.CharField(
        max_length=15,
        required=False,
        widget=forms.TextInput(attrs={"class": "form-control", "placeholder": "Mobile Number (optional)"}),
    )
    district = forms.ChoiceField(
        choices=get_district_choices(),
        widget=forms.Select(attrs={"class": "form-select", "id": "id_district"}),
    )
    sub_district = forms.ChoiceField(
        choices=get_all_subdistrict_choices(),
        widget=forms.Select(attrs={"class": "form-select", "id": "id_sub_district"}),
    )
    village = forms.CharField(
        max_length=120,
        widget=forms.TextInput(attrs={"class": "form-control", "placeholder": "Enter Village / Town name"}),
    )
    pincode = forms.CharField(
        max_length=6,
        min_length=6,
        widget=forms.TextInput(
            attrs={
                "class": "form-control",
                "placeholder": "6-digit PIN Code (e.g., 414302)",
                "maxlength": "6",
            }
        ),
    )

    class Meta:
        model = User
        fields = (
            "username",
            "full_name",
            "phone",
            "district",
            "sub_district",
            "village",
            "pincode",
            "password1",
            "password2",
        )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field_name in ("username", "password1", "password2"):
            self.fields[field_name].widget.attrs.update({"class": "form-control"})

    def clean_pincode(self):
        pin = self.cleaned_data.get("pincode", "").strip()
        if not re.fullmatch(r"\d{6}", pin):
            raise forms.ValidationError("Enter a valid 6-digit numeric PIN code.")
        return pin

    def clean(self):
        cleaned = super().clean()
        district = cleaned.get("district")
        sub_district = cleaned.get("sub_district")
        if district and sub_district and sub_district not in DISTRICT_SUBDISTRICTS.get(district, []):
            self.add_error(
                "sub_district",
                "Selected Sub-District does not belong to the chosen District.",
            )
        return cleaned


class ProfileAddressForm(forms.Form):
    full_name = forms.CharField(
        max_length=120,
        widget=forms.TextInput(attrs={"class": "form-control form-control-sm"}),
    )
    phone = forms.CharField(
        max_length=15,
        required=False,
        widget=forms.TextInput(attrs={"class": "form-control form-control-sm"}),
    )
    district = forms.ChoiceField(
        choices=get_district_choices(),
        widget=forms.Select(attrs={"class": "form-select form-select-sm", "id": "id_edit_district"}),
    )
    sub_district = forms.ChoiceField(
        choices=get_all_subdistrict_choices(),
        widget=forms.Select(attrs={"class": "form-select form-select-sm", "id": "id_edit_sub_district"}),
    )
    village = forms.CharField(
        max_length=120,
        widget=forms.TextInput(attrs={"class": "form-control form-control-sm"}),
    )
    pincode = forms.CharField(
        max_length=6,
        min_length=6,
        widget=forms.TextInput(attrs={"class": "form-control form-control-sm", "maxlength": "6"}),
    )

    def clean_pincode(self):
        pin = self.cleaned_data.get("pincode", "").strip()
        if not re.fullmatch(r"\d{6}", pin):
            raise forms.ValidationError("Enter a valid 6-digit numeric PIN code.")
        return pin

    def clean(self):
        cleaned = super().clean()
        district = cleaned.get("district")
        sub_district = cleaned.get("sub_district")
        if district and sub_district and sub_district not in DISTRICT_SUBDISTRICTS.get(district, []):
            self.add_error("sub_district", "Selected Sub-District does not belong to the chosen District.")
        return cleaned


class EquipmentListingForm(forms.Form):
    title = forms.CharField(
        max_length=120,
        widget=forms.TextInput(attrs={"class": "form-control", "placeholder": "e.g., 45 HP Tractor"}),
    )
    equipment_type = forms.ChoiceField(
        choices=EQUIPMENT_TYPE_CHOICES,
        widget=forms.Select(attrs={"class": "form-select"}),
    )
    description = forms.CharField(
        required=False,
        widget=forms.Textarea(attrs={"class": "form-control", "rows": 2, "placeholder": "Specifications or usage notes"}),
    )
    rental_price_per_day = forms.IntegerField(
        min_value=1,
        widget=forms.NumberInput(attrs={"class": "form-control", "placeholder": "e.g., 1200"}),
    )
    location = forms.CharField(
        max_length=120,
        widget=forms.TextInput(attrs={"class": "form-control", "placeholder": "e.g., Parner, Maharashtra"}),
    )
    available_from = forms.DateField(
        widget=forms.DateInput(attrs={"class": "form-control", "type": "date"}),
    )
    available_to = forms.DateField(
        widget=forms.DateInput(attrs={"class": "form-control", "type": "date"}),
    )
    photo = forms.ImageField(
        required=False,
        widget=forms.ClearableFileInput(attrs={"class": "form-control"}),
    )


class MaterialListingForm(forms.Form):
    title = forms.CharField(
        max_length=120,
        widget=forms.TextInput(attrs={"class": "form-control", "placeholder": "e.g., Dried Sugarcane Trash"}),
    )
    material_type = forms.ChoiceField(
        choices=MATERIAL_TYPE_CHOICES,
        widget=forms.Select(attrs={"class": "form-select"}),
    )
    quantity_kg = forms.IntegerField(
        min_value=1,
        widget=forms.NumberInput(attrs={"class": "form-control", "placeholder": "Quantity in kg"}),
    )
    condition = forms.ChoiceField(
        choices=CONDITION_CHOICES,
        widget=forms.Select(attrs={"class": "form-select"}),
    )
    intended_use = forms.CharField(
        max_length=120,
        widget=forms.TextInput(attrs={"class": "form-control", "placeholder": "e.g., Mulching, Composting, Fodder"}),
    )
    collection_location = forms.CharField(
        max_length=120,
        widget=forms.TextInput(attrs={"class": "form-control", "placeholder": "e.g., Supa, Maharashtra"}),
    )
    collection_notes = forms.CharField(
        required=False,
        widget=forms.Textarea(attrs={"class": "form-control", "rows": 2, "placeholder": "Pickup window or loading details"}),
    )
    photo = forms.ImageField(
        required=False,
        widget=forms.ClearableFileInput(attrs={"class": "form-control"}),
    )


class RequestSubmissionForm(forms.Form):
    request_type = forms.ChoiceField(
        choices=REQUEST_TYPE_CHOICES,
        widget=forms.Select(attrs={"class": "form-select"}),
    )
    item_title = forms.CharField(
        max_length=140,
        widget=forms.TextInput(attrs={"class": "form-control", "placeholder": "Equipment or material name"}),
    )
    requester_name = forms.CharField(
        max_length=120,
        required=False,
        widget=forms.TextInput(attrs={"class": "form-control", "placeholder": "Your username"}),
    )
    quantity_or_days = forms.IntegerField(
        min_value=1,
        widget=forms.NumberInput(attrs={"class": "form-control", "placeholder": "Days needed or quantity in kg"}),
    )
    start_date = forms.DateField(
        required=False,
        widget=forms.DateInput(attrs={"class": "form-control", "type": "date"}),
    )
    end_date = forms.DateField(
        required=False,
        widget=forms.DateInput(attrs={"class": "form-control", "type": "date"}),
    )
    notes = forms.CharField(
        required=False,
        widget=forms.Textarea(attrs={"class": "form-control", "rows": 2, "placeholder": "Collection notes or details"}),
    )


class FeedbackForm(forms.Form):
    rating = forms.ChoiceField(
        choices=RATING_CHOICES,
        widget=forms.Select(attrs={"class": "form-select form-select-sm"}),
    )
    comment = forms.CharField(
        required=False,
        widget=forms.TextInput(
            attrs={"class": "form-control form-control-sm", "placeholder": "Feedback or collection note"}
        ),
    )