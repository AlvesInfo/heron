"""Tests de la lecture des factures UBL, CII et Factur-X"""

from datetime import date
from decimal import Decimal

import pytest

from apps.electronic_invoices.bin.read_electronic_invoices import parse_invoice
from apps.electronic_invoices.exceptions import ElectronicInvoiceError
from apps.electronic_invoices.models import (
    ElectronicInvoiceAllowance,
    ElectronicInvoiceNote,
    ElectronicInvoiceVat,
)
from apps.electronic_invoices.tests.helpers_pennylane import cii, pdf, ubl


@pytest.mark.parametrize(("root", "invoice_type"), [("Invoice", "380"), ("CreditNote", "381")])
def test_parse_ubl(root, invoice_type):
    header, groups, lines = parse_invoice(ubl(root=root))

    assert header["syntax"] == "UBL"
    assert header["invoice_type"] == invoice_type
    assert header["invoice_date"] == date(2026, 9, 15)
    assert header["seller_name"] == "Étui & Cie"
    assert header["creditor_identifier"] == "FR00ZZZ123"
    assert header["invoice_amount_tax"] == Decimal(20)
    assert header["due_date"] is None
    assert "Couleur" in header["xml"]
    assert groups[ElectronicInvoiceNote] == [
        {"subject_code": "AAB", "content": "#AAB#Pas d'escompte"}
    ]
    assert groups[ElectronicInvoiceVat][0]["rate"] == Decimal(20)
    # La remise de ligne ne doit pas être prise pour une remise de pied
    assert groups[ElectronicInvoiceAllowance] == []
    ((line, line_groups),) = lines
    assert (line["qty"], line["unit_code"], line["vat_rate"]) == (Decimal(4), "C62", None)
    assert [len(rows) for rows in line_groups.values()] == [0, 1, 1]


def test_parse_cii_without_optional_elements():
    """Sans élément facultatif, ni ligne, et avec des totaux à zéro"""
    header, groups, lines = parse_invoice(cii())

    assert header["syntax"] == "CII"
    assert header["seller_ident"] == "987654321"
    assert header["invoice_amount_with_tax"] == 0
    assert header["order_reference"] is None
    assert not any(groups.values())
    assert lines == []


def test_parse_facturx_ignores_other_attachments():
    content = pdf([("annexe.xml", b"<annexe/>"), ("factur-x.xml", cii("FX-1"))])
    header, _, _ = parse_invoice(content)

    assert (header["syntax"], header["invoice_number"]) == ("FACTUR-X", "FX-1")


@pytest.mark.parametrize(
    ("content", "message"),
    [
        (pdf(), "PDF sans facture"),
        (pdf([("annexe.xml", b"<annexe/>")]), "pas un Factur-X"),
        (b"%PDF-1.4 tronque", "PDF sans facture"),
        (b"pas du xml", "XML illisible"),
        (b"<autre/>", "format inconnu"),
        (ubl(number=""), "invoice_number"),
        (ubl().replace(b"2026-09-15", b"15/09/2026"), "valeur invalide pour invoice_date"),
    ],
)
def test_parse_unreadable_file(content, message):
    with pytest.raises(ElectronicInvoiceError, match=message):
        parse_invoice(content)


def test_parse_does_not_read_local_files(tmp_path):
    """Entité externe (XXE) dans le fichier d'un fournisseur"""
    secret = tmp_path / "secret.txt"
    secret.write_text("mot de passe")
    content = ubl(number="F-1&xxe;").replace(
        b"<Invoice", f'<!DOCTYPE a [<!ENTITY xxe SYSTEM "{secret}">]><Invoice'.encode(), 1
    )

    assert "mot de passe" not in str(parse_invoice(content))
