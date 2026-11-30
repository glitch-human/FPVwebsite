import re
from django import forms
from django.contrib.auth.forms import AuthenticationForm, UserCreationForm
from django.contrib.auth.models import User
from .models import Component, Order, Article


class EmailLoginForm(AuthenticationForm):
    username = forms.EmailField(
        label='Email',
        widget=forms.EmailInput(attrs={'autofocus': True, 'autocomplete': 'email'}),
    )


class RegisterForm(UserCreationForm):
    email = forms.EmailField(
        required=True,
        widget=forms.EmailInput(attrs={'autocomplete': 'email'}),
    )

    class Meta:
        model = User
        fields = ('username', 'email', 'password1', 'password2')

    def clean_email(self):
        email = self.cleaned_data['email']
        if User.objects.filter(email__iexact=email).exists():
            raise forms.ValidationError('This email is already registered.')
        return email


class ComponentForm(forms.ModelForm):
    class Meta:
        model = Component
        fields = ('brand', 'name', 'category', 'color', 'price',
                  'description', 'image', 'stock_status', 'stock_quantity')
        widgets = {
            'brand': forms.TextInput(attrs={'placeholder': 'e.g. Gemfan'}),
            'name': forms.TextInput(attrs={'placeholder': 'e.g. Flash 2207 1950KV'}),
            'color': forms.TextInput(attrs={'placeholder': 'e.g. Red / Black'}),
            'price': forms.NumberInput(attrs={'step': '0.01', 'placeholder': '29.99'}),
            'description': forms.TextInput(attrs={'placeholder': 'Optional'}),
        }


# European countries (code used internally, name shown in dropdown)
EUROPEAN_COUNTRIES = [
    'Albania', 'Andorra', 'Austria', 'Belarus', 'Belgium',
    'Bosnia and Herzegovina', 'Bulgaria', 'Croatia', 'Cyprus',
    'Czech Republic', 'Denmark', 'Estonia', 'Finland', 'France',
    'Germany', 'Greece', 'Hungary', 'Iceland', 'Ireland', 'Italy',
    'Kosovo', 'Latvia', 'Liechtenstein', 'Lithuania', 'Luxembourg',
    'Malta', 'Moldova', 'Monaco', 'Montenegro', 'Netherlands',
    'North Macedonia', 'Norway', 'Poland', 'Portugal', 'Romania',
    'San Marino', 'Serbia', 'Slovakia', 'Slovenia', 'Spain', 'Sweden',
    'Switzerland', 'Ukraine', 'United Kingdom', 'Vatican City',
]
COUNTRY_CHOICES = [(name, name) for name in EUROPEAN_COUNTRIES]

# Postal code patterns — loose regex per country (case insensitive)
POSTAL_PATTERNS = {
    'Finland': r'^\d{5}$',
    'Sweden': r'^\d{3}\s?\d{2}$',
    'Norway': r'^\d{4}$',
    'Denmark': r'^\d{4}$',
    'Iceland': r'^\d{3}$',
    'Germany': r'^\d{5}$',
    'France': r'^\d{5}$',
    'Netherlands': r'^\d{4}\s?[A-Za-z]{2}$',
    'Belgium': r'^\d{4}$',
    'Luxembourg': r'^\d{4}$',
    'Austria': r'^\d{4}$',
    'Switzerland': r'^\d{4}$',
    'Liechtenstein': r'^\d{4}$',
    'Italy': r'^\d{5}$',
    'Spain': r'^\d{5}$',
    'Portugal': r'^\d{4}-\d{3}$',
    'Greece': r'^\d{3}\s?\d{2}$',
    'Ireland': r'^[A-Za-z0-9]{3}\s?[A-Za-z0-9]{4}$',
    'United Kingdom': r'^[A-Za-z]{1,2}\d[A-Za-z\d]?\s?\d[A-Za-z]{2}$',
    'Poland': r'^\d{2}-\d{3}$',
    'Czech Republic': r'^\d{3}\s?\d{2}$',
    'Slovakia': r'^\d{3}\s?\d{2}$',
    'Hungary': r'^\d{4}$',
    'Romania': r'^\d{6}$',
    'Bulgaria': r'^\d{4}$',
    'Croatia': r'^\d{5}$',
    'Slovenia': r'^\d{4}$',
    'Serbia': r'^\d{5}$',
    'Bosnia and Herzegovina': r'^\d{5}$',
    'Montenegro': r'^\d{5}$',
    'North Macedonia': r'^\d{4}$',
    'Albania': r'^\d{4}$',
    'Estonia': r'^\d{5}$',
    'Latvia': r'^(LV-)?\d{4}$',
    'Lithuania': r'^(LT-)?\d{5}$',
    'Ukraine': r'^\d{5}$',
    'Moldova': r'^(MD-?)?\d{4}$',
    'Malta': r'^[A-Za-z]{3}\s?\d{4}$',
    'Cyprus': r'^\d{4}$',
    'Monaco': r'^\d{5}$',
    'San Marino': r'^\d{5}$',
    'Andorra': r'^[A-Za-z]{2}\d{3}$',
    'Vatican City': r'^\d{5}$',
    'Kosovo': r'^\d{5}$',
}


class CheckoutForm(forms.ModelForm):
    country = forms.ChoiceField(choices=COUNTRY_CHOICES, initial='Finland')

    class Meta:
        model = Order
        fields = (
            'full_name', 'email',
            'address_line1', 'address_line2',
            'city', 'postal_code', 'country',
            'notes',
        )
        widgets = {
            'notes': forms.Textarea(attrs={'rows': 3, 'placeholder': 'Optional'}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # Force these fields to be required
        self.fields['full_name'].required = True
        self.fields['address_line1'].required = True
        self.fields['city'].required = True
        self.fields['postal_code'].required = True
        self.fields['email'].required = True

    def clean(self):
        cleaned = super().clean()
        country = cleaned.get('country')
        postal = (cleaned.get('postal_code') or '').strip()
        pattern = POSTAL_PATTERNS.get(country)
        if pattern and postal and not re.match(pattern, postal, re.IGNORECASE):
            self.add_error('postal_code', f'Invalid postal code for {country}.')
        return cleaned

class ArticleForm(forms.ModelForm):
    class Meta:
        model = Article
        fields = ('title', 'category', 'summary', 'body', 'is_published')
        widgets = {
            'title': forms.TextInput(attrs={'placeholder': 'e.g. Getting started with FPV'}),
            'summary': forms.TextInput(attrs={
                'placeholder': 'One-sentence teaser shown on the list page'
            }),
            'body': forms.Textarea(attrs={
                'rows': 8,
                'placeholder': 'Write the article here. Plain text — blank lines become paragraphs.',
            }),
        }


class OTPVerifyForm(forms.Form):
    code = forms.CharField(
        max_length=6,
        min_length=6,
        widget=forms.TextInput(attrs={'placeholder': '000000', 'autocomplete': 'off'})
    )


class PasswordResetVerifyForm(forms.Form):
    code = forms.CharField(
        max_length=6,
        min_length=6,
        widget=forms.TextInput(attrs={'placeholder': '000000', 'autocomplete': 'off'})
    )
    new_password = forms.CharField(
        widget=forms.PasswordInput(attrs={'placeholder': 'New Password'})
    )
    confirm_password = forms.CharField(
        widget=forms.PasswordInput(attrs={'placeholder': 'Confirm New Password'})
    )

    def clean(self):
        cleaned_data = super().clean()
        new_password = cleaned_data.get("new_password")
        confirm_password = cleaned_data.get("confirm_password")

        if new_password and confirm_password and new_password != confirm_password:
            raise forms.ValidationError("Passwords do not match.")

        if new_password and len(new_password) < 8:
            raise forms.ValidationError("Password must be at least 8 characters.")

        return cleaned_data


class PasswordResetConfirmForm(forms.Form):
    new_password = forms.CharField(widget=forms.PasswordInput(attrs={'placeholder': 'New Password'}))
    confirm_password = forms.CharField(widget=forms.PasswordInput(attrs={'placeholder': 'Confirm New Password'}))

    def clean(self):
        cleaned_data = super().clean()
        new_password = cleaned_data.get("new_password")
        confirm_password = cleaned_data.get("confirm_password")

        if new_password and confirm_password and new_password != confirm_password:
            raise forms.ValidationError("Passwords do not match.")

        if new_password and len(new_password) < 8:
            raise forms.ValidationError("Password must be at least 8 characters.")

        return cleaned_data