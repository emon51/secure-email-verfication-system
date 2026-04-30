"""
Models for the Email Verification System.

EmailVerificationToken stores a secure, single-use token tied to an email
address. Each token has a strict expiry and is invalidated after first use.
"""

import uuid
from django.db import models
from django.utils import timezone
from django.conf import settings


class EmailVerificationToken(models.Model):
    """
    Represents a single-use email verification token.

    Fields:
        email       -- The email address to be verified.
        token       -- A securely generated UUID4 token (URL-safe, unpredictable).
        created_at  -- Timestamp of token creation.
        expires_at  -- Timestamp after which the token is no longer valid.
        is_used     -- True once the token has been consumed (single-use enforcement).
        is_verified -- True once the email has been successfully verified.
    """

    email = models.EmailField(db_index=True)
    token = models.UUIDField(
        default=uuid.uuid4,
        unique=True,
        editable=False,
        db_index=True,
    )
    created_at = models.DateTimeField(auto_now_add=True)
    expires_at = models.DateTimeField()
    is_used = models.BooleanField(default=False)
    is_verified = models.BooleanField(default=False)

    class Meta:
        verbose_name = "Email Verification Token"
        verbose_name_plural = "Email Verification Tokens"
        ordering = ["-created_at"]

    def save(self, *args, **kwargs):
        """Auto-populate expires_at from settings if not already set."""
        if not self.expires_at:
            expiry_minutes = getattr(
                settings, "VERIFICATION_TOKEN_EXPIRY_MINUTES", 15
            )
            self.expires_at = timezone.now() + timezone.timedelta(
                minutes=expiry_minutes
            )
        super().save(*args, **kwargs)

    def is_expired(self) -> bool:
        """Return True if the token's expiry time has passed."""
        return timezone.now() > self.expires_at

    def is_valid(self) -> bool:
        """
        Return True only if the token is:
          - Not yet expired
          - Not already used
        """
        return not self.is_expired() and not self.is_used

    def __str__(self) -> str:
        status = "verified" if self.is_verified else "pending"
        return f"{self.email} — {status} (expires: {self.expires_at:%Y-%m-%d %H:%M} UTC)"