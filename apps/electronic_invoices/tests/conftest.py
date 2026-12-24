"""Fixtures propres aux tests de l'app electronic_invoices

Les modules de l'app sont importés dans les fixtures : pytest lit ce fichier avant que Django
soit prêt.
"""
from uuid import uuid4

import pytest
import requests
from django.contrib.auth import get_user_model


@pytest.fixture
def user(db):
    """Utilisateur connecté"""
    return get_user_model().objects.create(
        username="pennylane", email="pennylane@example.com", is_active=True, is_staff=True
    )


@pytest.fixture
def api(db, monkeypatch, settings, tmp_path):
    """Pennylane simulé et répertoires temporaires, sans le reversement EDI (fixture edi)"""
    from apps.electronic_invoices import tasks
    from apps.electronic_invoices.bin.start_month import START_MONTH
    from apps.electronic_invoices.tests.helpers_pennylane import FakePennylane
    from apps.parameters.models import Parameters

    parameter = Parameters.objects.create(name=START_MONTH, char_01="2026-09-01")
    # Réglé depuis longtemps, sinon toute la liste est relue
    Parameters.objects.filter(pk=parameter.pk).update(modified_at="2026-01-01T00:00Z")
    settings.PENNYLANE_API_TOKEN = "jeton"
    settings.PENNYLANE_DIR = tmp_path / "processing"
    settings.BACKUP_PENNYLANE = tmp_path / "backup"
    monkeypatch.setattr(tasks, "export_to_edi_import", lambda _: "")
    fake = FakePennylane()
    monkeypatch.setattr(
        requests.Session, "get", lambda _, url, **kwargs: fake.get(url, **kwargs)
    )
    return fake


@pytest.fixture
def launch(user):
    """Lance la récupération et renvoie sa progression"""
    from apps.core.models import SSEProgress
    from apps.electronic_invoices.tasks import launch_pennylane_import

    def run():
        progress = SSEProgress.objects.create(
            job_id=str(uuid4()), user=user, task_type="pennylane_import"
        )
        launch_pennylane_import(user.pk, progress.job_id)
        progress.refresh_from_db()
        return progress

    return run
