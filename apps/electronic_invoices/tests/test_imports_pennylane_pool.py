"""Tests de l'import des factures électroniques Pennylane"""
from datetime import timedelta
from unittest import mock

import requests
from django.utils import timezone

from apps.data_flux.models import Trace
from apps.electronic_invoices.bin.api_pennylane import INVOICES_URL
from apps.electronic_invoices.models import ElectronicInvoice
from apps.electronic_invoices.tests.helpers_pennylane import FILES_HOST, cii, pdf, ubl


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
    assert ElectronicInvoice.objects.get().pennylane_id == 2
    assert [file.name for file in settings.PENNYLANE_DIR.iterdir()] == ["1.xml"]
    trace = Trace.objects.get(flow_name="Pennylane")
    assert trace.errors is True
    assert "format inconnu" in trace.comment
    # Le n° vient du fournisseur et s'affiche en HTML
    assert "<b>" not in trace.comment and "<b>" not in str(progress.metadata)

    # Corrigée, elle est reprise au lancement suivant
    api.files[FILES_HOST + "1"] = ubl("F-2")
    launch()
    assert ElectronicInvoice.objects.count() == 2
    assert list(settings.PENNYLANE_DIR.iterdir()) == []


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


def test_api_error_is_reported(api, launch, monkeypatch):
    monkeypatch.setattr(requests.Session, "get", mock.Mock(side_effect=requests.ConnectionError))
    progress = launch()

    assert progress.status == "failed"
    assert "consulter les logs" in progress.error_message
