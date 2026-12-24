"""Tests de l'écran des factures Pennylane en attente de reversement EDI"""

from unittest import mock
from uuid import uuid4

import pytest
from django.urls import reverse
from django.utils import timezone
from django_celery_results.models import TaskResult

from apps.core.models import SSEProgress
from apps.electronic_invoices import tasks
from apps.electronic_invoices.exceptions import ElectronicInvoiceError
from apps.electronic_invoices.models import ElectronicInvoice
from apps.electronic_invoices.views import views_pending
from apps.parameters.models import ActionInProgress

URL = "electronic_invoices:pennylane_pending_list"


@pytest.fixture
def screen(client, user, monkeypatch):
    """Utilisateur connecté, une facture en attente et Celery simulé"""
    client.force_login(user, backend="django.contrib.auth.backends.ModelBackend")
    ElectronicInvoice.objects.create(pennylane_id=1, invoice_number="EN-ATTENTE", xml="<x/>")
    delay = mock.Mock()
    monkeypatch.setattr(tasks.launch_pennylane_to_edi, "delay", delay)
    return delay


def test_list_only_shows_pending_invoices(client, screen):
    for number, flag in (("ERREUR-1", "error"), ("INVALIDE-1", "invalid"), ("FAITE-1", "export")):
        ElectronicInvoice.objects.create(
            pennylane_id=len(number) * 100, invoice_number=number, xml="<x/>", **{flag: True}
        )

    page = client.get(reverse(URL)).content.decode()

    assert "EN-ATTENTE" in page
    assert 'id="pending_form"' in page
    assert not any(number in page for number in ("ERREUR-1", "INVALIDE-1", "FAITE-1"))


def test_launch(client, user, screen):
    response = client.post(reverse(URL)).json()

    screen.assert_called_once_with(user.pk, response["job_id"])
    assert SSEProgress.objects.get(job_id=response["job_id"]).status == "in_progress"

    ElectronicInvoice.objects.update(export=True)
    assert client.post(reverse(URL)).json() == {"success": False}
    assert 'id="pending_form"' not in client.get(reverse(URL)).content.decode()
    screen.assert_called_once()


@pytest.mark.parametrize("busy", ["flag", "task"])
def test_other_modules_block_the_launch(client, screen, busy):
    if busy == "flag":
        ActionInProgress.objects.create(action="insertion_invoices", in_progress=True)
    else:
        TaskResult.objects.create(task_id="1", task_name="rfa", status="STARTED")

    page = client.get(reverse(URL)).content.decode()

    assert "une facturation est en cours" in page
    assert 'id="pending_form"' not in page
    assert client.post(reverse(URL)).json() == {"success": False}
    screen.assert_not_called()


def test_flag_and_task_left_by_a_killed_export_do_not_block(client, screen):
    ActionInProgress.objects.create(action="pennylane_to_edi", in_progress=True)
    TaskResult.objects.create(task_id="1", task_name="pennylane_to_edi", status="STARTED")

    assert 'id="pending_form"' in client.get(reverse(URL)).content.decode()
    assert not ActionInProgress.objects.filter(in_progress=True).exists()
    assert client.post(reverse(URL)).json()["success"] is True


def test_running_export_shows_its_progress(client, user, screen, monkeypatch):
    monkeypatch.setattr(views_pending, "is_export_running", lambda: True)
    SSEProgress.objects.create(
        job_id="job-1",
        user=user,
        task_type="pennylane_to_edi",
        status="in_progress",
        started_at=timezone.now(),
    )

    page = client.get(reverse(URL)).content.decode()

    assert 'showProgress("job\\u002D1")' in page
    assert 'id="pending_form"' not in page
    assert client.post(reverse(URL)).json() == {"success": False}


@pytest.mark.parametrize(
    ("result", "status", "text"),
    [
        ("2 facture(s) reversée(s)", "completed", "2 facture(s) reversée(s)"),
        ("", "completed", "Aucune facture en attente"),
        (ElectronicInvoiceError("Reversement EDI reporté"), "failed", "Reversement EDI reporté"),
        (ValueError("boum"), "failed", "consulter les logs"),
    ],
)
def test_task(user, monkeypatch, result, status, text):
    monkeypatch.setattr(tasks, "export_to_edi_import", mock.Mock(side_effect=[result]))
    progress = SSEProgress.objects.create(
        job_id=str(uuid4()), user=user, task_type="pennylane_to_edi", total_items=1
    )

    tasks.launch_pennylane_to_edi(user.pk, progress.job_id)

    progress.refresh_from_db()
    assert progress.status == status
    assert text in (progress.completion_message or progress.error_message)
