from django.contrib import admin

from .models import MemberProfile, MemberInvite


@admin.register(MemberProfile)
class MemberProfileAdmin(admin.ModelAdmin):
    list_display  = ('username', 'phone', 'area', 'garden_name', 'invited_by', 'created_at')
    search_fields = ('user__username', 'user__email', 'phone', 'area', 'garden_name')

    def username(self, obj):
        return obj.user.username


@admin.register(MemberInvite)
class MemberInviteAdmin(admin.ModelAdmin):
    list_display  = ('code', 'member_name', 'used', 'max_uses', 'revoked', 'created_at')
    list_filter   = ('revoked',)
    search_fields = ('code', 'member__user__username', 'member__user__email')
    readonly_fields = ('code', 'member', 'used', 'created_at')
    list_editable = ('revoked', 'max_uses')

    def member_name(self, obj):
        return obj.member.user.username