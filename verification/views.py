"""
Class-based views for the Email Verification System.

Flow:
    1. EmailSubmitView  → validate form → create token → send email → redirect
    2. EmailSentView    → generic confirmation page
    3. VerifyTokenView  → validate token → mark verified → redirect to success
    4. ResendEmailView  → issue fresh token → send email → redirect
    5. SuccessView      → verified confirmation page
"""

import logging

from django.contrib import messages
from django.shortcuts import redirect, render
from django.views.generic import FormView, TemplateView, View

from .forms import EmailSubmissionForm
from .models import EmailVerificationToken
from .utils import create_verification_token, send_verification_email

logger = logging.getLogger(__name__)


class EmailSubmitView(FormView):
    """
    Display the email submission form and process valid submissions.

    GET  — Render the empty form.
    POST — Validate, create token, send verification email, redirect.
    """

    template_name = "submit.html"
    form_class    = EmailSubmissionForm
    success_url   = "/email-sent/"

    def form_valid(self, form):
        """Called when submitted form passes all validation."""
        email = form.cleaned_data["email"]

        try:
            token_obj = create_verification_token(email)
            send_verification_email(self.request, email, token_obj)
            logger.info("Verification email sent to %s", email)
        except Exception:
            logger.exception("Failed to send verification email to %s", email)
            messages.error(
                self.request,
                "Something went wrong. Please try again later.",
            )
            return self.form_invalid(form)

        return super().form_valid(form)

    def form_invalid(self, form):
        """Called when submitted form fails validation."""
        return self.render_to_response(self.get_context_data(form=form))


class EmailSentView(TemplateView):
    """
    Confirmation page shown after the verification email is dispatched.

    Displays a generic message to avoid confirming whether an
    email address is registered (prevents enumeration).
    """

    template_name = "email_sent.html"


class VerifyTokenView(View):
    """
    Process the verification link clicked by the user.

    Steps:
        1. Look up the token in the database.
        2. Reject if not found, already used, or expired.
        3. Mark token as used + verified, redirect to success page.

    Security:
        - Single-use: is_used is set immediately on first valid click.
        - Invalid and expired tokens both render the same expired page
          to avoid leaking token state.
    """

    expired_template = "expired.html"

    def get(self, request, token):
        """
        Handle GET request carrying the verification token.

        Args:
            token: UUID extracted from the URL by Django's uuid converter.
        """
        try:
            token_obj = EmailVerificationToken.objects.get(token=token)
        except EmailVerificationToken.DoesNotExist:
            logger.warning("Verification attempted with unknown token: %s", token)
            return render(request, self.expired_template, status=400)

        if not token_obj.is_valid():
            logger.info(
                "Invalid/expired token used — email: %s | used: %s | expired: %s",
                token_obj.email,
                token_obj.is_used,
                token_obj.is_expired(),
            )
            return render(request, self.expired_template, status=400)

        # Consume the token — enforce single-use
        token_obj.is_used     = True
        token_obj.is_verified = True
        token_obj.save(update_fields=["is_used", "is_verified"])

        logger.info("Email verified successfully: %s", token_obj.email)
        return redirect(f"/success/?email={token_obj.email}")


class SuccessView(TemplateView):
    """
    Render the success page after a valid token is consumed.

    Reads the verified email from the query string to display
    a personalised confirmation message.
    """

    template_name = "success.html"

    def get_context_data(self, **kwargs):
        """Inject verified email from query string into template context."""
        context = super().get_context_data(**kwargs)
        context["email"] = self.request.GET.get("email", "")
        return context


class ResendEmailView(FormView):
    """
    Allow users to request a fresh verification link.

    GET  — Render the resend form (reuses submit.html with is_resend flag).
    POST — Create a new token and send email regardless of current state,
           then redirect to email-sent page.

    Security:
        Always returns the same response regardless of whether the email
        exists or is already verified (prevents enumeration).
    """

    template_name = "submit.html"
    form_class    = EmailSubmissionForm
    success_url   = "/email-sent/"

    def get_context_data(self, **kwargs):
        """Add is_resend flag so the template renders resend-specific text."""
        context = super().get_context_data(**kwargs)
        context["is_resend"] = True
        return context

    def post(self, request, *args, **kwargs):
        """
        Process resend request.

        Bypasses the already-verified check in EmailSubmissionForm by
        working directly with the raw email value.
        """
        email = request.POST.get("email", "").lower().strip()

        if email:
            try:
                token_obj = create_verification_token(email)
                send_verification_email(request, email, token_obj)
                logger.info("Verification email resent to %s", email)
            except Exception:
                logger.exception(
                    "Failed to resend verification email to %s", email
                )

        # Always redirect — prevent enumeration
        return redirect(self.success_url)