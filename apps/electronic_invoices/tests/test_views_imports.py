"""Tests de l'import Pennylane dans l'écran des imports EDI"""

from unittest import mock

import pytest
from django.urls import reverse

from apps.electronic_invoices.tasks import launch_pennylane_import
from apps.parameters.models import ActionInProgress

LAUNCH_URL = "electronic_invoices:import_pennylane"
SCREEN_URL = "edi:import_edi_invoices"
BUTTON = 'id="pennylane_import"'


@pytest.fixture
def screen(api, client, user, monkeypatch):
    """Contenu de l'écran des imports EDI, sans fichier EDI ni donnée BBGR à traiter"""
    # Lit la base dès son import, d'où l'import ici
    from apps.edi.views import views_imports

    monkeypatch.setattr(
        views_imports,
        "get_all_import_checks_async",
        mock.AsyncMock(return_value=(False, False, False, False, [], True)),
    )
    # L'import n'est affiché que pour cet utilisateur, comme les écrans Pennylane du menu
    user.email = "paulo@alves.ovh"
    user.save()
    client.force_login(user, backend="django.contrib.auth.backends.ModelBackend")
    return lambda: client.get(reverse(SCREEN_URL)).content.decode()


def test_launch(screen, client, user, settings, monkeypatch):
    url = reverse(LAUNCH_URL)
    delay = mock.Mock()
    monkeypatch.setattr(launch_pennylane_import, "delay", delay)

    settings.PENNYLANE_API_TOKEN = ""
    page = screen()
    assert "PENNYLANE_API_TOKEN" in page
    assert BUTTON not in page
    assert client.post(url).json() == {"success": False}

    settings.PENNYLANE_API_TOKEN = "jeton"
    page = screen()
    # Juste sous les fichiers EDI, et plus dans le menu
    assert page.index("FICHIERS EDI") < page.index(BUTTON) < page.index("BBGR STATMENT")
    assert f'href="{url}"' not in page
    response = client.post(url).json()
    delay.assert_called_once_with(user.pk, response["job_id"])

    # Un deuxième clic ne lance pas une deuxième récupération
    page = screen()
    assert "déjà en cours" in page
    assert BUTTON not in page
    assert client.post(url).json() == {"success": False}
    delay.assert_called_once()


def test_other_action_hides_the_button(screen):
    ActionInProgress.objects.create(action="insertion_invoices", in_progress=True)

    page = screen()

    assert "déjà en cours" in page
    assert BUTTON not in page


def test_hidden_from_other_users(screen, user):
    user.email = "pennylane@example.com"
    user.save()

    page = screen()

    assert "FICHIERS EDI" in page
    assert "FACTURES PENNYLANE" not in page
