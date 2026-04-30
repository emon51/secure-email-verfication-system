"""
DRF Generic API views for the Email Verification System.

Endpoints:
    POST /api/submit/                : Submit email, send verification link
    POST /api/verify/                : Verify token from request body
    GET  /api/verify/<uuid:token>/   : Verify token from URL
    POST /api/resend/                : Resend verification email
    GET  /api/status/<uuid:token>/   : Inspect token metadata
"""

import logging

from rest_framework import generics, status
from rest_framework.response import Response

from .models import EmailVerificationToken
from .serializers import (
    EmailSubmitSerializer,
    ResendEmailSerializer,
    TokenVerifySerializer,
    VerificationTokenStatusSerializer,
)
from .utils import create_verification_token, send_verification_email

logger = logging.getLogger(__name__)


class EmailSubmitAPIView(generics.GenericAPIView):
    """
    Accept an email address and dispatch a verification link.

    Method : POST
    URL    : /api/submit/
    Body   : { "email": "user@example.com" }

    Responses:
        200 — Email accepted and verification link sent
        400 — Validation error (invalid format, blank, etc.)
        500 — Mail sending failure

    Security:
        Returns a generic 200 even for already-verified emails
        to prevent user enumeration.
    """

    serializer_class = EmailSubmitSerializer

    def post(self, request, *args, **kwargs):
        """Validate email, create token, send verification email."""
        serializer = self.get_serializer(data=request.data)

        if not serializer.is_valid():
            return Response(
                {"success": False, "errors": serializer.errors},
                status=status.HTTP_400_BAD_REQUEST,
            )

        email = serializer.validated_data["email"]

        # Already verified — generic response to prevent enumeration
        if EmailVerificationToken.objects.filter(
            email=email, is_verified=True
        ).exists():
            return Response(
                {
                    "success": True,
                    "message": "If this email is eligible, a verification link has been sent.",
                },
                status=status.HTTP_200_OK,
            )

        try:
            token_obj = create_verification_token(email)
            send_verification_email(request, email, token_obj)
            logger.info("Verification email sent to %s", email)
        except Exception:
            logger.exception("Failed to send verification email to %s", email)
            return Response(
                {
                    "success": False,
                    "message": "Failed to send email. Please try again later.",
                },
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )

        return Response(
            {
                "success": True,
                "message": "Verification email sent. Please check your inbox.",
            },
            status=status.HTTP_200_OK,
        )


class TokenVerifyAPIView(generics.GenericAPIView):
    """
    Verify an email using a token submitted in the request body.

    Method : POST
    URL    : /api/verify/
    Body   : { "token": "<uuid>" }

    Responses:
        200 — Email verified successfully
        400 — Token missing, invalid format, expired, or already used

    Security:
        Token is consumed (is_used=True) immediately on first valid use.
        Subsequent requests with the same token return 400.
    """

    serializer_class = TokenVerifySerializer

    def post(self, request, *args, **kwargs):
        """Validate token from body, consume it, mark email as verified."""
        serializer = self.get_serializer(data=request.data)

        if not serializer.is_valid():
            return Response(
                {"success": False, "errors": serializer.errors},
                status=status.HTTP_400_BAD_REQUEST,
            )

        token = serializer.validated_data["token"]
        return self._verify(token)

    def _verify(self, token):
        """
        Shared verification logic used by both body and URL verify views.

        Args:
            token: UUID value of the token to verify.

        Returns:
            DRF Response with success or failure details.
        """
        try:
            token_obj = EmailVerificationToken.objects.get(token=token)
        except EmailVerificationToken.DoesNotExist:
            logger.warning("Verification attempted with unknown token: %s", token)
            return Response(
                {
                    "success": False,
                    "message": "Invalid or expired verification link.",
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        if not token_obj.is_valid():
            logger.info(
                "Invalid token used — email: %s | used: %s | expired: %s",
                token_obj.email,
                token_obj.is_used,
                token_obj.is_expired(),
            )
            return Response(
                {
                    "success": False,
                    "message": "Verification link has expired or already been used.",
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        # Consume token — single use only
        token_obj.is_used = True
        token_obj.is_verified = True
        token_obj.save(update_fields=["is_used", "is_verified"])

        logger.info("Email verified successfully: %s", token_obj.email)
        return Response(
            {
                "success": True,
                "message": "Email verified successfully.",
                "email": token_obj.email,
            },
            status=status.HTTP_200_OK,
        )


class TokenVerifyURLAPIView(TokenVerifyAPIView):
    """
    Verify an email using a token passed directly in the URL.

    Method : GET
    URL    : /api/verify/<uuid:token>/

    Responses:
        200 — Email verified successfully
        400 — Token expired or already used

    Inherits:
        _verify() from TokenVerifyBodyAPIView to avoid duplication.
    """

    serializer_class = None 

    def get(self, request, token, *args, **kwargs):
        """Extract token from URL path and run shared verification logic."""
        return self._verify(token)


class ResendEmailAPIView(generics.GenericAPIView):
    """
    Resend a verification email to the given address.

    Method : POST
    URL    : /api/resend/
    Body   : { "email": "user@example.com" }

    Responses:
        200 — Always (to prevent enumeration)
        400 — Validation error
        500 — Mail sending failure

    Behaviour:
        Invalidates any existing unused tokens before creating a new one.
    """

    serializer_class = ResendEmailSerializer

    def post(self, request, *args, **kwargs):
        """Validate email, issue fresh token, resend verification email."""
        serializer = self.get_serializer(data=request.data)

        if not serializer.is_valid():
            return Response(
                {"success": False, "errors": serializer.errors},
                status=status.HTTP_400_BAD_REQUEST,
            )

        email = serializer.validated_data["email"]

        try:
            token_obj = create_verification_token(email)
            send_verification_email(request, email, token_obj)
            logger.info("Verification email resent to %s", email)
        except Exception:
            logger.exception("Failed to resend verification email to %s", email)
            return Response(
                {
                    "success": False,
                    "message": "Failed to send email. Please try again later.",
                },
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )

        return Response(
            {
                "success": True,
                "message": "Verification email resent. Please check your inbox.",
            },
            status=status.HTTP_200_OK,
        )


class TokenStatusAPIView(generics.RetrieveAPIView):
    """
    Retrieve the current status of a verification token.

    Method : GET
    URL    : /api/status/<uuid:token>/

    Responses:
        200 — Token found, returns metadata
        404 — Token does not exist

    Useful for:
        - Postman debugging
        - Frontend polling token state before redirecting
    """

    serializer_class = VerificationTokenStatusSerializer
    lookup_field = "token"
    queryset = EmailVerificationToken.objects.all()

    def retrieve(self, request, *args, **kwargs):
        """Wrap the default retrieve response in a consistent envelope."""
        try:
            instance = self.get_object()
        except Exception:
            return Response(
                {"success": False, "message": "Token not found."},
                status=status.HTTP_404_NOT_FOUND,
            )

        serializer = self.get_serializer(instance)
        return Response(
            {"success": True, "data": serializer.data},
            status=status.HTTP_200_OK,
        )
    

    
class TokenVerifyURLAPIView(TokenVerifyAPIView):
    """
    Verify an email using a token passed directly in the URL.

    Method : GET
    URL    : /api/verify/<uuid:token>/

    Inherits _verify() from TokenVerifyAPIView to avoid duplication.
    """

    serializer_class = None

    def get(self, request, token, *args, **kwargs):
        """Extract token from URL path and delegate to shared verify logic."""
        return self._verify(token)