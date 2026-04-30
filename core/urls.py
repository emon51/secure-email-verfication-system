"""
Root URL configuration.
Delegates all verification-related routes to the verification app.
"""

from django.contrib import admin
from django.urls import path, include

urlpatterns = [
    path("admin/", admin.site.urls),
    path("", include("verification.urls")),
]