"""
Unit tests for the Email Verification System.

Coverage:
    - Model: token creation, expiry, validity, single-use enforcement
    - Utils: create_verification_token, build_verification_url, purge_expired_tokens
    - API:   submit, verify (body + URL), resend, status endpoints
"""

import uuid
from datetime import timedelta
from unittest.mock import patch

import pytest
from django.utils import timezone
from django.urls import reverse
from rest_framework.test import APIClient

from verification.models import EmailVerificationToken
from verification.utils import create_verification_token, purge_expired_tokens


# ── Fixtures ──────────────────────────────────────────────────────────────────

@pytest.fixture
def api_client():
    """Return a DRF test client."""
    return APIClient()


@pytest.fixture
def valid_email():
    """Return a standard test email address."""
    return "testuser@example.com"


@pytest.fixture
def active_token(valid_email):
    """Create and return a fresh, valid token for the test email."""
    return EmailVerificationToken.objects.create(email=valid_email)


@pytest.fixture
def expired_token(valid_email):
    """Create and return a token that is already expired."""
    token = EmailVerificationToken.objects.create(email=valid_email)
    token.expires_at = timezone.now() - timedelta(minutes=1)
    token.save(update_fields=["expires_at"])
    return token


@pytest.fixture
def used_token(valid_email):
    """Create and return a token that has already been consumed."""
    token = EmailVerificationToken.objects.create(email=valid_email)
    token.is_used = True
    token.save(update_fields=["is_used"])
    return token


@pytest.fixture
def verified_token(valid_email):
    """Create and return a fully verified token."""
    token = EmailVerificationToken.objects.create(email=valid_email)
    token.is_used = True
    token.is_verified = True
    token.save(update_fields=["is_used", "is_verified"])
    return token


# ── Model Tests ───────────────────────────────────────────────────────────────

@pytest.mark.django_db
class TestEmailVerificationTokenModel:
    """Tests for EmailVerificationToken model behaviour."""

    def test_token_is_created_with_uuid(self, active_token):
        """Token field must be a valid UUID."""
        assert isinstance(active_token.token, uuid.UUID)

    def test_expires_at_is_auto_populated(self, active_token):
        """expires_at must be set automatically on save."""
        assert active_token.expires_at is not None

    def test_expires_at_is_in_the_future(self, active_token):
        """A newly created token must not be expired."""
        assert active_token.expires_at > timezone.now()

    def test_is_used_defaults_to_false(self, active_token):
        """is_used must be False on a fresh token."""
        assert active_token.is_used is False

    def test_is_verified_defaults_to_false(self, active_token):
        """is_verified must be False on a fresh token."""
        assert active_token.is_verified is False

    def test_is_expired_returns_false_for_active_token(self, active_token):
        """is_expired() must return False for a token that has not yet expired."""
        assert active_token.is_expired() is False

    def test_is_expired_returns_true_for_expired_token(self, expired_token):
        """is_expired() must return True after expires_at has passed."""
        assert expired_token.is_expired() is True

    def test_is_valid_returns_true_for_fresh_token(self, active_token):
        """is_valid() must return True for an unused, non-expired token."""
        assert active_token.is_valid() is True

    def test_is_valid_returns_false_for_expired_token(self, expired_token):
        """is_valid() must return False when the token is expired."""
        assert expired_token.is_valid() is False

    def test_is_valid_returns_false_for_used_token(self, used_token):
        """is_valid() must return False when the token has been consumed."""
        assert used_token.is_valid() is False

    def test_str_representation_pending(self, active_token, valid_email):
        """__str__ must indicate 'pending' for unverified tokens."""
        assert valid_email in str(active_token)
        assert "pending" in str(active_token)

    def test_str_representation_verified(self, verified_token, valid_email):
        """__str__ must indicate 'verified' for consumed tokens."""
        assert valid_email in str(verified_token)
        assert "verified" in str(verified_token)

    def test_token_is_unique(self, valid_email):
        """Each token created must have a unique UUID value."""
        t1 = EmailVerificationToken.objects.create(email=valid_email)
        t2 = EmailVerificationToken.objects.create(email=valid_email)
        assert t1.token != t2.token


# ── Utils Tests ───────────────────────────────────────────────────────────────

@pytest.mark.django_db
class TestVerificationUtils:
    """Tests for utility functions in verification/utils.py."""

    def test_create_verification_token_returns_token(self, valid_email):
        """Must return an EmailVerificationToken instance."""
        token = create_verification_token(valid_email)
        assert isinstance(token, EmailVerificationToken)

    def test_create_verification_token_saves_to_db(self, valid_email):
        """Created token must be persisted in the database."""
        token = create_verification_token(valid_email)
        assert EmailVerificationToken.objects.filter(pk=token.pk).exists()

    def test_create_verification_token_invalidates_old_tokens(self, valid_email):
        """
        Calling create_verification_token twice must mark the first
        token as used before creating the second.
        """
        first = create_verification_token(valid_email)
        create_verification_token(valid_email)

        first.refresh_from_db()
        assert first.is_used is True

    def test_create_verification_token_new_token_is_valid(self, valid_email):
        """The newly created token must be valid immediately after creation."""
        token = create_verification_token(valid_email)
        assert token.is_valid() is True

    def test_purge_expired_tokens_removes_expired(self, valid_email):
        """purge_expired_tokens() must delete expired, unused tokens."""
        token = EmailVerificationToken.objects.create(email=valid_email)
        token.expires_at = timezone.now() - timedelta(minutes=5)
        token.save(update_fields=["expires_at"])

        deleted_count = purge_expired_tokens()

        assert deleted_count >= 1
        assert not EmailVerificationToken.objects.filter(pk=token.pk).exists()

    def test_purge_expired_tokens_keeps_verified(self, verified_token):
        """purge_expired_tokens() must not delete already-verified tokens."""
        verified_token.expires_at = timezone.now() - timedelta(minutes=5)
        verified_token.save(update_fields=["expires_at"])

        purge_expired_tokens()

        assert EmailVerificationToken.objects.filter(pk=verified_token.pk).exists()

    def test_purge_expired_tokens_keeps_active(self, active_token):
        """purge_expired_tokens() must not delete tokens that are still valid."""
        purge_expired_tokens()
        assert EmailVerificationToken.objects.filter(pk=active_token.pk).exists()


# ── API: Submit Email ─────────────────────────────────────────────────────────

@pytest.mark.django_db
class TestEmailSubmitAPIView:
    """Tests for POST /api/submit/"""

    url = "/api/submit/"

    @patch("verification.api_views.send_verification_email")
    def test_valid_email_returns_200(self, mock_send, api_client, valid_email):
        """Valid email submission must return 200 and success flag."""
        response = api_client.post(self.url, {"email": valid_email}, format="json")
        assert response.status_code == 200
        assert response.data["success"] is True

    @patch("verification.api_views.send_verification_email")
    def test_valid_email_creates_token(self, mock_send, api_client, valid_email):
        """Valid submission must create a token in the database."""
        api_client.post(self.url, {"email": valid_email}, format="json")
        assert EmailVerificationToken.objects.filter(email=valid_email).exists()

    @patch("verification.api_views.send_verification_email")
    def test_valid_email_calls_send(self, mock_send, api_client, valid_email):
        """send_verification_email must be called once on valid submission."""
        api_client.post(self.url, {"email": valid_email}, format="json")
        mock_send.assert_called_once()

    def test_empty_email_returns_400(self, api_client):
        """Empty email must return 400 with validation errors."""
        response = api_client.post(self.url, {"email": ""}, format="json")
        assert response.status_code == 400
        assert response.data["success"] is False

    def test_invalid_email_format_returns_400(self, api_client):
        """Malformed email must return 400 with validation errors."""
        response = api_client.post(self.url, {"email": "not-an-email"}, format="json")
        assert response.status_code == 400
        assert "errors" in response.data

    def test_missing_email_field_returns_400(self, api_client):
        """Request with no email key must return 400."""
        response = api_client.post(self.url, {}, format="json")
        assert response.status_code == 400

    @patch("verification.api_views.send_verification_email")
    def test_already_verified_email_returns_200(
        self, mock_send, api_client, verified_token
    ):
        """
        Submitting an already-verified email must still return 200
        (generic response — prevent enumeration).
        """
        response = api_client.post(
            self.url, {"email": verified_token.email}, format="json"
        )
        assert response.status_code == 200
        assert response.data["success"] is True

    @patch("verification.api_views.send_verification_email", side_effect=Exception("SMTP error"))
    def test_email_send_failure_returns_500(self, mock_send, api_client, valid_email):
        """SMTP failure must return 500 with failure message."""
        response = api_client.post(self.url, {"email": valid_email}, format="json")
        assert response.status_code == 500
        assert response.data["success"] is False


# ── API: Verify Token (Body) ──────────────────────────────────────────────────

@pytest.mark.django_db
class TestTokenVerifyAPIView:
    """Tests for POST /api/verify/"""

    url = "/api/verify/"

    def test_valid_token_returns_200(self, api_client, active_token):
        """Valid token in body must return 200 with verified email."""
        response = api_client.post(
            self.url, {"token": str(active_token.token)}, format="json"
        )
        assert response.status_code == 200
        assert response.data["success"] is True
        assert response.data["email"] == active_token.email

    def test_valid_token_marks_as_used(self, api_client, active_token):
        """Token must be marked is_used=True after successful verification."""
        api_client.post(self.url, {"token": str(active_token.token)}, format="json")
        active_token.refresh_from_db()
        assert active_token.is_used is True

    def test_valid_token_marks_as_verified(self, api_client, active_token):
        """Token must be marked is_verified=True after successful verification."""
        api_client.post(self.url, {"token": str(active_token.token)}, format="json")
        active_token.refresh_from_db()
        assert active_token.is_verified is True

    def test_expired_token_returns_400(self, api_client, expired_token):
        """Expired token must return 400."""
        response = api_client.post(
            self.url, {"token": str(expired_token.token)}, format="json"
        )
        assert response.status_code == 400
        assert response.data["success"] is False

    def test_used_token_returns_400(self, api_client, used_token):
        """Already-used token must return 400."""
        response = api_client.post(
            self.url, {"token": str(used_token.token)}, format="json"
        )
        assert response.status_code == 400
        assert response.data["success"] is False

    def test_nonexistent_token_returns_400(self, api_client):
        """Unknown UUID must return 400."""
        response = api_client.post(
            self.url, {"token": str(uuid.uuid4())}, format="json"
        )
        assert response.status_code == 400

    def test_invalid_uuid_format_returns_400(self, api_client):
        """Malformed token string must return 400."""
        response = api_client.post(self.url, {"token": "not-a-uuid"}, format="json")
        assert response.status_code == 400

    def test_single_use_enforcement(self, api_client, active_token):
        """
        Using the same token twice must succeed on first use
        and fail with 400 on second use.
        """
        first = api_client.post(
            self.url, {"token": str(active_token.token)}, format="json"
        )
        second = api_client.post(
            self.url, {"token": str(active_token.token)}, format="json"
        )
        assert first.status_code == 200
        assert second.status_code == 400


# ── API: Verify Token (URL) ───────────────────────────────────────────────────

@pytest.mark.django_db
class TestTokenVerifyURLAPIView:
    """Tests for GET /api/verify/<uuid:token>/"""

    def _url(self, token):
        return f"/api/verify/{token}/"

    def test_valid_token_returns_200(self, api_client, active_token):
        """Valid token in URL must return 200."""
        response = api_client.get(self._url(active_token.token))
        assert response.status_code == 200
        assert response.data["success"] is True

    def test_valid_token_marks_verified(self, api_client, active_token):
        """Token must be verified after GET with valid token."""
        api_client.get(self._url(active_token.token))
        active_token.refresh_from_db()
        assert active_token.is_verified is True

    def test_expired_token_returns_400(self, api_client, expired_token):
        """Expired token in URL must return 400."""
        response = api_client.get(self._url(expired_token.token))
        assert response.status_code == 400

    def test_used_token_returns_400(self, api_client, used_token):
        """Already-used token in URL must return 400."""
        response = api_client.get(self._url(used_token.token))
        assert response.status_code == 400

    def test_nonexistent_token_returns_400(self, api_client):
        """Unknown UUID in URL must return 400."""
        response = api_client.get(self._url(uuid.uuid4()))
        assert response.status_code == 400


# ── API: Resend Email ─────────────────────────────────────────────────────────

@pytest.mark.django_db
class TestResendEmailAPIView:
    """Tests for POST /api/resend/"""

    url = "/api/resend/"

    @patch("verification.api_views.send_verification_email")
    def test_valid_email_returns_200(self, mock_send, api_client, valid_email):
        """Valid email for resend must return 200."""
        response = api_client.post(self.url, {"email": valid_email}, format="json")
        assert response.status_code == 200
        assert response.data["success"] is True

    @patch("verification.api_views.send_verification_email")
    def test_resend_invalidates_old_token(self, mock_send, api_client, active_token):
        """
        Resending must invalidate the previous unused token
        before issuing a new one.
        """
        api_client.post(
            self.url, {"email": active_token.email}, format="json"
        )
        active_token.refresh_from_db()
        assert active_token.is_used is True

    @patch("verification.api_views.send_verification_email")
    def test_resend_creates_new_token(self, mock_send, api_client, active_token):
        """Resend must create a new token for the email."""
        api_client.post(
            self.url, {"email": active_token.email}, format="json"
        )
        count = EmailVerificationToken.objects.filter(
            email=active_token.email
        ).count()
        assert count == 2

    def test_invalid_email_returns_400(self, api_client):
        """Malformed email on resend must return 400."""
        response = api_client.post(self.url, {"email": "bad-email"}, format="json")
        assert response.status_code == 400

    @patch("verification.api_views.send_verification_email", side_effect=Exception("fail"))
    def test_send_failure_returns_500(self, mock_send, api_client, valid_email):
        """SMTP failure on resend must return 500."""
        response = api_client.post(self.url, {"email": valid_email}, format="json")
        assert response.status_code == 500


# ── API: Token Status ─────────────────────────────────────────────────────────

@pytest.mark.django_db
class TestTokenStatusAPIView:
    """Tests for GET /api/status/<uuid:token>/"""

    def _url(self, token):
        return f"/api/status/{token}/"

    def test_existing_token_returns_200(self, api_client, active_token):
        """Existing token must return 200 with data envelope."""
        response = api_client.get(self._url(active_token.token))
        assert response.status_code == 200
        assert response.data["success"] is True
        assert "data" in response.data

    def test_status_contains_expected_fields(self, api_client, active_token):
        """Response data must contain all expected status fields."""
        response = api_client.get(self._url(active_token.token))
        data = response.data["data"]
        expected_fields = {
            "email", "created_at", "expires_at",
            "is_used", "is_verified", "is_expired", "is_valid",
        }
        assert expected_fields.issubset(data.keys())

    def test_active_token_is_valid_true(self, api_client, active_token):
        """Active token status must show is_valid=True."""
        response = api_client.get(self._url(active_token.token))
        assert response.data["data"]["is_valid"] is True

    def test_expired_token_is_valid_false(self, api_client, expired_token):
        """Expired token status must show is_valid=False and is_expired=True."""
        response = api_client.get(self._url(expired_token.token))
        assert response.data["data"]["is_valid"] is False
        assert response.data["data"]["is_expired"] is True

    def test_nonexistent_token_returns_404(self, api_client):
        """Unknown UUID must return 404."""
        response = api_client.get(self._url(uuid.uuid4()))
        assert response.status_code == 404