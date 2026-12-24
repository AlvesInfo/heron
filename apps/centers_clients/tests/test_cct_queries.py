"""Le nombre de requêtes des listes de clients ne dépend pas du nombre de clients"""

import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext

from apps.accountancy.models import CctSage
from apps.book.excel_outputs.book_excel_supplier_cct import get_rows
from apps.book.models import Society, SupplierCct
from apps.centers_clients.forms import MaisonSupllierExclusionForm
from apps.centers_clients.models import Maison, TypeVente
from apps.centers_clients.tests.test_identifiants_cosium import make
from apps.rfa.forms.forms_django.rfa_clients_form import ClientExclusionForm
from apps.rfa.forms.forms_django.rfa_clients_suppliers_form import ClientSupplierExclusionForm


@pytest.fixture
def shops(db):
    """Trois clients actifs, un inactif, chacun avec un identifiant fournisseur"""
    supplier = make(Society, third_party_num="ETUI001", name="Étui")
    type_x3 = TypeVente.objects.filter(num=1).first() or make(TypeVente, num=1)

    for code in ("AF0001", "AF0002", "AF0003", "AF0004"):
        cct = make(CctSage, cct=code, name=code, active=code != "AF0004")
        make(Maison, cct=cct, intitule=f"Magasin {code}", type_x3=type_x3)
        SupplierCct.objects.create(
            third_party_num=supplier, cct_uuid_identification=cct, cct_identifier=f"{code}|"
        )


@pytest.mark.parametrize(
    ("form_class", "field", "inactive"),
    [
        (MaisonSupllierExclusionForm, "cct_uuid_identification", True),
        (ClientSupplierExclusionForm, "maison", True),
        # Seul formulaire limité aux clients actifs
        (ClientExclusionForm, "cct", False),
    ],
)
def test_exclusion_forms(shops, form_class, field, inactive):
    choices = form_class().fields[field].choices

    with CaptureQueriesContext(connection) as queries:
        labels = {label for value, label in choices if value}

    codes = ["AF0001", "AF0002", "AF0003"] + ["AF0004"] * inactive
    assert {f"{code} - Magasin {code}" for code in codes} <= labels
    assert ("AF0004 - Magasin AF0004" in labels) is inactive
    assert len(queries) == 1


def test_supplier_cct_export(shops, django_assert_num_queries):
    with django_assert_num_queries(1):
        rows = get_rows({"third_party_num": "ETUI001"})

    assert rows == [(code, code, f"{code}|") for code in ("AF0001", "AF0002", "AF0003", "AF0004")]
