"""Tests de l'écran des factures Pennylane en erreur"""

import pytest
from django.urls import reverse

from apps.core.models import ChangesTrace
from apps.electronic_invoices.models import ElectronicInvoice

LIST_URL = "electronic_invoices:pennylane_errors_list"


@pytest.fixture
def invoice(client, user):
    """Facture en erreur, et utilisateur connecté"""
    client.force_login(user, backend="django.contrib.auth.backends.ModelBackend")
    return ElectronicInvoice.objects.create(
        pennylane_id=37854937559040, error=True, error_text="<i>illisible</i>", invoice_number="F-1"
    )


def test_list_only_shows_active_errors(client, invoice):
    ElectronicInvoice.objects.create(pennylane_id=2, invoice_number="SANS-ERREUR")
    ElectronicInvoice.objects.create(
        pennylane_id=3, invoice_number="INVALIDEE", error=True, invalid=True
    )

    page = client.get(reverse(LIST_URL)).content.decode()

    assert "F-1" in page
    assert "37854937559040" in page
    assert "&lt;i&gt;illisible" in page
    assert "<i>illisible" not in page
    assert "SANS-ERREUR" not in page
    assert "INVALIDEE" not in page


def test_invalid(client, user, invoice):
    url = reverse("electronic_invoices:pennylane_error_invalid", args=[invoice.pk])

    assert client.get(url).status_code == 405
    assert client.post(url).json() == {"success": True}
    invoice.refresh_from_db()
    assert (invoice.invalid, invoice.error) == (True, True)
    assert "F-1" not in client.get(reverse(LIST_URL)).content.decode()
    assert ChangesTrace.objects.get(function_name="pennylane_error_invalid").action_by == user

    # Déjà invalidée : rien ne change, pas de deuxième trace
    assert client.post(url).json() == {"success": False}
    assert ChangesTrace.objects.filter(function_name="pennylane_error_invalid").count() == 1


def test_invoice_without_error_cannot_be_invalidated(client, invoice):
    ElectronicInvoice.objects.update(error=False)
    url = reverse("electronic_invoices:pennylane_error_invalid", args=[invoice.pk])

    assert client.post(url).json() == {"success": False}
    assert ElectronicInvoice.objects.get().invalid is False
