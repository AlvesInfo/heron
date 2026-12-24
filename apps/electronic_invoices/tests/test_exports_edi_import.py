"""Tests du reversement des factures électroniques dans les imports EDI"""
from datetime import date
from decimal import Decimal

import pytest

from apps.book.models import Society
from apps.data_flux.models import Trace
from apps.edi.models import EdiImport
from apps.electronic_invoices import tasks
from apps.electronic_invoices.bin.edi_import_rows import get_edi_rows
from apps.electronic_invoices.exceptions import ElectronicInvoiceError
from apps.electronic_invoices.exports import exports_edi_import
from apps.electronic_invoices.models import (
    ElectronicInvoice,
    ElectronicInvoiceAllowance,
    ElectronicInvoiceLine,
)
from apps.electronic_invoices.tests.helpers_pennylane import ubl as ubl_without_vat
from apps.parameters.models import ActionInProgress, IconOriginChoice


@pytest.fixture
def edi(api, monkeypatch):
    """Vrai reversement, un tiers connu ; les post-traitements EDI ont leurs propres tests"""
    monkeypatch.setattr(tasks, "export_to_edi_import", exports_edi_import.export_to_edi_import)
    IconOriginChoice.objects.get_or_create(origin=1)
    Society.objects.create(
        third_party_num="ETUI001", name="Étui", centers_suppliers_indentifier="999|123456789|"
    )
    calls = []
    monkeypatch.setattr(
        exports_edi_import, "post_general", lambda uuid, _: calls.append(str(uuid))
    )
    monkeypatch.setattr(
        exports_edi_import, "post_processing_all", lambda: calls.append("post_processing_all")
    )
    monkeypatch.setattr(
        exports_edi_import, "set_exclusions", lambda: calls.append("set_exclusions")
    )
    return calls


def ubl(number, siren="123456789"):
    """Facture dont la ligne porte la TVA, comme la norme l'exige"""
    name = b"<cbc:Name>Monture</cbc:Name>"
    vat = b"<cbc:ID>S</cbc:ID><cbc:Percent>20</cbc:Percent>"
    vat = b"<cac:ClassifiedTaxCategory>" + vat + b"</cac:ClassifiedTaxCategory>"

    return ubl_without_vat(number, siren=siren).replace(name, name + vat)


def make_invoice(lines, allowances=(), **values):
    """Facture en base : lignes (net, taux, catégorie, qté), pieds (net, taux, est un frais)"""
    invoice = ElectronicInvoice.objects.create(
        **{
            "pennylane_id": 1,
            "invoice_number": "F-1",
            "invoice_date": date(2026, 9, 15),
            "invoice_year": 2026,
            "invoice_type": "380",
            "devise": "EUR",
            "seller_name": "Étui",
            "xml": "<x/>",
            **values,
        }
    )

    for net_amount, vat_rate, vat_category, qty in lines:
        ElectronicInvoiceLine.objects.create(
            invoice=invoice,
            libelle="Monture",
            net_amount=Decimal(net_amount),
            vat_rate=vat_rate and Decimal(vat_rate),
            vat_category=vat_category,
            qty=Decimal(qty),
        )

    for net_amount, vat_rate, is_charge in allowances:
        ElectronicInvoiceAllowance.objects.create(
            invoice=invoice,
            net_amount=Decimal(net_amount),
            vat_rate=Decimal(vat_rate),
            is_charge=is_charge,
        )

    invoice.refresh_from_db()
    return invoice


def test_rows_skip_subtotals_and_add_footer_amounts(db):
    invoice = make_invoice(
        [("100", "20", "S", "4"), ("100", None, None, "1")],
        [("10", "20", False), ("5", "20", True)],
        invoice_amount_without_tax=Decimal("95"),
        invoice_amount_with_tax=Decimal("114"),
    )

    rows = get_edi_rows(invoice, "123456789", None)

    assert [(r.net_amount, r.qty, r.net_unit_price, r.vat_rate) for r in rows] == [
        (100, 4, 25, Decimal("0.2")),
        (-10, -1, 10, Decimal("0.2")),
        (5, 1, 5, Decimal("0.2")),
    ]
    assert [r.reference_article for r in rows] == ["Monture", "REMISE", "FRAIS"]


@pytest.mark.parametrize("invoice_type, sign", [("381", 1), ("381", -1), ("380", -1)])
def test_credit_note_is_always_negative(db, invoice_type, sign):
    invoice = make_invoice(
        [(100 * sign, "20", "S", "4")],
        invoice_type=invoice_type,
        invoice_amount_without_tax=Decimal(100 * sign),
        invoice_amount_with_tax=Decimal(120 * sign),
    )

    (row,) = get_edi_rows(invoice, "123456789", None)

    assert (row.invoice_type, row.net_amount, row.qty) == ("381", -100, -4)
    assert (row.invoice_amount_without_tax, row.invoice_amount_with_tax) == (-100, -120)


@pytest.mark.parametrize(
    "values, message",
    [
        ({"invoice_amount_without_tax": Decimal("99")}, "total HT"),
        ({"invoice_amount_with_tax": Decimal("120.02")}, "total TTC"),
        ({"invoice_type": "751"}, "type de facture"),
        ({"invoice_number": "F" * 36}, "35 caractères"),
    ],
)
def test_wrong_invoice_is_refused(db, values, message):
    invoice = make_invoice(
        [("100", "20", "S", "4")],
        **{
            "invoice_amount_without_tax": Decimal("100"),
            "invoice_amount_with_tax": Decimal("120"),
            **values,
        },
    )

    with pytest.raises(ElectronicInvoiceError, match=message):
        get_edi_rows(invoice, "123456789", None)


def test_export_follows_the_import(api, launch, edi):
    api.add(1, ubl("F-1"))
    api.add(2, ubl("F-2", siren="555555555"))

    progress = launch()

    assert progress.status == "completed"
    assert "1 facture(s) reversée(s) dans les imports EDI, 1 non" in progress.completion_message
    trace = Trace.objects.get(trace_name__startswith="Reversement")
    assert edi == [str(trace.uuid_identification), "post_processing_all", "set_exclusions"]
    row = EdiImport.objects.get()
    assert (row.bi_id, row.uuid_identification) == (1, trace.uuid_identification)
    assert (row.gross_amount, row.net_amount) == (105, 100)
    assert ElectronicInvoice.objects.get(pennylane_id=1).export is True
    # Fournisseur inconnu : visible dans l'écran des erreurs et dans la trace
    unknown = ElectronicInvoice.objects.get(pennylane_id=2)
    assert (unknown.export, unknown.error) == (False, True)
    assert "555555555" in unknown.error_text and "555555555" in trace.comment

    # Une fois le tiers renseigné, la facture part au lancement suivant, et elle seule
    Society.objects.update(centers_suppliers_indentifier="123456789|555555555|")
    launch()
    unknown.refresh_from_db()
    assert (unknown.export, unknown.error, unknown.error_text) == (True, False, None)
    assert EdiImport.objects.count() == 2


def test_invoice_already_in_heron_is_not_exported(api, launch, edi):
    EdiImport.objects.create(
        third_party_num="ETUI001",
        invoice_number="F-1",
        invoice_date=date(2026, 9, 1),
        invoice_year=2026,
    )
    api.add(1, ubl("F-1"))

    launch()

    assert EdiImport.objects.count() == 1
    assert "déjà présente" in ElectronicInvoice.objects.get().error_text
    assert edi == []


def test_same_number_from_two_suppliers_waits_for_next_launch(api, launch, edi):
    Society.objects.create(
        third_party_num="AUTRE01", name="Autre", centers_suppliers_indentifier="555555555|"
    )
    api.add(1, ubl("F-1"))
    api.add(2, ubl("F-1", siren="555555555"))

    assert "1 reportée(s)" in launch().completion_message
    assert ElectronicInvoice.objects.filter(export=True).count() == 1
    launch()
    assert ElectronicInvoice.objects.filter(export=True, error=False).count() == 2


def test_failure_cancels_everything_and_releases_the_lock(api, launch, edi, monkeypatch):
    def crash():
        raise ValueError("boum")

    monkeypatch.setattr(exports_edi_import, "post_processing_all", crash)
    api.add(1, ubl("F-1"))

    assert "Reversement EDI interrompu" in launch().completion_message
    assert not EdiImport.objects.exists()
    assert ElectronicInvoice.objects.get().export is False
    assert Trace.objects.get(trace_name__startswith="Reversement").errors is True
    assert not ActionInProgress.objects.filter(in_progress=True).exists()


def test_export_waits_for_running_action(api, launch, edi):
    ActionInProgress.objects.create(action="insertion_invoices", in_progress=True)
    api.add(1, ubl("F-1"))

    assert "reporté" in launch().completion_message
    ActionInProgress.objects.all().delete()
    assert "1 facture(s) reversée(s)" in launch().completion_message
    assert EdiImport.objects.count() == 1
