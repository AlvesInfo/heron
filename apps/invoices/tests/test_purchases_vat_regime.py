"""Tests du régime de TVA des en-têtes de factures d'achat, envoyé à X3 (colonne VAC)"""

from datetime import date

import pytest
from django.db import connection

from apps.book.models import Society
from apps.edi.models import EdiImport
from apps.invoices.models import Invoice
from apps.invoices.sql_files.sql_invoices_insertions import (
    SQL_PURCHASE_FOR_EXPORT_X3,
    SQL_PURCHASES_INVOICES,
)


@pytest.mark.parametrize(
    ("flow_name", "supplier_regime", "expected"),
    [
        ("Pennylane", "DEL", ("FRA", "FRA")),
        ("Pennylane", "CEE", ("FRA", "FRA")),
        ("Pennylane", None, ("FRA", "FRA")),
        # Autres achats : la fiche tiers, comme avant
        ("Widex", "CEE", ("CEE", "CEE")),
        ("Widex", None, ("FRA", "")),
    ],
)
def test_purchase_header_vat_regime(db, flow_name, supplier_regime, expected):
    society = Society.objects.create(
        third_party_num="DACH001", name="Dachser", vat_sheme_supplier=supplier_regime
    )
    header = {
        "invoice_number": "F-1",
        "invoice_date": date(2026, 9, 15),
        "invoice_month": date(2026, 9, 1),
        "invoice_year": 2026,
        "invoice_type": "380",
        "devise": "EUR",
        "invoice_amount_without_tax": 100,
        "invoice_amount_tax": 20,
        "invoice_amount_with_tax": 120,
    }
    for _ in range(2):
        EdiImport.objects.create(
            **header,
            third_party_num="DACH001",
            flow_name=flow_name,
            purchase_invoice=True,
            valid=True,
        )

    with connection.cursor() as cursor:
        cursor.execute(SQL_PURCHASES_INVOICES)
        columns = [column.name for column in cursor.description]
        # Une seule facture, malgré ses deux lignes
        (row,) = cursor.fetchall()
        vat_regime = row[columns.index("vat_regime")]
        invoice = Invoice.objects.create(
            **header, third_party_num=society, vat_regime=vat_regime, invoice_sage_number="1"
        )
        cursor.execute(SQL_PURCHASE_FOR_EXPORT_X3)

    invoice.refresh_from_db()
    assert (invoice.vat_regime, invoice.regime_tva_tiers) == expected
