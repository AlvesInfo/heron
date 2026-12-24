"""Tests du reversement des factures électroniques dans les imports EDI"""
from datetime import date
from decimal import Decimal
from uuid import uuid4

import pytest
from django.urls import reverse

from apps.accountancy.models import VatRatSage, VatSage
from apps.book.models import Society
from apps.data_flux.models import Trace
from apps.edi.bin.edi_post_processing_pool import post_general
from apps.edi.models import EdiImport, EdiImportControl
from apps.electronic_invoices import tasks
from apps.electronic_invoices.bin.edi_import_rows import get_edi_rows
from apps.electronic_invoices.exceptions import ElectronicInvoiceError
from apps.electronic_invoices.exports import exports_edi_import
from apps.electronic_invoices.models import (
    ElectronicInvoice,
    ElectronicInvoiceAllowance,
    ElectronicInvoiceLine,
)
from apps.electronic_invoices.tests.helpers_pennylane import cii
from apps.electronic_invoices.tests.helpers_pennylane import ubl as ubl_without_vat
from apps.parameters.bin.core import have_action_in_progress
from apps.parameters.models import ActionInProgress, IconOriginChoice, UnitChoices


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
    api.add(3, cii("C-1"))

    progress = launch()

    assert progress.status == "completed"
    assert "2 facture(s) reversée(s) dans les imports EDI, 1 non" in progress.completion_message
    assert "1 sans tiers X3 à compléter" in progress.completion_message
    trace = Trace.objects.get(trace_name__startswith="Reversement")
    assert edi == [str(trace.uuid_identification), "post_processing_all", "set_exclusions"]
    row = EdiImport.objects.get(invoice_number="F-1")
    assert (row.bi_id, row.uuid_identification) == (1, trace.uuid_identification)
    assert (row.gross_amount, row.net_amount) == (105, 100)
    assert ElectronicInvoice.objects.get(pennylane_id=1).export is True
    # Tiers inconnu : insérée quand même, à compléter dans l'écran des factures sans tiers X3
    unknown = EdiImport.objects.get(invoice_number="F-2")
    assert (unknown.supplier_ident, unknown.third_party_num) == ("555555555", None)
    assert (unknown.vat_regime, row.vat_regime) == ("FRA", "FRA")
    # Facture sans ligne : visible dans l'écran des erreurs et dans la trace
    refused = ElectronicInvoice.objects.get(pennylane_id=3)
    assert (refused.export, refused.error) == (False, True)
    assert "sans ligne" in refused.error_text and "sans ligne" in trace.comment

    # Les factures déjà reversées ne le sont pas deux fois
    launch()
    assert EdiImport.objects.count() == 2


@pytest.mark.parametrize("flag", ["error", "invalid"])
def test_invoice_in_error_or_invalid_is_not_exported(api, launch, edi, flag):
    make_invoice(
        [("100", "20", "S", "4")],
        seller_legal_id="123456789",
        invoice_amount_without_tax=Decimal("100"),
        invoice_amount_with_tax=Decimal("120"),
        **{flag: True},
    )

    assert "EDI" not in launch().completion_message
    assert not EdiImport.objects.exists()

    ElectronicInvoice.objects.update(**{flag: False})
    assert "1 facture(s) reversée(s)" in launch().completion_message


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


def test_unknown_supplier_invoice_is_not_exported_twice(api, launch, edi):
    """Tables Pennylane vidées puis réimportées, alors que le premier lot attend son tiers"""
    api.add(1, ubl("F-1", siren="555555555"))
    launch()
    ElectronicInvoice.objects.all().delete()
    launch()

    assert EdiImport.objects.count() == 1
    assert "déjà présente dans les imports EDI" in ElectronicInvoice.objects.get().error_text


def test_invoices_are_grouped_by_supplier_and_month(api, launch, edi, client, user):
    """Écran 2.1 : une ligne par fournisseur et par mois, à comparer au relevé reçu"""

    def get_groups():
        # Fait par les post-traitements EDI, simulés ici
        for row in EdiImport.objects.all():
            row.valid, row.third_party_num = True, "ETUI001"
            row.save()
        url = reverse("validation_purchases:integration_purchases")
        return [
            (row["supplier"], row["invoice_month"].month, row["qty_invoices"], row["uuid_control"])
            for row in client.get(url).context["integration_purchases"]
        ]

    client.force_login(user, backend="django.contrib.auth.backends.ModelBackend")
    october = ubl("F-3").replace(b"2026-09-15", b"2026-10-02")
    api.add(1, ubl("F-1"))
    api.add(2, ubl("F-2").replace("Étui &amp; Cie".encode(), b"ETUI ET CIE"))
    api.add(3, october)
    launch()
    assert get_groups() == [("Étui & Cie", 9, 2, None), ("Étui & Cie", 10, 1, None)]

    # Relevé de septembre saisi et validé, puis une facture de septembre arrive
    control = EdiImportControl.objects.create(statement_without_tax=300, valid=True)
    EdiImport.objects.filter(invoice_month=date(2026, 9, 1)).update(uuid_control=control)
    api.add(4, ubl("F-4"))
    assert "1 relevé(s) à pointer de nouveau" in launch().completion_message

    uuid_control = control.uuid_identification
    assert get_groups() == [("Étui & Cie", 9, 3, uuid_control), ("Étui & Cie", 10, 1, None)]
    control.refresh_from_db()
    assert control.valid is False


def test_same_number_from_two_suppliers_waits_for_next_launch(api, launch, edi):
    api.add(1, ubl("F-1"))
    api.add(2, ubl("F-1", siren="555555555"))

    assert "1 reportée(s)" in launch().completion_message
    assert ElectronicInvoice.objects.filter(export=True).count() == 1
    launch()
    assert ElectronicInvoice.objects.filter(export=True, error=False).count() == 2


def test_failure_cancels_everything_and_is_retried(api, launch, edi, monkeypatch):
    def crash():
        # Le verrou est visible des autres modules pendant le reversement
        assert have_action_in_progress()
        raise ValueError("boum")

    monkeypatch.setattr(exports_edi_import, "post_processing_all", crash)
    api.add(1, ubl("F-1"))

    assert "Reversement EDI interrompu" in launch().completion_message
    assert not EdiImport.objects.exists()
    assert ElectronicInvoice.objects.get().export is False
    trace = Trace.objects.get(trace_name__startswith="Reversement")
    assert (trace.errors, trace.created_numbers_records) == (True, 0)
    assert "interrompu" in trace.comment
    assert not have_action_in_progress()

    # Reprise au lancement suivant
    monkeypatch.setattr(exports_edi_import, "post_processing_all", lambda: None)
    assert "1 facture(s) reversée(s)" in launch().completion_message
    assert ElectronicInvoice.objects.get().export is True


def test_export_waits_for_running_action(api, launch, edi):
    ActionInProgress.objects.create(action="insertion_invoices", in_progress=True)
    api.add(1, ubl("F-1"))

    assert "reporté" in launch().completion_message
    assert "reporté" in Trace.objects.get(trace_name__startswith="Reversement").comment
    ActionInProgress.objects.all().delete()
    assert "1 facture(s) reversée(s)" in launch().completion_message
    assert EdiImport.objects.count() == 1


@pytest.mark.parametrize("supplier_regime", ["FRA", "CEE", "DEL", None])
def test_vat_code_comes_from_the_invoice(api, launch, edi, monkeypatch, supplier_regime):
    """La TVA de la facture fait foi, quel que soit le régime de la fiche tiers"""
    monkeypatch.setattr(exports_edi_import, "post_general", post_general)
    UnitChoices.objects.get_or_create(num=1)
    for vat, regime, rate in (
        ("001", "FRA", 20),
        ("004", "FRA", 0),
        ("005", "FRA", 20),
        ("011", "CEE", 0),
        ("015", "CEE", 20),
    ):
        VatSage.objects.create(vat=vat, vat_regime=regime, auuid=uuid4())
        VatRatSage.objects.create(
            vat_id=vat, rate=rate, vat_start_date=date(2014, 1, 1), auuid=uuid4()
        )
    Society.objects.filter(third_party_num="ETUI001").update(vat_sheme_supplier=supplier_regime)
    api.add(1, ubl("F-1"))
    exempt = ubl("F-2").replace(b"<cbc:Percent>20<", b"<cbc:Percent>0<")
    exempt = exempt.replace(b"<cbc:ID>S<", b"<cbc:ID>E<").replace(b">120.00", b">100.00")
    api.add(2, exempt)

    launch()

    assert set(EdiImport.objects.values_list("invoice_number", "vat", "vat_regime")) == {
        ("F-1", "001", "FRA"),
        ("F-2", "004", "FRA"),
    }
