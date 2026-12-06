"""Import générique avec une ligne sans fournisseur : la trace reste nommée et visible."""

import datetime

import pytest
from django.db import connection
from pydantic import ValidationError

from apps.core.validations.pydantic_validators_base import GENERIQUE_OBLIGATOIRES
from apps.data_flux.trace import get_trace
from apps.edi import tasks
from apps.edi.forms.forms_djantic.forms_invoices import get_schema
from apps.edi.models import EdiImport
from apps.edi.sql_files.sql_generic import post_generic_dict
from conftest import patched_attrs


def test_sql_edi_generique_ligne_sans_fournisseur(make_trace):
    """Le nom de la trace liste tous les fournisseurs du fichier, une ligne vide ne le casse pas"""
    trace = make_trace(trace_name="Import Génerique - tiers : ", flow_name="Generique")

    for supplier in ("OPTIQUE DISTRIBUTION", None, "AUTRE FOURNISSEUR"):
        EdiImport.objects.create(
            uuid_identification=trace.uuid_identification,
            flow_name="Generique",
            supplier=supplier,
            invoice_date=datetime.date(2026, 11, 30),
        )

    with connection.cursor() as cursor:
        cursor.execute(
            post_generic_dict["sql_edi_generique"],
            {"uuid_identification": trace.uuid_identification},
        )

    trace.refresh_from_db()
    assert trace.trace_name == "Import Génerique - tiers : AUTRE FOURNISSEUR, OPTIQUE DISTRIBUTION"


def test_launch_suppliers_import_exception_apres_creation_de_la_trace(
    edi_dirs, make_user, monkeypatch
):
    """La fonction d'import lève après avoir créé sa trace : elle est marquée en erreur et visible"""
    file = edi_dirs.processing / "WIDEX" / "facture.csv"
    file.write_text("a;b\n", encoding="utf8")
    backup = edi_dirs.backup / "WIDEX" / "facture.csv"

    def _import(file_path):
        get_trace("Import", file_path.name, "edi", "Widex", "")
        raise ValueError("post-traitement en échec")

    with patched_attrs(monkeypatch, tasks, processing_dict={"WIDEX": _import}):
        tasks.launch_suppliers_import((str(file), str(backup), "WIDEX"), make_user().pk, None)

    trace = tasks.Trace.objects.get(file_name="facture.csv")
    assert trace.errors is True
    assert trace.invoices is True
    assert "veuillez consulter les logs" in trace.comment


LIGNE_VALIDE = {
    "supplier": "OPTIQUE DISTRIBUTION",
    "supplier_ident": "38900400000000",
    "code_maison": "AF0001",
    "invoice_type": "FA",
    "reference_article": "PORT",
    "libelle": "PORT",
    "qty": "0",
}


@pytest.mark.usefixtures("column_definitions_data", "schema_cache_cleared")
@pytest.mark.parametrize("vide", [None, "", "  ", "None"])
@pytest.mark.parametrize(("champ", "label"), GENERIQUE_OBLIGATOIRES.items())
def test_schema_generique_colonne_obligatoire_vide(db, vide, champ, label):  # pylint: disable=W0613
    """Une colonne obligatoire vide fait refuser la ligne, avec un message explicite"""
    with pytest.raises(ValidationError) as error:
        get_schema("GeneriqueSchema")(**{**LIGNE_VALIDE, champ: vide})

    errors = {err["loc"][0]: err["msg"] for err in error.value.errors()}
    assert errors[champ] == f"Value error, {label} est obligatoire"
    assert not (set(GENERIQUE_OBLIGATOIRES) - {champ}) & set(errors)


@pytest.mark.usefixtures("column_definitions_data", "schema_cache_cleared")
def test_schema_generique_colonnes_obligatoires_absentes(db):  # pylint: disable=W0613
    """Colonnes obligatoires absentes de la ligne : toutes signalées"""
    with pytest.raises(ValidationError) as error:
        get_schema("GeneriqueSchema")()

    assert set(GENERIQUE_OBLIGATOIRES) <= {err["loc"][0] for err in error.value.errors()}


@pytest.mark.usefixtures("column_definitions_data", "schema_cache_cleared")
def test_schema_generique_colonnes_obligatoires_gardent_leurs_contraintes(db):  # pylint: disable=W0613
    """Les colonnes obligatoires conservent la longueur maximale du modèle (troncature)"""
    fields = get_schema("GeneriqueSchema").model_fields

    assert all(fields[name].metadata for name in GENERIQUE_OBLIGATOIRES if name != "qty")
