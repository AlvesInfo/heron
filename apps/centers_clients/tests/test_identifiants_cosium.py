"""Tests du verrou sur les identifiants Cosium des cct (tiers COSI001)"""

from datetime import date
from uuid import uuid4

import pytest
from django.contrib.auth import get_user_model
from django.db import models
from django.urls import reverse

from apps.accountancy.models import CctSage
from apps.book.models import Society, SupplierCct
from apps.centers_clients.bin.gestion_cct import update_supplier_cct_reference_cosium
from apps.centers_clients.forms import MaisonForm
from apps.centers_clients.models import Maison


def make(model, **values):
    """Crée un objet en remplissant ses champs obligatoires, clés étrangères comprises"""
    for field in model._meta.fields:
        if field.is_relation and field.has_default() and field.name not in values:
            target = {field.target_field.name: field.get_default()}

            if not field.related_model.objects.filter(**target).exists():
                make(field.related_model, **target)

        if field.name in values or field.null or field.has_default() or field.primary_key:
            continue

        if field.is_relation:
            related = field.related_model
            values[field.name] = related.objects.first() or make(related)
        elif isinstance(field, models.DateTimeField):
            continue
        elif isinstance(field, models.DateField):
            values[field.name] = date(2020, 1, 1)
        elif isinstance(field, models.CharField):
            values[field.name] = "FRA"[: field.max_length]
        elif isinstance(field, (models.IntegerField, models.DecimalField)):
            values[field.name] = 1
        elif isinstance(field, models.UUIDField):
            values[field.name] = uuid4()

    return model.objects.create(**values)


@pytest.fixture
def shops(db):
    """AF0574 (Neuilly) détient 574, DO0574 (Paris Cadet) a 574 en référence Cosium"""
    cosium = make(Society, third_party_num="COSI001", name="Cosium")
    rows = {}

    for code, reference, identifiers in (
        ("AF0574", "NEUILLY", "AF0574|NEUILLY|574|"),
        ("DO0574", "574", "DO0574|"),
        ("AF0600", "600", "AF0600|"),
        ("AF0601", "601", None),
    ):
        cct = make(CctSage, cct=code, name=code)
        maison = make(Maison, cct=cct, reference_cosium=reference)
        row = SupplierCct.objects.create(
            third_party_num=cosium, cct_uuid_identification=cct, cct_identifier=identifiers
        )
        rows[code] = (maison, row)

    return rows


def test_reference_used_elsewhere_is_not_added(shops):
    """574 reste au seul AF0574, sans abîmer AF0574, et les autres références sont ajoutées"""
    update_supplier_cct_reference_cosium()
    update_supplier_cct_reference_cosium()

    assert {
        code: SupplierCct.objects.get(pk=row.pk).cct_identifier for code, (_, row) in shops.items()
    } == {
        "AF0574": "AF0574|NEUILLY|574|",
        "DO0574": "DO0574|",
        "AF0600": "AF0600|600|",
        "AF0601": "601|",
    }


@pytest.mark.parametrize(
    ("code", "reference", "refused"),
    [
        ("AF0600", "574", True),
        ("AF0600", "57", False),
        ("AF0574", "574", False),
        # Référence inchangée : les autres champs du client restent modifiables
        ("DO0574", "574", False),
    ],
)
def test_form_refuses_reference_of_another_cct(shops, code, reference, refused):
    """Le formulaire nomme la référence et le cct qui l'utilise déjà"""
    maison = shops[code][0]
    # L'unicité entre les clients (Maison.clean) a son propre message
    Maison.objects.filter(reference_cosium="574").exclude(pk=maison.pk).update(
        reference_cosium=None
    )
    form = MaisonForm({"cct": code, "reference_cosium": reference}, instance=maison)
    errors = " ".join(form.errors.get("reference_cosium", []))

    assert ("574 est déjà utilisée dans les identifiants du cct AF0574" in errors) is refused
    assert bool(errors) is refused


def test_error_is_shown_on_creation(shops, client):
    """À la création d'un client, l'erreur s'affiche et rien n'est enregistré"""
    client.force_login(
        get_user_model().objects.create(
            username="saisie", email="saisie@example.com", is_active=True, is_superuser=True
        )
    )
    Maison.objects.filter(cct="DO0574").delete()
    make(Society, third_party_num="CLI001", name="Client", is_client=True)
    count = Maison.objects.count()
    response = client.post(
        reverse("centers_clients:maisons_create", kwargs={"initials": "*"}),
        {"cct": "DO0574", "third_party_num": "CLI001", "reference_cosium": "574"},
    )

    assert response.status_code == 200
    assert "déjà utilisée dans les identifiants du cct AF0574" in response.content.decode()
    assert Maison.objects.count() == count


def test_identifier_screen_refuses_duplicate(shops, client):
    """L'écran des identifiants refuse 574 pour DO0574 en nommant AF0574"""
    client.force_login(
        get_user_model().objects.create(
            username="saisie", email="saisie@example.com", is_active=True, is_superuser=True
        )
    )
    row = shops["DO0574"][1]
    response = client.post(
        reverse("book:change_supplier_cct_unit"),
        {"pk": row.pk, "cct_identifier": "DO0574|574"},
        HTTP_X_REQUESTED_WITH="XMLHttpRequest",
    )
    row.refresh_from_db()

    assert row.cct_identifier == "DO0574|"
    assert "L'identifiant 574 est déjà utilisé dans le cct AF0574" in [
        str(message) for message in response.wsgi_request._messages
    ]
