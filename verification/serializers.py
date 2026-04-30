"""
Serializers for the Email Verification System API.

Covers:
    - Email submission input validation
    - Token verification input validation
    - Token status read-only output
"""

from rest_framework import serializers
from .models import EmailVerificationToken


class EmailSubmitSerializer(serializers.Serializer):
    """
    Validate the email address submitted for verification.

    Rules:
        - Required, non-blank
        - Must follow standard email format
        - Normalized to lowercase on validate
    """

    email = serializers.EmailField(
        max_length=254,
        error_messages={
            "required": "Email address is required.",
            "invalid":  "Enter a valid email address.",
            "blank":    "Email address must not be blank.",
        },
    )

    def validate_email(self, value: str) -> str:
        """
        Normalize email to lowercase and strip whitespace.

        Args:
            value: Raw email string from request data.

        Returns:
            Cleaned, lowercased email string.
        """
        return value.lower().strip()


class ResendEmailSerializer(serializers.Serializer):
    """
    Validate the email address submitted for resend request.

    Identical validation to EmailSubmitSerializer but kept separate
    so each endpoint can evolve independently (e.g. rate limiting).
    """

    email = serializers.EmailField(
        max_length=254,
        error_messages={
            "required": "Email address is required.",
            "invalid":  "Enter a valid email address.",
            "blank":    "Email address must not be blank.",
        },
    )

    def validate_email(self, value: str) -> str:
        """Normalize email to lowercase and strip whitespace."""
        return value.lower().strip()


class TokenVerifySerializer(serializers.Serializer):
    """
    Validate the UUID token submitted in the request body.

    Used by the POST /api/verify/ endpoint where the client
    sends the token in the body instead of the URL.
    """

    token = serializers.UUIDField(
        error_messages={
            "required": "Token is required.",
            "invalid":  "Invalid token format. Expected a UUID.",
        }
    )


class VerificationTokenStatusSerializer(serializers.ModelSerializer):
    """
    Read-only serializer for returning token metadata and status.

    Exposes only safe, non-sensitive fields.
    Adds two computed fields: is_expired and is_valid.
    """

    is_expired = serializers.SerializerMethodField()
    is_valid   = serializers.SerializerMethodField()

    class Meta:
        model  = EmailVerificationToken
        fields = [
            "email",
            "created_at",
            "expires_at",
            "is_used",
            "is_verified",
            "is_expired",
            "is_valid",
        ]
        read_only_fields = fields

    def get_is_expired(self, obj: EmailVerificationToken) -> bool:
        """Return True if the token has passed its expiry timestamp."""
        return obj.is_expired()

    def get_is_valid(self, obj: EmailVerificationToken) -> bool:
        """Return True if the token is still usable (not expired, not used)."""
        return obj.is_valid()