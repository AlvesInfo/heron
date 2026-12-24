"""Tests de l'import des factures électroniques Pennylane"""

from datetime import timedelta
from unittest import mock

import requests
from django.utils import timezone

from apps.data_flux.models import Trace
from apps.electronic_invoices.bin.api_pennylane import INVOICES_URL
from apps.electronic_invoices.bin.start_month import START_MONTH
from apps.electronic_invoices.models import ElectronicInvoice
from apps.electronic_invoices.tests.helpers_pennylane import FILES_HOST, cii, pdf, ubl
from apps.parameters.models import Parameters


def test_import_all_formats_without_duplicates(api, launch, settings, caplog):
    api.pages.append([])
    api.add(1, ubl("F-1"))
    api.add(2, ubl("F-1", root="CreditNote"))
    api.add(3, cii("C-1"), page=1)
    # Factur-X reçu tel quel : pas de fichier source, le PDF est la facture
    facturx = pdf([("factur-x.xml", cii("C-2"))])
    api.add(4, facturx, page=1, source_file_url=None, e_invoicing={"status": None})
    # Simple PDF : pas une facture électronique
    api.add(5, pdf(), page=1, source_file_url=None)
    # Même facture que la 1, saisie deux fois dans Pennylane
    api.add(6, ubl("F-1"), page=1)

    progress = launch()

    assert progress.status == "completed"
    assert progress.completion_message.startswith("4 facture(s) récupérée(s), 1 doublon(s)")
    logs = [record.message for record in caplog.records if record.name == "edi"]
    assert progress.job_id in logs[0]
    assert progress.completion_message in logs[-1]
    assert (progress.total_items, progress.processed_items, progress.failed_items) == (5, 5, 0)
    assert set(ElectronicInvoice.objects.values_list("pennylane_id", flat=True)) == {1, 2, 3, 4}
    # Les factures importées sont seulement comptées dans la trace
    trace = Trace.objects.get(flow_name="Pennylane")
    assert (trace.errors, trace.created_numbers_records) == (False, 4)
    assert trace.comment.split("<br>") == [
        progress.completion_message,
        "&lt;b&gt;6&lt;/b&gt; (Pennylane 6) : doublon ignoré, déjà en base",
    ]
    line = ElectronicInvoice.objects.get(pennylane_id=1).lines.get()
    assert line.attributes.get().value == "Noir"
    assert line.allowances.get().is_charge is False
    assert {file.name for file in settings.BACKUP_PENNYLANE.iterdir()} == {
        "1.xml",
        "2.xml",
        "3.xml",
        "4.pdf",
    }
    assert list(settings.PENNYLANE_DIR.iterdir()) == []

    # Deuxième lancement : rien de nouveau, et les factures connues ne sont pas retéléchargées
    api.calls.clear()
    assert launch().completion_message.startswith("0 facture(s) récupérée(s)")
    assert ElectronicInvoice.objects.count() == 4
    assert FILES_HOST + "1" not in {url for url, _ in api.calls}


def test_token_is_only_sent_to_pennylane(api, launch):
    api.add(1, ubl())
    launch()

    assert dict(api.calls) == {
        INVOICES_URL: {"Authorization": "Bearer jeton"},
        FILES_HOST + "1": {},
    }


def test_error_on_one_invoice_does_not_stop_the_others(api, launch, settings):
    api.add(1, b"<autre/>")
    api.add(2, ubl())

    progress = launch()

    assert (progress.status, progress.failed_items) == ("completed", 1)
    assert ElectronicInvoice.objects.get(error=False).pennylane_id == 2
    in_error = ElectronicInvoice.objects.get(error=True)
    assert (in_error.pennylane_id, in_error.xml) == (1, None)
    assert "format inconnu" in in_error.error_text
    assert [file.name for file in settings.PENNYLANE_DIR.iterdir()] == ["1.xml"]
    trace = Trace.objects.get(flow_name="Pennylane")
    assert trace.errors is True
    assert "format inconnu" in trace.comment
    # Le n° vient du fournisseur et s'affiche en HTML
    assert "<b>" not in trace.comment
    assert "<b>" not in str(progress.metadata)

    # Corrigée, elle est reprise au lancement suivant
    api.files[FILES_HOST + "1"] = ubl("F-2")
    launch()
    assert ElectronicInvoice.objects.filter(error=False, error_text=None).count() == 2
    assert ElectronicInvoice.objects.get(pennylane_id=1).lines.count() == 1
    assert list(settings.PENNYLANE_DIR.iterdir()) == []


def test_invoice_in_error_keeps_pennylane_values(api, launch):
    api.add(
        1,
        b"<autre/>",
        label="ACME - OPTIQUE - <b>1</b>",
        date="2026-12-01",
        currency="EUR",
        currency_amount="120.00",
        currency_amount_before_tax="100.00",
    )
    launch()

    invoice = ElectronicInvoice.objects.get()
    assert (invoice.seller_name, invoice.invoice_number) == ("ACME - OPTIQUE", "<b>1</b>")
    assert (str(invoice.invoice_date), invoice.invoice_amount_with_tax) == ("2026-12-01", 120)


def test_invalidated_invoice_is_not_retried(api, launch):
    api.add(1, b"<autre/>")
    launch()
    ElectronicInvoice.objects.update(invalid=True)

    api.files[FILES_HOST + "1"] = ubl("F-1")
    assert launch().total_items == 0
    assert ElectronicInvoice.objects.get().xml is None


def test_invoice_in_error_found_to_be_a_duplicate_is_removed(api, launch):
    api.add(1, ubl("F-1"))
    api.add(2, b"<autre/>")
    launch()

    api.files[FILES_HOST + "2"] = ubl("F-1")
    assert "1 doublon(s)" in launch().completion_message
    assert ElectronicInvoice.objects.get().pennylane_id == 1


def test_404_on_a_file_is_traced_without_its_url(api, launch):
    api.add(1, ubl())
    api.add(2, ubl("F-2"))
    api.status[FILES_HOST + "1"] = 404
    launch()

    error_text = ElectronicInvoice.objects.get(error=True).error_text
    trace = Trace.objects.get(flow_name="Pennylane")
    lines = trace.comment.split("<br>")
    assert "HTTP 404" in error_text
    assert FILES_HOST not in trace.comment
    assert trace.errors
    assert lines[1].endswith(f"(Pennylane 1) : {error_text}")
    assert len(lines) == 2
    assert lines[0].startswith("1 facture(s) récupérée(s)")


def test_404_on_the_list_is_traced(api, launch):
    api.status[INVOICES_URL] = 404
    assert launch().status == "failed"

    trace = Trace.objects.get(flow_name="Pennylane")
    assert trace.errors is True
    assert "interrompue : Pennylane a répondu par une erreur HTTP 404" in trace.comment


def test_only_recent_invoices_are_read_again(api, launch):
    api.add(1, b"<autre/>")
    api.add(2, ubl("F-2"))
    api.pages.append([])
    api.add(3, b"<autre/>", page=1)
    launch()
    recorded = ElectronicInvoice.objects.filter(pennylane_id=2)

    # Moins de 60 jours : tout est relu, les factures en erreur sont retentées
    recorded.update(created_at=timezone.now() - timedelta(days=59))
    assert launch().failed_items == 2

    # Au-delà : la lecture repart après la dernière facture enregistrée, page suivante comprise
    recorded.update(created_at=timezone.now() - timedelta(days=61))
    api.calls.clear()
    assert launch().failed_items == 1
    assert {url for url, _ in api.calls} == {INVOICES_URL, FILES_HOST + "3"}


def test_invoices_before_start_month_are_ignored(api, launch):
    """Rien n'est téléchargé avant le mois de démarrage, une facture sans date est gardée"""
    api.add(1, ubl("F-1"), date="2026-08-31")
    api.add(2, ubl("F-2"), date="2026-09-01")
    api.add(3, ubl("F-3"), date=None)

    progress = launch()

    assert set(ElectronicInvoice.objects.values_list("pennylane_id", flat=True)) == {2, 3}
    assert progress.total_items == 2
    assert "1 facture(s) antérieure(s) à septembre 2026 ignorée(s)" in progress.completion_message
    assert FILES_HOST + "1" not in {url for url, _ in api.calls}


def test_earlier_start_month_is_taken_even_after_retry_days(api, launch):
    """Mois avancé dans le passé : les factures d'avant sont reprises, même longtemps après"""
    api.add(1, ubl("F-1"), date="2026-08-31")
    api.add(2, ubl("F-2"), date="2026-09-01")
    launch()
    ElectronicInvoice.objects.update(created_at=timezone.now() - timedelta(days=90))
    parameter = Parameters.objects.get(name=START_MONTH)
    parameter.char_01 = "2026-08-01"
    parameter.save()
    launch()

    assert ElectronicInvoice.objects.count() == 2


def test_import_needs_start_month(api, launch):
    Parameters.objects.filter(name=START_MONTH).update(char_01=None)
    api.add(1, ubl())

    assert launch().status == "failed"
    assert api.calls == []


def test_api_error_is_reported(api, launch, monkeypatch):
    monkeypatch.setattr(requests.Session, "get", mock.Mock(side_effect=requests.ConnectionError))
    progress = launch()

    assert progress.status == "failed"
    assert "consulter les logs" in progress.error_message
    assert "n&#x27;a pas répondu" in Trace.objects.get(flow_name="Pennylane").comment


def test_invoices_received_before_an_interruption_are_traced(api, launch):
    api.add(1, ubl())
    api.pages.append(None)  # page suivante inexploitable
    assert launch().status == "failed"

    comment = Trace.objects.get(flow_name="Pennylane").comment
    assert "Récupération interrompue" in comment
    assert "1 facture(s) récupérée(s)" in comment
