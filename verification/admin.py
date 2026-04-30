"""
Admin configuration for EmailVerificationToken.
Provides a read-friendly list view with filtering and search.
"""

from django.contrib import admin
from .models import EmailVerificationToken


@admin.register(EmailVerificationToken)
class EmailVerificationTokenAdmin(admin.ModelAdmin):
    """Admin view for inspecting and managing verification tokens."""

    list_display = ("email", "token", "created_at", "expires_at", "is_used", "is_verified")
    list_filter = ("is_used", "is_verified")
    search_fields = ("email",)
    readonly_fields = ("token", "created_at", "expires_at")
    ordering = ("-created_at",)