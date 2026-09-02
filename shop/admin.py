from django.contrib import admin
from django.shortcuts import redirect
from django.utils.html import format_html
from .models import SiteSettings, Product, Order


@admin.register(SiteSettings)
class SiteSettingsAdmin(admin.ModelAdmin):
    fieldsets = (
        ('Identity', {
            'fields': ('site_name', 'tagline', 'contact_email'),
        }),
        ('Logo', {
            'fields': ('logo', 'logo_preview', 'logo_light', 'logo_light_preview'),
        }),
        ('Hero Section', {
            'fields': (
                'hero_heading', 'hero_subheading',
                'hero_cta_text', 'hero_cta_url',
                'hero_bg_image', 'hero_bg_preview', 'hero_bg_color',
            ),
        }),
        ('Social Links', {
            'fields': (
                'bluesky_url', 'instagram_url', 'tiktok_url',
                'twitter_url', 'youtube_url', 'facebook_url',
            ),
        }),
        ('The Swap', {
            'fields': ('swap_enabled', 'swap_invite_code'),
        }),
    )
    readonly_fields = ('logo_preview', 'logo_light_preview', 'hero_bg_preview')

    def has_add_permission(self, request):
        return not SiteSettings.objects.exists()

    def has_delete_permission(self, request, obj=None):
        return False

    def changelist_view(self, request, extra_context=None):
        # Redirect to the single instance's change page
        obj = SiteSettings.load()
        return redirect(f'/admin/shop/sitesettings/{obj.pk}/change/')

    @admin.display(description='Current Logo')
    def logo_preview(self, obj):
        if obj.logo:
            return format_html(
                '<img src="{}" style="max-height:80px;border-radius:4px">',
                obj.logo.url
            )
        return '—'

    @admin.display(description='Current Light Logo')
    def logo_light_preview(self, obj):
        if obj.logo_light:
            return format_html(
                '<img src="{}" style="max-height:80px;background:#333;padding:8px;border-radius:4px">',
                obj.logo_light.url
            )
        return '—'

    @admin.display(description='Current Hero Image')
    def hero_bg_preview(self, obj):
        if obj.hero_bg_image:
            return format_html(
                '<img src="{}" style="max-height:120px;border-radius:4px">',
                obj.hero_bg_image.url
            )
        return '—'


@admin.register(Product)
class ProductAdmin(admin.ModelAdmin):
    list_display  = ('thumb', 'name', 'printful_id', 'price_usdt', 'brand', 'is_active')
    list_filter   = ('is_active', 'brand')
    list_editable = ('is_active', 'brand')
    search_fields = ('name',)
    ordering      = ('-is_active', 'name')
    readonly_fields = ('printful_id', 'thumbnail_url', 'image_url', 'thumb_large')
    actions = ['make_active', 'make_inactive']

    fieldsets = (
        (None, {
            'fields': ('name', 'printful_id', 'brand', 'is_active'),
        }),
        ('Pricing', {
            'fields': ('price_usdt', 'price_sol'),
        }),
        ('Images', {
            'fields': ('thumb_large', 'thumbnail_url', 'image_url'),
        }),
        ('Description', {
            'fields': ('description',),
            'classes': ('collapse',),
        }),
    )

    @admin.display(description='')
    def thumb(self, obj):
        url = obj.thumbnail_url or obj.image_url
        if url:
            return format_html(
                '<img src="{}" style="height:40px;width:40px;object-fit:cover;border-radius:4px">',
                url
            )
        return '—'

    @admin.display(description='Preview')
    def thumb_large(self, obj):
        url = obj.image_url or obj.thumbnail_url
        if url:
            return format_html('<img src="{}" style="max-height:300px;border-radius:8px">', url)
        return '—'

    @admin.action(description='✅ Show on site')
    def make_active(self, request, queryset):
        queryset.update(is_active=True)

    @admin.action(description='🚫 Hide from site')
    def make_inactive(self, request, queryset):
        queryset.update(is_active=False)


@admin.register(Order)
class OrderAdmin(admin.ModelAdmin):
    list_display    = ('id', 'product', 'email', 'payment_method', 'amount_usd', 'status', 'created_at')
    list_filter     = ('status', 'payment_method')
    search_fields   = ('email', 'shipping_name', 'printful_order_id')
    readonly_fields = ('created_at', 'updated_at', 'helcim_transaction_id',
                       'nowpayments_payment_id', 'printful_order_id')
    fieldsets = (
        ('Customer', {
            'fields': ('email', 'shipping_name', 'shipping_address', 'shipping_city',
                       'shipping_state', 'shipping_zip', 'shipping_country'),
        }),
        ('Order', {
            'fields': ('product', 'quantity', 'amount_usd', 'selected_variant_id',
                       'payment_method', 'status'),
        }),
        ('Payment IDs', {
            'fields': ('helcim_checkout_token', 'helcim_transaction_id',
                       'nowpayments_payment_id', 'nowpayments_pay_address',
                       'nowpayments_pay_amount', 'nowpayments_pay_currency',
                       'printful_order_id'),
            'classes': ('collapse',),
        }),
        ('Timestamps', {
            'fields': ('created_at', 'updated_at'),
            'classes': ('collapse',),
        }),
    )
