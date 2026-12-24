"""Configuration Django de l'application electronic_invoices."""

from django.apps import AppConfig


class ElectronicInvoicesConfig(AppConfig):
    """Configuration de l'application electronic_invoices."""

    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.electronic_invoices"
