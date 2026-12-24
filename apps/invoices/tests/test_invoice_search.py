"""Tests de la recherche de factures à réaffecter"""
from datetime import date

import pytest
from django.contrib.auth import get_user_model
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.urls import reverse

from apps.book.models import Society
from apps.centers_clients.tests.test_identifiants_cosium import make
from apps.invoices.models import InvoiceCommonDetails


@pytest.mark.parametrize(
    ("rows", "title"), [(1, "(1 Facture trouvé)"), (3, "(3 Facture trouvés)")]
)
def test_invoices_are_counted_once(client, db, rows, title):
    client.force_login(
        get_user_model().objects.create(
            username="recherche", email="recherche@example.com", is_active=True, is_superuser=True
        )
    )
    supplier = Society.objects.create(third_party_num="ETUI001", name="Étui")
    with connection.cursor() as cursor:
        # Sans les clés étrangères des référentiels inutiles à l'écran
        cursor.execute("set local session_replication_role = replica")
    for number in range(rows):
        make(
            InvoiceCommonDetails,
            third_party_num=supplier,
            invoice_number=f"F-{number}",
            invoice_date=date(2026, 9, 1),
            invoice_year=2026,
        )

    with CaptureQueriesContext(connection) as queries:
        response = client.get(reverse("invoices:invoice_search_list"))

    assert title in response.context["titre_table"]
    assert response.context["num_items"] == rows
    assert sum('COUNT(*) AS "__count" FROM "invoices_inv' in query["sql"] for query in queries) == 1
