from django.contrib import admin

from .models import Crop, GardenEntry, SwapListing, SwapThread, SwapMessage


@admin.register(Crop)
class CropAdmin(admin.ModelAdmin):
    list_display  = ('emoji', 'name', 'category', 'is_common')
    list_filter   = ('category', 'is_common')
    list_editable = ('is_common',)
    search_fields = ('name',)


@admin.register(GardenEntry)
class GardenEntryAdmin(admin.ModelAdmin):
    list_display  = ('member', 'crop', 'variety', 'season', 'status', 'created_at')
    list_filter   = ('status', 'season')
    search_fields = ('member__username', 'member__email', 'crop__name')


@admin.register(SwapListing)
class SwapListingAdmin(admin.ModelAdmin):
    list_display  = ('crop', 'listing_type', 'member', 'status', 'area', 'expires_at', 'created_at')
    list_filter   = ('listing_type', 'status')
    search_fields = ('member__username', 'member__email', 'crop__name', 'area', 'notes')
    readonly_fields = ('created_at', 'updated_at')


@admin.register(SwapThread)
class SwapThreadAdmin(admin.ModelAdmin):
    list_display  = ('id', 'listing', 'initiator', 'status', 'last_message_at')
    list_filter   = ('status',)
    search_fields = ('listing__crop__name', 'initiator__username')


@admin.register(SwapMessage)
class SwapMessageAdmin(admin.ModelAdmin):
    list_display  = ('id', 'thread', 'sender', 'created_at', 'read_at')
    search_fields = ('thread__id', 'sender__username', 'body')