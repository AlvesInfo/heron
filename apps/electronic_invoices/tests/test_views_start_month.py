"""Tests de l'écran du mois de démarrage de la reprise Pennylane"""

from datetime import date

from django.urls import reverse
from django.utils import timezone

from apps.core.models import ChangesTrace
from apps.electronic_invoices.bin.import_state import get_import_state
from apps.electronic_invoices.bin.start_month import START_MONTH, get_start_month
from apps.parameters.models import Parameters


def test_start_month_is_required_then_saved(api, client, user):
    """Sans mois, la récupération est refusée ; le mois choisi est enregistré et tracé"""
    Parameters.objects.filter(name=START_MONTH).delete()
    client.force_login(user, backend="django.contrib.auth.backends.ModelBackend")
    launch_url = reverse("electronic_invoices:import_pennylane")
    url = reverse("electronic_invoices:pennylane_start_month")

    assert get_import_state()["start_month"] is None
    assert client.post(launch_url).json() == {"success": False}
    page = client.get(url)
    assert "non renseigné" in page.content.decode()
    # Paramétrage général : dans le menu de tous les utilisateurs
    assert ">Reprise Pennylane</a>" in page.content.decode()

    first_day = timezone.localdate().replace(day=1)
    choices = page.context["form"].fields["periode"].choices
    value = next(value for value, _ in choices if value.startswith(first_day.isoformat()))
    page = client.post(url, {"periode": value}, follow=True).content.decode()

    assert get_start_month() == first_day
    assert "bien été enregistré" in page
    assert f'value="{value}" selected' in page
    assert ChangesTrace.objects.filter(db_table="parameters_parameters").count() == 1
    assert get_import_state()["start_month"] == first_day


def test_wrong_month_is_refused(api, client, user):
    client.force_login(user, backend="django.contrib.auth.backends.ModelBackend")
    client.post(reverse("electronic_invoices:pennylane_start_month"), {"periode": "2020-01-01_x"})

    assert get_start_month() == date(2026, 9, 1)
