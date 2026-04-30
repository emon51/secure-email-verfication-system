"""
URL configuration for the Email Verification System.

Web routes  → Django template responses (browser clicks from email)
API routes  → JSON responses (Postman / React / clients)
"""

from django.urls import path
from .views import (
    EmailSubmitView,
    EmailSentView,
    VerifyTokenView,
    SuccessView,
    ResendEmailView,
)
from .api_views import (
    EmailSubmitAPIView,
    TokenVerifyAPIView,
    TokenVerifyURLAPIView,
    ResendEmailAPIView,
    TokenStatusAPIView,
)

# ── Web (HTML) routes — for browser / email link clicks ───────────────────────
web_urlpatterns = [
    path("",                          EmailSubmitView.as_view(),    name="submit_email"),
    path("email-sent/",               EmailSentView.as_view(),      name="email_sent"),
    path("verify/<uuid:token>/",      VerifyTokenView.as_view(),    name="verify_token"),
    path("resend/",                   ResendEmailView.as_view(),    name="resend_verification"),
    path("success/",                  SuccessView.as_view(),        name="success"),
]

# ── API (JSON) routes — for Postman / React ───────────────────────────────────
api_urlpatterns = [
    path("api/submit/",               EmailSubmitAPIView.as_view(),    name="api_submit"),
    path("api/verify/",               TokenVerifyAPIView.as_view(),    name="api_verify_body"),
    path("api/verify/<uuid:token>/",  TokenVerifyURLAPIView.as_view(), name="api_verify_url"),
    path("api/resend/",               ResendEmailAPIView.as_view(),    name="api_resend"),
    path("api/status/<uuid:token>/",  TokenStatusAPIView.as_view(),    name="api_status"),
]

urlpatterns = web_urlpatterns + api_urlpatterns