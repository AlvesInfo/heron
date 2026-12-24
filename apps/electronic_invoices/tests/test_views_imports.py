"""Tests de l'écran de récupération Pennylane"""
from unittest import mock

from django.urls import reverse

from apps.electronic_invoices.tasks import launch_pennylane_import


def test_view(api, client, user, settings, monkeypatch):
    url = reverse("electronic_invoices:import_pennylane")
    delay = mock.Mock()
    monkeypatch.setattr(launch_pennylane_import, "delay", delay)
    client.force_login(user, backend="django.contrib.auth.backends.ModelBackend")

    settings.PENNYLANE_API_TOKEN = ""
    assert "PENNYLANE_API_TOKEN" in client.get(url).content.decode()
    assert client.post(url).json() == {"success": False}

    settings.PENNYLANE_API_TOKEN = "jeton"
    assert 'id="pennylane_form"' in client.get(url).content.decode()
    response = client.post(url).json()
    delay.assert_called_once_with(user.pk, response["job_id"])

    # Un deuxième clic ne lance pas une deuxième récupération
    assert "déjà en cours" in client.get(url).content.decode()
    assert client.post(url).json() == {"success": False}
    delay.assert_called_once()
