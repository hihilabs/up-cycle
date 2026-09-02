import re

from django import forms
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError

from shop.models import SiteSettings

from .models import MemberProfile, MemberInvite

User = get_user_model()


def normalize_phone(raw):
    """'(503) 555-0123' -> '+15035550123'. Bare 10-digit numbers are assumed
    US/Canada, same as the community this app currently serves."""
    digits = re.sub(r'[^\d+]', '', (raw or '').strip())
    if not digits:
        return ''
    if digits.startswith('+'):
        return digits
    if len(digits) == 10:
        return '+1' + digits
    if len(digits) == 11 and digits.startswith('1'):
        return '+' + digits
    return '+' + digits


def _invite_code_setting():
    try:
        return SiteSettings.load().swap_invite_code
    except Exception:
        return ''


def validate_invite_code(code):
    """Shared by FinishSetupForm — same rule as before: a site-wide code or
    any member's personal invite code is accepted; an un-gated community
    (nothing configured anywhere) accepts everyone."""
    code = (code or '').strip()
    site_code = _invite_code_setting().strip()

    member_invite = None
    if code:
        member_invite = MemberInvite.objects.filter(
            code__iexact=code, revoked=False,
        ).select_related('member').first()

    gated = bool(site_code) or MemberInvite.objects.filter(revoked=False).exists()
    if not gated:
        return ''
    if not code:
        raise ValidationError('That invite code is not valid.')
    if site_code and code == site_code:
        return code
    if member_invite and member_invite.used < member_invite.max_uses:
        return code
    if member_invite:
        raise ValidationError('That invite code has been used up.')
    raise ValidationError('That invite code is not valid.')


class PhoneForm(forms.Form):
    """Step 1 of sign-in: just a phone number."""

    phone = forms.CharField(label='Phone number', max_length=30,
                            widget=forms.TextInput(attrs={
                                'inputmode': 'tel', 'autocomplete': 'tel',
                                'placeholder': '(503) 555-0123', 'autofocus': True,
                            }))

    def clean_phone(self):
        phone = normalize_phone(self.cleaned_data.get('phone', ''))
        if len(phone) < 8:
            raise ValidationError("That doesn't look like a real phone number.")
        return phone


class CodeForm(forms.Form):
    """Step 2 of sign-in: the code we texted them."""

    code = forms.CharField(label='Code', max_length=6, min_length=6,
                           widget=forms.TextInput(attrs={
                               'inputmode': 'numeric', 'autocomplete': 'one-time-code',
                               'pattern': '[0-9]*', 'placeholder': '123456', 'autofocus': True,
                           }))

    def clean_code(self):
        code = self.cleaned_data.get('code', '').strip()
        if not code.isdigit():
            raise ValidationError('Enter the 6-digit code.')
        return code


class FinishSetupForm(forms.Form):
    """Shown once, right after a brand-new phone number verifies, to collect
    the little bit of identity the rest of the app needs (a username to show
    on listings, and an invite code if the community is gated)."""

    username    = forms.CharField(label='Name to show on your listings', max_length=150)
    garden_name = forms.CharField(label='Garden name (optional)', max_length=120, required=False)
    area        = forms.CharField(label='Where do you garden? (optional)', max_length=120, required=False)
    invite_code = forms.CharField(label='Invite code', required=False)

    def __init__(self, *args, **kwargs):
        initial = kwargs.setdefault('initial', {})
        initial.setdefault('invite_code', kwargs.pop('invite_code', ''))
        super().__init__(*args, **kwargs)

    def clean_username(self):
        username = self.cleaned_data.get('username', '').strip()
        if User.objects.filter(username__iexact=username).exists():
            raise ValidationError('That name is taken — try another.')
        return username

    def clean_invite_code(self):
        return validate_invite_code(self.cleaned_data.get('invite_code', ''))


class ProfileForm(forms.ModelForm):
    first_name = forms.CharField(max_length=150, required=False)
    last_name  = forms.CharField(max_length=150, required=False)
    email      = forms.EmailField(required=False)

    class Meta:
        model = MemberProfile
        fields = ('phone', 'area', 'garden_name', 'bio')
        widgets = {
            'bio': forms.Textarea(attrs={'rows': 4}),
        }

    def clean_email(self):
        email = self.cleaned_data.get('email', '').lower()
        if email and User.objects.exclude(pk=self.instance.user_id).filter(email__iexact=email).exists():
            raise ValidationError('Another account already uses this email.')
        return email

    def clean_phone(self):
        phone = normalize_phone(self.cleaned_data.get('phone', '')) or None
        if phone and MemberProfile.objects.exclude(pk=self.instance.pk).filter(phone=phone).exists():
            raise ValidationError('Another account already uses this phone number.')
        return phone

    def save(self, commit=True):
        profile = super().save(commit)
        user = profile.user
        user.first_name = self.cleaned_data.get('first_name', '').strip()
        user.last_name = self.cleaned_data.get('last_name', '').strip()
        user.email = self.cleaned_data.get('email', '').strip()
        if commit:
            user.save()
        return profile
