"""
Forms for the Email Verification System.

EmailSubmissionForm handles user input, validates format,
and prevents duplicate submissions for already-verified emails.
"""

from django import forms
from .models import EmailVerificationToken


class EmailSubmissionForm(forms.Form):
    """
    Form for collecting and validating the user's email address.

    Validation rules:
        - Field must not be empty (built-in)
        - Must follow standard email format (built-in EmailField)
        - Must not already be verified (custom clean)
    """

    email = forms.EmailField(
        label="Email Address",
        max_length=254,
        widget=forms.EmailInput(
            attrs={
                "class": "form-input",
                "placeholder": "you@example.com",
                "autofocus": True,
            }
        ),
        error_messages={
            "required": "Email address is required.",
            "invalid": "Enter a valid email address.",
        },
    )

    def clean_email(self) -> str:
        """
        Normalize and validate the email address.

        - Lowercases and strips whitespace for consistency.
        - Rejects emails that are already verified to prevent enumeration
          (returns a generic message regardless of reason).

        Returns:
            Cleaned, lowercased email string.

        Raises:
            ValidationError: If the email is already verified.
        """
        email = self.cleaned_data["email"].lower().strip()

        already_verified = EmailVerificationToken.objects.filter(
            email=email,
            is_verified=True,
        ).exists()

        if already_verified:
            # Generic message — avoids confirming whether email is registered
            raise forms.ValidationError(
                "If this email is not yet verified, a link will be sent."
            )

        return email