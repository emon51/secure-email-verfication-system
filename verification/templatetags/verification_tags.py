"""
Custom template tags for the verification app.

Provides:
    settings_value — reads a key from Django settings inside a template.
"""

from django import template
from django.conf import settings

register = template.Library()


@register.simple_tag
def settings_value(name: str):
    """
    Return a settings value by name for use in templates.

    Usage:
        {% load verification_tags %}
        {% settings_value "VERIFICATION_TOKEN_EXPIRY_MINUTES" %}

    Args:
        name: The settings attribute name to retrieve.

    Returns:
        The settings value, or empty string if not found.
    """
    return getattr(settings, name, "")