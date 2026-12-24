"""Tests de la correspondance entre les colonnes et la norme"""

from apps.electronic_invoices.models import ElectronicInvoice, ElectronicInvoiceLine
from apps.electronic_invoices.parameters import columns_electronic_invoices as mapping


def test_every_column_has_its_location():
    """Une colonne oubliée dans le mapping resterait vide sans erreur"""
    technical = {
        "id",
        "created_at",
        "modified_at",
        "pennylane_id",
        "error",
        "error_text",
        "export",
        "invalid",
        "file_name",
        "syntax",
        "invoice_year",
        "seller_ident",
        "xml",
    }
    tables = {ElectronicInvoice: mapping.HEADER, ElectronicInvoiceLine: mapping.LINE}
    tables.update(
        (model, columns)
        for model, (_, columns) in {**mapping.HEADER_GROUPS, **mapping.LINE_GROUPS}.items()
    )

    for model, columns in tables.items():
        ignored = technical if model is ElectronicInvoice else {"id", "invoice", "line"}
        assert {field.name for field in model._meta.fields} - ignored == set(columns)
