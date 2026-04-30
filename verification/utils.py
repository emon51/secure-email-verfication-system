"""
Utility functions for the Email Verification System.

Responsibilities:
    - Generate and store a secure verification token
    - Build the verification URL
    - Render and send the verification email
    - Invalidate expired tokens (cleanup)
"""

from django.conf import settings
from django.core.mail import EmailMultiAlternatives
from django.template.loader import render_to_string
from django.utils import timezone
from django.utils.html import strip_tags

from .models import EmailVerificationToken


def create_verification_token(email: str) -> EmailVerificationToken:
    """
    Create and persist a new verification token for the given email.

    Any previously unused/unverified tokens for this email are invalidated
    first to prevent token accumulation and confusion.

    Args:
        email: The email address to generate a token for.

    Returns:
        A freshly created EmailVerificationToken instance.
    """
    EmailVerificationToken.objects.filter(
        email=email,
        is_used=False,
        is_verified=False,
    ).update(is_used=True)

    return EmailVerificationToken.objects.create(email=email)


def build_verification_url(request, token: str) -> str:
    """
    Build the absolute verification URL pointing to the Django web route.

    The link in the email opens /verify/<token>/ which renders an
    HTML success or expired page directly in the browser.

    Args:
        request: Django HTTP request — used to resolve scheme + host.
        token:   The UUID token string to embed in the URL.

    Returns:
        Absolute URL e.g. http://127.0.0.1:8000/verify/<token>/
    """
    scheme = request.scheme
    host   = request.get_host()
    return f"{scheme}://{host}/verify/{token}/"


def send_verification_email(
    request, email: str, token_obj: EmailVerificationToken
) -> None:
    """
    Render and send the HTML verification email to the user.

    Sends a multipart email (plain text + HTML) for maximum compatibility.
    The verification link is single-use and time-limited per token_obj.expires_at.

    Args:
        request:   Django HTTP request, passed to build_verification_url.
        email:     Recipient email address.
        token_obj: The EmailVerificationToken instance for this request.

    Raises:
        SMTPException: Propagates any mail-sending errors to the caller.
    """
    verification_url = build_verification_url(request, str(token_obj.token))

    context = {
        "verification_url": verification_url,
        "expiry_minutes":   settings.VERIFICATION_TOKEN_EXPIRY_MINUTES,
        "email":            email,
    }

    html_body  = render_to_string("verify_email.html", context)
    plain_body = strip_tags(html_body)

    message = EmailMultiAlternatives(
        subject="Verify your email address",
        body=plain_body,
        from_email=settings.DEFAULT_FROM_EMAIL,
        to=[email],
    )
    message.attach_alternative(html_body, "text/html")
    message.send()


def purge_expired_tokens() -> int:
    """
    Delete all tokens that have passed their expiry time and were never used.

    Intended to be called periodically (e.g., via a management command or cron).

    Returns:
        The number of token records deleted.
    """
    expired_qs = EmailVerificationToken.objects.filter(
        expires_at__lt=timezone.now(),
        is_used=False,
        is_verified=False,
    )
    count, _ = expired_qs.delete()
    return count