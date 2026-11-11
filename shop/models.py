from django.db import models


class SiteSettings(models.Model):
    """Singleton — only one row. Edit via /admin/shop/sitesettings/."""

    # Identity
    site_name   = models.CharField(max_length=100, default='Seedling Society')
    tagline     = models.CharField(max_length=200, blank=True,
                                   default='Grown from the ground up.')
    logo        = models.ImageField(upload_to='site/', blank=True)
    logo_light  = models.ImageField(upload_to='site/', blank=True,
                                    help_text='White version for dark backgrounds')
    contact_email = models.EmailField(blank=True, default='hello@seedlingsociety.com')

    # Hero section
    hero_heading    = models.CharField(max_length=200, blank=True,
                                       default='New Drops')
    hero_subheading = models.TextField(blank=True,
                                       default='Fresh prints, made on demand.')
    hero_cta_text   = models.CharField(max_length=60, blank=True, default='Shop Now')
    hero_cta_url    = models.CharField(max_length=200, blank=True, default='/shop/')
    hero_bg_image   = models.ImageField(upload_to='site/', blank=True)
    hero_bg_color   = models.CharField(max_length=20, blank=True, default='#1a1a1a',
                                        help_text='Fallback colour if no image')

    # Social links
    instagram_url = models.URLField(blank=True)
    tiktok_url    = models.URLField(blank=True)
    bluesky_url   = models.URLField(blank=True)
    twitter_url   = models.URLField(blank=True)
    youtube_url   = models.URLField(blank=True)
    facebook_url  = models.URLField(blank=True)

    # The Swap (community barter board)
    swap_invite_code = models.CharField(
        max_length=80, blank=True,
        help_text='Leave blank for open registration. When set, new members must'
                  ' enter this code to join the Swap.')
    invite_required = models.BooleanField(
        default=True,
        verbose_name='Invite required to join',
        help_text='When on, new members must enter an invite code. Any member\'s '
                  'personal code works, which is what makes joining traceable: '
                  'the inviter is recorded on the new member\'s profile and their '
                  'code can be revoked on its own. Turn this OFF for open '
                  'registration. (The optional site-wide code below is a second, '
                  'untraceable door — leave it blank to rely on member codes only.)')
    swap_enabled = models.BooleanField(
        default=True, help_text='Master switch for the Swap board.')

    class Meta:
        verbose_name        = 'Site Settings'
        verbose_name_plural = 'Site Settings'

    def __str__(self):
        return self.site_name

    def save(self, *args, **kwargs):
        self.pk = 1  # force singleton
        super().save(*args, **kwargs)

    @classmethod
    def load(cls):
        obj, _ = cls.objects.get_or_create(pk=1)
        return obj


class Product(models.Model):
    BRAND_SS     = 'seedlingsociety'
    BRAND_FCKRY  = 'fckry'
    BRAND_ALL    = 'all'
    BRAND_CHOICES = [
        (BRAND_SS,    'Seedling Society'),
        (BRAND_FCKRY, 'fckry'),
        (BRAND_ALL,   'All / Shared'),
    ]

    printful_id   = models.IntegerField(unique=True)
    name          = models.CharField(max_length=255)
    description   = models.TextField(blank=True)
    thumbnail_url = models.URLField(blank=True)
    image_url     = models.URLField(blank=True)
    price_usdt    = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    price_sol     = models.DecimalField(max_digits=20, decimal_places=8, null=True, blank=True)
    brand         = models.CharField(max_length=20, choices=BRAND_CHOICES, default=BRAND_ALL)
    is_active     = models.BooleanField(default=False)
    created_at    = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.name


class ProductVariant(models.Model):
    """One row per Printful sync_variant (size/color option)."""
    product              = models.ForeignKey(Product, on_delete=models.CASCADE,
                                             related_name='variants')
    sync_variant_id      = models.IntegerField(unique=True)   # sync_variant['id']
    printful_variant_id  = models.IntegerField()              # sync_variant['variant_id'] → used in orders
    name                 = models.CharField(max_length=255)   # e.g. "Black / S"
    price                = models.DecimalField(max_digits=10, decimal_places=2,
                                               null=True, blank=True)
    in_stock             = models.BooleanField(default=True)

    class Meta:
        ordering = ['name']

    def __str__(self):
        return f'{self.product.name} — {self.name}'


class Order(models.Model):
    PAYMENT_CARD   = 'card'
    PAYMENT_CRYPTO = 'crypto'
    PAYMENT_CHOICES = [
        (PAYMENT_CARD,   'Card (Helcim)'),
        (PAYMENT_CRYPTO, 'Crypto (NOWPayments)'),
    ]

    STATUS_PENDING   = 'pending'
    STATUS_PAID      = 'paid'
    STATUS_CONFIRMED = 'confirmed'
    STATUS_SHIPPED   = 'shipped'
    STATUS_FAILED    = 'failed'
    STATUS_CHOICES = [
        (STATUS_PENDING,   'Pending'),
        (STATUS_PAID,      'Paid'),
        (STATUS_CONFIRMED, 'Confirmed'),
        (STATUS_SHIPPED,   'Shipped'),
        (STATUS_FAILED,    'Failed'),
    ]

    # ── product / amounts ────────────────────────────────────────────────
    product         = models.ForeignKey(Product, null=True, on_delete=models.SET_NULL,
                                        related_name='orders')
    quantity        = models.PositiveIntegerField(default=1)
    amount_usd      = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)

    # ── shipping ─────────────────────────────────────────────────────────
    shipping_name    = models.CharField(max_length=255, blank=True)
    shipping_address = models.CharField(max_length=255, blank=True)
    shipping_city    = models.CharField(max_length=100, blank=True)
    shipping_state   = models.CharField(max_length=100, blank=True)
    shipping_zip     = models.CharField(max_length=20,  blank=True)
    shipping_country = models.CharField(max_length=2,   blank=True, default='US')
    email            = models.EmailField(blank=True)

    # ── payment ──────────────────────────────────────────────────────────
    payment_method   = models.CharField(max_length=10, choices=PAYMENT_CHOICES,
                                        default=PAYMENT_CARD)
    status           = models.CharField(max_length=12, choices=STATUS_CHOICES,
                                        default=STATUS_PENDING)

    # Helcim
    helcim_checkout_token = models.CharField(max_length=255, blank=True)
    helcim_transaction_id = models.CharField(max_length=255, blank=True)

    # NOWPayments
    nowpayments_payment_id  = models.CharField(max_length=255, blank=True)
    nowpayments_pay_address = models.CharField(max_length=255, blank=True)
    nowpayments_pay_amount  = models.CharField(max_length=64,  blank=True)
    nowpayments_pay_currency = models.CharField(max_length=16, blank=True)

    # Selected variant
    selected_variant_id = models.IntegerField(null=True, blank=True)  # ProductVariant.sync_variant_id

    # Printful
    printful_order_id = models.CharField(max_length=100, blank=True)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f'Order #{self.id} {self.payment_method} {self.status}'
