from django.conf import settings
from django.db.models.signals import post_save
from django.dispatch import receiver


@receiver(post_save, sender=settings.AUTH_USER_MODEL)
def ensure_member_profile(sender, instance, created, **kwargs):
    """Every user gets a MemberProfile automatically — swap views, templates
    and notifications all rely on `user.profile` existing."""
    if created:
        from .models import MemberProfile
        MemberProfile.objects.get_or_create(user=instance)