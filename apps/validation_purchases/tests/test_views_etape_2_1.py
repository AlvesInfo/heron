"""Tests de l'écran 2.1 - Contrôle des intégrations"""
from datetime import date
from uuid import uuid4

import pytest
from django.contrib.auth import get_user_model
from django.urls import reverse

from apps.edi.models import EdiImport, EdiImportControl
from apps.parameters.models import IconOriginChoice
from apps.validation_purchases.views import views_etape_2_1


@pytest.fixture
def logged(client, db):
    """Client connecté"""
    client.force_login(
        get_user_model().objects.create(
            username="releves", email="releves@example.com", is_active=True, is_superuser=True
        )
    )
    return client


def add_line(number, net_amount=50, **values):
    """Ligne d'une facture de 100 € HT"""
    return EdiImport.objects.create(
        **{
            "uuid_identification": uuid4(),
            "flow_name": "Edi",
            "third_party_num": "ETUI001",
            "supplier": "Étui",
            "supplier_ident": "123",
            "invoice_number": number,
            "invoice_date": date(2026, 9, 15),
            "invoice_year": 2026,
            "invoice_amount_without_tax": 100,
            "invoice_amount_with_tax": 120,
            "net_amount": net_amount,
            "purchase_invoice": True,
            "sale_invoice": True,
            "valid": True,
            **values,
        }
    )


def test_totals_by_supplier_and_month(logged):
    """Le total d'une facture, répété sur ses lignes, n'est compté qu'une fois"""
    IconOriginChoice.objects.get_or_create(origin=1, defaults={"origin_name": "EDI"})
    control = EdiImportControl.objects.create(statement_without_tax=250, comment="Reçu")
    for number in ("F-1", "F-1", "F-2", "F-2"):
        add_line(number, uuid_control=control, origin_id=1)
    add_line("F-3", net_amount=99, invoice_date=date(2026, 10, 1))
    add_line("F-4", delete=True)
    add_line("F-5", valid=False)

    september, october = logged.get(
        reverse("validation_purchases:integration_purchases")
    ).context["integration_purchases"]

    assert (september["qty_invoices"], september["invoice_amount_without_tax"]) == (2, 200)
    assert (september["delta_ht"], september["comment"]) == (-50, "Reçu")
    assert (september["error"], september["cct_error"]) == (False, 4)
    assert (september["pk"], september["uuid_control"]) == (
        control.pk,
        control.uuid_identification,
    )
    # L'export Excel lit la même requête
    export = logged.get(reverse("validation_purchases:integration_purchases_export"))
    assert export["Content-Type"].startswith("application/vnd") and export.content
    # Somme des lignes différente du total de la facture, aucun relevé, origine inconnue
    assert (october["qty_invoices"], october["error"]) == (1, True)
    assert (october["have_control"], october["origin"]) == (0, 0)
    assert october["data_content"] == "Source : INCONNUE"


def test_nothing_is_updated_during_an_import(logged, monkeypatch):
    """Import en cours : page d'attente immédiate, sans attendre les lignes qu'il verrouille"""
    monkeypatch.setattr(views_etape_2_1, "get_in_progress", lambda: True)
    monkeypatch.setattr(
        views_etape_2_1, "update_cct_edi_import", lambda: pytest.fail("mise à jour lancée")
    )
    add_line("F-1")

    content = logged.get(
        reverse("validation_purchases:integration_purchases")
    ).content.decode()

    assert "SONT EN COURS" in content
    assert 'id="table_document"' not in content
