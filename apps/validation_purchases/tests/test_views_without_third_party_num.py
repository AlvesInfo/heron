"""Tests de l'écran des factures intégrées sans tiers X3"""

from datetime import date
from uuid import uuid4

import pytest
from django.contrib.auth import get_user_model
from django.urls import reverse

from apps.book.models import Society
from apps.edi.models import EdiImport


@pytest.fixture
def logged(client, db):
    """Client connecté, un fournisseur et deux tiers à écarter de la recherche"""
    client.force_login(
        get_user_model().objects.create(
            username="tiers", email="tiers@example.com", is_active=True, is_superuser=True
        )
    )
    Society.objects.create(third_party_num="CHRO001", name="Chronopost", is_supplier=True)
    Society.objects.create(third_party_num="CLIE001", name="Chronopost client")
    Society.objects.create(third_party_num="9CHR001", name="Chronopost", is_supplier=True)
    return client


def test_page_does_not_repeat_suppliers(logged):
    """La liste des tiers n'est pas recopiée dans chaque ligne : la page reste légère"""
    for number in range(3):
        EdiImport.objects.create(
            uuid_identification=uuid4(),
            flow_name="Pennylane",
            supplier=f"Fournisseur {number}",
            supplier_ident=f"FR{number}",
            invoice_date=date(2026, 9, 1),
        )

    content = logged.get(
        reverse("validation_purchases:purchase_without_suppliers")
    ).content.decode()

    assert content.count('data-models="suppliers"') == 3
    assert "CHRO001" not in content


def test_search_returns_only_suppliers(logged):
    """La recherche ne propose que les fournisseurs, comme l'ancienne liste"""
    response = logged.get(
        reverse("core:api_models_query", kwargs={"models": "suppliers", "query": "chrono"}),
        HTTP_X_REQUESTED_WITH="XMLHttpRequest",
    )

    assert b"CHRO001" in response.content
    assert b"CLIE001" not in response.content
    assert b"9CHR001" not in response.content


@pytest.mark.parametrize(
    ("flow_name", "expected"), [("Pennylane", {"OVH", "PLG"}), ("Edi", {"Chronopost"})]
)
def test_pennylane_supplier_keeps_its_name(logged, flow_name, expected):
    """Tiers divers : chaque fournisseur Pennylane garde son groupe, donc son relevé"""
    for name in ("OVH", "PLG"):
        values = {
            "uuid_identification": uuid4(),
            "flow_name": flow_name,
            "supplier": name,
            "supplier_ident": f"FR{name}",
        }
        EdiImport.objects.create(**values, invoice_date=date(2026, 9, 1))
        logged.post(
            reverse("validation_purchases:purchase_without_suppliers_update"),
            {**values, "third_party_num": "CHRO001"},
            HTTP_X_REQUESTED_WITH="XMLHttpRequest",
        )

    rows = EdiImport.objects.filter(third_party_num="CHRO001")
    assert rows.count() == 2
    assert set(rows.values_list("supplier", flat=True)) == expected
