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



def community_is_gated():
    """True when joining requires an invite code, i.e. SiteSettings.invite_required.
    Deliberately NOT tied to the site-wide code: gating on that would mean the only
    way to be private is to have a shared secret, and clearing it to rely on
    per-member codes would silently throw the doors open."""
    try:
        return bool(SiteSettings.load().invite_required)
    except Exception:
        return True   # fail closed: a config problem must not open registration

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

    # Gating keys off the site-wide setting ALONE. It used to also be true if
    # any un-revoked MemberInvite existed -- but every member is given one
    # automatically (MemberInvite.for_member), so the moment a single member
    # existed the community became invite-only permanently and clearing the
    # setting did nothing. Behaviour today is unchanged (the setting is set);
    # this just makes the setting the real switch it was meant to be.
    gated = community_is_gated()
    if not gated:
        return ''
    if not code:
        raise ValidationError(
            'Seedling Society is invite-only right now — please enter your invite code.')
    if site_code and code == site_code:
        return code
    if member_invite and member_invite.used < member_invite.max_uses:
        return code
    if member_invite:
        raise ValidationError('That invite code has been used up.')
    raise ValidationError('That invite code is not valid.')


class EmailForm(forms.Form):
    """Step 1 of sign-in: just an email address."""

    email = forms.EmailField(label='Email address',
                             widget=forms.EmailInput(attrs={
                                 'inputmode': 'email', 'autocomplete': 'email',
                                 'placeholder': 'you@example.com', 'autofocus': True,
                             }))

    def clean_email(self):
        return self.cleaned_data.get('email', '').strip().lower()


class CodeForm(forms.Form):
    """Step 2 of sign-in: the code we emailed them."""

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
