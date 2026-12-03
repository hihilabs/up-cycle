from django.conf import settings
from django.db import models
from django.utils import timezone
from django.utils.text import slugify


# ── Crop catalog ───────────────────────────────────────────────────────────────

class Crop(models.Model):
    CATEGORY_CHOICES = [
        ('veg',    'Vegetable'),
        ('salad',  'Salad & Leafy'),
        ('root',   'Root'),
        ('herb',   'Herb'),
        ('fruit',  'Fruit'),
        ('flower', 'Flower'),
        ('seed',   'Seed'),
        ('other',  'Other'),
    ]

    name      = models.CharField(max_length=100, unique=True)
    category  = models.CharField(max_length=10, choices=CATEGORY_CHOICES, default='veg')
    emoji     = models.CharField(max_length=8, blank=True, default='🌱')
    is_common = models.BooleanField(default=True,
                                    help_text='Listed under "common crops", others live under "all crops"')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['is_common', 'name']

    def __str__(self):
        return f'{self.emoji} {self.name}'

    def save(self, *args, **kwargs):
        if not self.emoji:
            self.emoji = '🌱'
        super().save(*args, **kwargs)


class GardenEntry(models.Model):
    """One row per thing a member is growing — the hub the whole Swap builds on."""

    SEASON_CHOICES = [
        ('spring', 'Spring'),
        ('summer', 'Summer'),
        ('fall',   'Fall'),
        ('winter', 'Winter'),
        ('year',   'Year-round'),
    ]
    STATUS_CHOICES = [
        ('planting',   'Planting'),
        ('growing',    'Growing'),
        ('harvesting', 'Harvesting'),
        ('done',       'Done'),
    ]

    member     = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE,
                                   related_name='garden_entries')
    crop       = models.ForeignKey(Crop, on_delete=models.CASCADE, related_name='garden_entries')
    variety    = models.CharField(max_length=120, blank=True)
    season     = models.CharField(max_length=10, choices=SEASON_CHOICES, default='year')
    status     = models.CharField(max_length=12, choices=STATUS_CHOICES, default='growing')
    notes      = models.TextField(blank=True, max_length=1000)
    photo      = models.ImageField(upload_to='garden/', blank=True,
                                   help_text='Optional — a picture of it growing')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['status', 'crop__name']
        unique_together = [('member', 'crop', 'variety')]
        verbose_name_plural = 'garden entries'

    def __str__(self):
        label = self.crop.name
        if self.variety:
            label = f'{label} ({self.variety})'
        return f'{self.member.username}: {label}'


# ── The Swap board ─────────────────────────────────────────────────────────────

class SwapListing(models.Model):
    # Words as well as stars: "3" alone is ambiguous, and a row of small
    # glyphs is hard to read for exactly the members this is built for.
    CONDITION_CHOICES = [
        (5, '★★★★★  Perfect — just picked'),
        (4, '★★★★  Very good'),
        (3, '★★★  Good — a few marks'),
        (2, '★★  Past its best, still fine'),
        (1, '★  Rough — best cooked or composted'),
    ]

    TYPE_EXTRA = 'extra'
    TYPE_WANT  = 'want'
    TYPE_CHOICES = [
        (TYPE_EXTRA, 'Have extra — up for trade'),
        (TYPE_WANT,  'Looking to trade for'),
    ]

    STATUS_OPEN      = 'open'
    STATUS_PENDING   = 'pending'      # a swap is agreed, not yet completed
    STATUS_COMPLETED = 'completed'
    STATUS_CLOSED    = 'closed'
    STATUS_CHOICES = [
        (STATUS_OPEN,      'Open'),
        (STATUS_PENDING,   'Swap agreed'),
        (STATUS_COMPLETED, 'Swapped'),
        (STATUS_CLOSED,    'Closed'),
    ]

    EXTRA_TTL  = 7   # days — produce is perishable
    WANT_TTL   = 30  # days

    member       = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE,
                                     related_name='swap_listings')
    listing_type = models.CharField(max_length=5, choices=TYPE_CHOICES, default=TYPE_EXTRA)
    crop         = models.ForeignKey(Crop, on_delete=models.PROTECT, related_name='swap_listings')
    garden_entry = models.ForeignKey(GardenEntry, null=True, blank=True, on_delete=models.SET_NULL,
                                     related_name='listings',
                                     help_text='Optional — links this listing back to your growing list')

    # Whether this needs anything back. The board's whole "have extra ->
    # posts a want" flow assumed a trade until this was added -- there was no
    # way to just give something away, which is the actual founding case this
    # whole app exists for: Farmer John grew too much tomato, so he offers it
    # up, no trade required. `accepts` is meaningless once this is set and
    # the form/template hide it accordingly, but it stays on the row rather
    # than being wiped server-side -- if someone unchecks Free later, whatever
    # they'd already picked is still there instead of gone.
    is_free      = models.BooleanField(default=False,
                                       help_text='Just giving this away — no trade needed.')
    quantity     = models.PositiveIntegerField(null=True, blank=True,
                                               help_text='Extras only — about how much?')
    unit_label   = models.CharField(max_length=40, blank=True, default='bunch',
                                    help_text='bunch · bag · lb · jar · seed packet · seat…')
    notes        = models.TextField(blank=True, max_length=2000,
                                    help_text='Condition, when it was picked, pickup hints…')
    photo        = models.ImageField(upload_to='swap/', blank=True)
    # Condition was previously free text buried in `notes` (see its help_text),
    # which meant nobody could filter or compare on it. Optional: plenty of
    # listings (seeds, castings) have no meaningful condition.
    condition    = models.PositiveSmallIntegerField(
        null=True, blank=True, choices=CONDITION_CHOICES,
        help_text='How good is it right now? Optional.')
    accepts      = models.ManyToManyField(Crop, blank=True, related_name='accepted_by_listings',
                                          help_text='What you would happily take in trade (optional)')
    area         = models.CharField(max_length=120, blank=True,
                                    help_text='Neighborhood / zone for the handoff')

    status       = models.CharField(max_length=10, choices=STATUS_CHOICES, default=STATUS_OPEN)
    expires_at   = models.DateTimeField()
    created_at   = models.DateTimeField(auto_now_add=True)
    updated_at   = models.DateTimeField(auto_now=True)

    @property
    def condition_stars(self):
        """'★★★☆☆' for templates. Empty string when unset so templates can
        simply test truthiness."""
        if not self.condition:
            return ''
        return '★' * self.condition + '☆' * (5 - self.condition)

    class Meta:
        ordering = ['-created_at']
        indexes = [models.Index(fields=['listing_type', 'status', 'expires_at'])]

    def __str__(self):
        return f'[{self.get_listing_type_display()}] {self.crop} — {self.member.username}'

    def save(self, *args, **kwargs):
        if not self.expires_at:
            days = self.EXTRA_TTL if self.listing_type == self.TYPE_EXTRA else self.WANT_TTL
            self.expires_at = timezone.now() + timezone.timedelta(days=days)
        if not self.area and self.member_id:
            profile = getattr(self.member, 'profile', None)
            if profile and profile.area:
                self.area = profile.area
        super().save(*args, **kwargs)

    @property
    def is_expired(self):
        return timezone.now() > self.expires_at

    @property
    def is_live(self):
        return self.status == self.STATUS_OPEN and not self.is_expired

    def get_slug(self):
        return slugify(self.crop.name) or 'item'

    def get_absolute_url(self):
        from django.urls import reverse
        return reverse('swap:listing', kwargs={'pk': self.pk, 'slug': self.get_slug()})


class SwapThread(models.Model):
    """Private 1:1 thread between a listing's poster and someone offering a trade."""

    STATUS_OPEN      = 'open'       # proposed, awaiting the poster's reply
    STATUS_ACCEPTED  = 'accepted'   # both sides agreed — swap in motion
    STATUS_DECLINED  = 'declined'
    STATUS_CANCELLED = 'cancelled'  # initiator pulled out
    STATUS_COMPLETED = 'completed'  # the swap actually happened
    STATUS_CHOICES = [
        (STATUS_OPEN,      'Proposed'),
        (STATUS_ACCEPTED,  'Swap agreed'),
        (STATUS_DECLINED,  'Declined'),
        (STATUS_CANCELLED, 'Cancelled'),
        (STATUS_COMPLETED, 'Completed'),
    ]

    listing      = models.ForeignKey(SwapListing, on_delete=models.CASCADE, related_name='threads')
    initiator    = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE,
                                     related_name='swap_threads')
    offer_note   = models.TextField(blank=True, max_length=2000,
                                    help_text='What they offer in return')
    status       = models.CharField(max_length=12, choices=STATUS_CHOICES, default=STATUS_OPEN)
    last_message_at = models.DateTimeField(auto_now_add=True)
    created_at   = models.DateTimeField(auto_now_add=True)
    updated_at   = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-last_message_at']
        unique_together = [('listing', 'initiator')]

    def __str__(self):
        return f'Thread #{self.pk}: {self.listing} ← {self.initiator.username}'

    def other_party(self, user):
        return self.listing.member if user != self.listing.member else self.initiator

    def get_absolute_url(self):
        from django.urls import reverse
        return reverse('swap:thread', kwargs={'pk': self.pk})

    @property
    def is_live(self):
        return self.status in (self.STATUS_OPEN, self.STATUS_ACCEPTED)


class SwapMessage(models.Model):
    thread     = models.ForeignKey(SwapThread, on_delete=models.CASCADE, related_name='messages')
    sender     = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE,
                                   related_name='sent_swap_messages')
    body       = models.TextField(max_length=2000)
    read_at    = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['created_at']

    def __str__(self):
        return f'#{self.pk} {self.sender.username}: {self.body[:40]}'