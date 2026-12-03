from django.contrib import admin

from .models import (
    AccountConsent, ClientProfile, ClientActivitySession, DashboardContent, ClinicForm, ClinicFormField,
    ClinicFormResponse, ClinicFormAnswer, EmailLog, PublicInquiry, SocialLink,
)

admin.site.index_template = 'Clinic/admin_index.html'


@admin.register(EmailLog)
class EmailLogAdmin(admin.ModelAdmin):
    """Read-only record of site email. Entries are written automatically by the sending code."""
    list_display = ('created_at', 'purpose', 'recipient', 'subject', 'status', 'detail')
    list_filter = ('status', 'purpose')
    search_fields = ('recipient', 'subject')
    readonly_fields = ('created_at', 'purpose', 'recipient', 'subject', 'status', 'detail')

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False


@admin.register(ClientProfile)
class ClientProfileAdmin(admin.ModelAdmin):
    list_display = ('user', 'email_verified_at', 'phone', 'updated_at')
    search_fields = ('user__username', 'user__email', 'user__first_name', 'user__last_name')
    readonly_fields = ('email_verified_at', 'updated_at')


@admin.register(AccountConsent)
class AccountConsentAdmin(admin.ModelAdmin):
    list_display = ('user', 'policy_version', 'accepted_at')
    search_fields = ('user__username', 'user__email', 'user__first_name', 'user__last_name')
    readonly_fields = ('user', 'policy_version', 'accepted_at')

    def has_add_permission(self, request):
        return False


@admin.register(ClientActivitySession)
class ClientActivitySessionAdmin(admin.ModelAdmin):
    list_display = ('user', 'started_at', 'last_seen_at', 'ended_at', 'active_seconds')
    list_filter = ('started_at', 'ended_at')
    search_fields = ('user__username', 'user__email', 'user__first_name', 'user__last_name')
    readonly_fields = ('user', 'started_at', 'last_seen_at', 'ended_at', 'active_seconds')
    date_hierarchy = 'started_at'

    def has_add_permission(self, request):
        return False


@admin.register(DashboardContent)
class DashboardContentAdmin(admin.ModelAdmin):
    list_display = ('title', 'user', 'shared', 'active', 'created_at')
    list_filter = ('active', 'shared', 'created_at', 'user')
    search_fields = ('title', 'body', 'user__username', 'user__email')
    raw_id_fields = ('user',)
    ordering = ('-created_at',)


class ClinicFormFieldInline(admin.TabularInline):
    model = ClinicFormField
    extra = 0


@admin.register(ClinicForm)
class ClinicFormAdmin(admin.ModelAdmin):
    list_display = ('title', 'category', 'is_published', 'created_by', 'created_at')
    list_filter = ('is_published', 'category', 'created_at')
    search_fields = ('title', 'description')
    inlines = (ClinicFormFieldInline,)
    readonly_fields = ('created_at',)
    fieldsets = (
        (None, {'fields': ('title', 'description', 'category', 'attachment')}),
        ('Availability', {'fields': ('created_by', 'is_published', 'allow_multiple_responses')}),
        ('Record', {'fields': ('created_at',)}),
    )


@admin.register(ClinicFormResponse)
class ClinicFormResponseAdmin(admin.ModelAdmin):
    list_display = ('form', 'user', 'submitted_at')
    list_filter = ('submitted_at',)
    search_fields = ('form__title', 'user__username', 'user__email')
    readonly_fields = ('form', 'user', 'submitted_at')
    def has_add_permission(self, request):
        return False


@admin.register(ClinicFormAnswer)
class ClinicFormAnswerAdmin(admin.ModelAdmin):
    list_display = ('response', 'field')
    search_fields = ('response__form__title', 'response__user__username', 'field__label', 'value')


@admin.register(PublicInquiry)
class PublicInquiryAdmin(admin.ModelAdmin):
    """Messages sent from the public homepage contact form."""

    list_display = ('name', 'email', 'phone', 'is_handled', 'created_at')
    list_filter = ('is_handled', 'created_at')
    search_fields = ('name', 'email', 'phone', 'message')
    readonly_fields = ('name', 'email', 'phone', 'message', 'consent_to_contact', 'created_at')
    actions = ('mark_handled', 'mark_not_handled')

    def has_add_permission(self, request):
        return False

    def _set_handled(self, request, queryset, handled):
        updated = queryset.update(is_handled=handled)
        state = 'handled' if handled else 'not handled'
        self.message_user(request, f'{updated} inquiry(ies) marked as {state}.')

    @admin.action(description='Mark selected inquiries as handled')
    def mark_handled(self, request, queryset):
        self._set_handled(request, queryset, True)

    @admin.action(description='Mark selected inquiries as not handled')
    def mark_not_handled(self, request, queryset):
        self._set_handled(request, queryset, False)


@admin.register(SocialLink)
class SocialLinkAdmin(admin.ModelAdmin):
    """Choose a social platform, paste its link, and publish or hide it in the footer."""

    list_display = ('platform', 'label', 'url', 'display_order', 'is_published')
    list_editable = ('display_order', 'is_published')
    list_filter = ('platform', 'is_published')
    search_fields = ('label', 'url')
    ordering = ('display_order', 'id')
