import random

from django.conf import settings
from django.db import models
from django.utils import timezone
from django.utils.crypto import get_random_string


class MemberProfile(models.Model):
    """Community info for a signed-in member. The Swap board is gated to
    members, so this profile doubles as the 'urban farmer' identity: the
    area they garden in and a short farmer bio shown next to listings."""

    user        = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE,
                                       related_name='profile')
    phone       = models.CharField(max_length=30, blank=True, null=True, unique=True,
                                   help_text='Optional — lets other members reach you directly')
    area        = models.CharField(max_length=120, blank=True,
                                   help_text='Neighborhood / zone you garden in')
    garden_name = models.CharField(max_length=120, blank=True,
                                   help_text='The name of your garden or plot, e.g. "Back Forty Balcony"')
    bio         = models.TextField(blank=True, max_length=1000,
                                   help_text='A little about what you grow')
    invited_by  = models.ForeignKey('self', null=True, blank=True, on_delete=models.SET_NULL,
                                    related_name='invites',
                                    help_text='Member whose invite code signed this member up')
    created_at  = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.user.get_username()

    @classmethod
    def get(cls, user):
        obj, _ = cls.objects.get_or_create(user=user)
        return obj


class MemberInvite(models.Model):
    """A per-member invite code. Registration accepts any active invite code,
    so members grow the community by sharing their own link."""

    member     = models.OneToOneField(MemberProfile, on_delete=models.CASCADE,
                                      related_name='invite')
    code       = models.CharField(max_length=12, unique=True)
    created_at = models.DateTimeField(auto_now_add=True)
    revoked    = models.BooleanField(default=False)
    max_uses   = models.PositiveIntegerField(default=25,
                                             help_text='Stop accepting this code after this many sign-ups.')
    used       = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f'{self.member.user.get_username()}: {self.code} ({self.used}/{self.max_uses})'

    @property
    def active(self):
        return not self.revoked and self.used < self.max_uses

    @classmethod
    def for_member(cls, profile, rotate=False):
        """The member's invite, creating one (or replacing the code) on demand."""
        invite = cls.objects.filter(member=profile).first()
        if not invite:
            invite = cls(member=profile, code='')
        if rotate or not invite.code:
            invite.code = cls._fresh_code()
        invite.save()
        return invite

    @staticmethod
    def _fresh_code():
        for _ in range(50):
            code = 'SS-' + get_random_string(length=8).upper()
            if not MemberInvite.objects.filter(code=code).exists():
                return code
        raise RuntimeError('Unable to generate a unique invite code')


class LoginCode(models.Model):
    """A 6-digit code emailed for sign-in. Short-lived, one-time — the
    login/verify views are the only place this is read; never shown to
    the user as anything but 'the code we emailed you'."""

    email      = models.CharField(max_length=254)
    code       = models.CharField(max_length=6)
    created_at = models.DateTimeField(auto_now_add=True)
    expires_at = models.DateTimeField()
    used_at    = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f'{self.email} @ {self.created_at:%Y-%m-%d %H:%M}'

    @property
    def is_valid(self):
        return self.used_at is None and timezone.now() < self.expires_at

    @classmethod
    def issue(cls, email, ttl_minutes=10):
        return cls.objects.create(
            email=email,
            code=f'{random.randint(0, 999999):06d}',
            expires_at=timezone.now() + timezone.timedelta(minutes=ttl_minutes),
        )

    @classmethod
    def recently_sent(cls, email, within_seconds=60):
        cutoff = timezone.now() - timezone.timedelta(seconds=within_seconds)
        return cls.objects.filter(email=email, created_at__gte=cutoff).exists()


class PushSubscription(models.Model):
    """One browser/device's web push endpoint for a member. A member can
    have several (phone + laptop, say) — each gets notified independently."""

    user       = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE,
                                   related_name='push_subscriptions')
    endpoint   = models.URLField(max_length=500, unique=True)
    p256dh     = models.CharField(max_length=255)
    auth       = models.CharField(max_length=255)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f'{self.user.get_username()} — {self.endpoint[:40]}…'