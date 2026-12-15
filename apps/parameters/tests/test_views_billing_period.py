"""Tests de l'écran de changement de la période de facturation en cours et de son affichage"""

import datetime

import pendulum
import pytest
from django.urls import reverse

from apps.core.models import ChangesTrace

pytestmark = pytest.mark.django_db

URL = "parameters:billing_period_update"


def test_sans_periode_en_cours(logged_client):
    response = logged_client.get(reverse(URL))

    assert response.url == reverse("home")
    assert logged_client.session["level"] == 50


def test_get_affiche_la_periode_dans_le_menu_et_le_formulaire(logged_client, make_edi_validation):
    month = pendulum.now().start_of("month").date()
    make_edi_validation(billing_period=datetime.date(2020, 1, 1), final=True)
    make_edi_validation(billing_period=month)
    response = logged_client.get(reverse(URL))

    assert response.context["billing_period"] == month
    assert response.context["form"].initial["periode"].startswith(month.isoformat())
    assert "Période de facturation en cours" in response.content.decode()


def test_post_change_la_periode_et_trace(logged_client, make_edi_validation):
    month = pendulum.now().start_of("month")
    validation = make_edi_validation(billing_period=month.date())
    new = month.add(months=1)
    value = f"{new.date().isoformat()}_{new.end_of('month').date().isoformat()}"
    response = logged_client.post(reverse(URL), {"periode": value})

    assert response.url == reverse(URL)
    validation.refresh_from_db()
    assert validation.billing_period == new.date()
    assert validation.modified_by == logged_client.user
    trace = ChangesTrace.objects.get(db_table="edi_edivalidation")
    assert trace.action_by == logged_client.user
    assert trace.difference["avant"]["billing_period"] == month.date().isoformat()
    assert trace.difference["après"]["billing_period"] == new.date().isoformat()
    assert logged_client.session["level"] == 20


def test_post_meme_periode_ne_trace_rien(logged_client, make_edi_validation):
    month = pendulum.now().start_of("month")
    make_edi_validation(billing_period=month.date())
    value = f"{month.date().isoformat()}_{month.end_of('month').date().isoformat()}"
    logged_client.post(reverse(URL), {"periode": value})

    assert not ChangesTrace.objects.exists()
    assert logged_client.session["level"] == 50
