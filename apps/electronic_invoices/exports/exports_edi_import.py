# pylint: disable=E0401,W0718
"""
FR : Module de reversement des factures électroniques dans les imports EDI
EN : Electronic invoices to EDI imports module

Commentaire:

created at: 2026-12-24
created by: Paulo ALVES

modified at: 2026-12-24
modified by: Paulo ALVES
"""
from django.db import connection, transaction
from django.utils import timezone
from django.utils.html import escape

from heron.loggers import LOGGER_EDI
from apps.book.models import Society
from apps.data_flux.trace import get_trace
from apps.edi.bin.duplicates_check import check_invoice_exists
from apps.edi.bin.edi_post_processing_pool import SQL_QTY, post_general, post_processing_all
from apps.edi.bin.exclusions import set_exclusions
from apps.edi.models import EdiImport
from apps.electronic_invoices.bin.edi_import_rows import FLOW_NAME, get_edi_rows
from apps.electronic_invoices.exceptions import ElectronicInvoiceError
from apps.electronic_invoices.models import ElectronicInvoice
from apps.parameters.bin.core import get_action, have_send_email_without_finalize
from apps.parameters.models import ActionInProgress

EDI_ACTION = "import_edi_invoices"


def get_suppliers() -> dict:
    """Tiers X3 par identifiant centrale"""
    return {
        identifier: third_party_num
        for third_party_num, identifiers in Society.objects.exclude(
            centers_suppliers_indentifier=None
        ).values_list("third_party_num", "centers_suppliers_indentifier")
        for identifier in identifiers.split("|")
        if identifier
    }


def get_supplier_ident(invoice, suppliers: dict) -> str:
    """N° de TVA, SIREN ou SIRET du vendeur, celui qui est dans une fiche tiers"""
    identifiers = [
        "".join(value.split())
        for value in (
            invoice.seller_vat_number,
            invoice.seller_legal_id,
            *(item.identifier for item in invoice.seller_identifiers.all()),
        )
        if value
    ]

    for identifier in identifiers:
        if identifier in suppliers:
            return identifier

    raise ElectronicInvoiceError(
        "fournisseur inconnu, ajouter dans l'identifiant centrale de sa fiche tiers : "
        f"{identifiers[0] if identifiers else invoice.seller_name}"
    )


def insert_invoices(trace) -> int:
    """
    Insère les factures à reverser, et note le motif sur celles qui ne peuvent pas l'être.
    Celles-ci sont retentées à chaque lancement, tant qu'elles ne sont pas invalidées.
    :return: nombre de factures reversées
    """
    suppliers = get_suppliers()
    exported, errors, done, numbers, postponed = [], [], set(), set(), 0
    invoices = (
        ElectronicInvoice.objects.filter(export=False, invalid=False, xml__isnull=False)
        .defer("xml")
        .order_by("pennylane_id")
        .prefetch_related("lines__allowances", "allowances", "seller_identifiers")
    )

    for invoice in invoices:
        try:
            supplier_ident = get_supplier_ident(invoice, suppliers)
            key = (suppliers[supplier_ident], invoice.invoice_number, invoice.invoice_year)
            rows = get_edi_rows(invoice, supplier_ident, trace.uuid_identification)

            # Le contrôle des imports EDI garderait la dernière arrivée et supprimerait l'autre
            if key in done or check_invoice_exists(*key):
                raise ElectronicInvoiceError(f"déjà présente dans Heron pour le tiers {key[0]}")

        except ElectronicInvoiceError as error:
            invoice.error, invoice.error_text = True, str(error)
            invoice.save(update_fields=["error", "error_text"])
            errors.append(escape(f"{invoice.seller_name} - {invoice.invoice_number} : {error}"))
            continue

        # Le post-traitement EDI cumule les totaux par n° de facture, sans regarder le tiers :
        # deux tiers avec le même n° ne peuvent pas être dans le même lot
        if invoice.invoice_number in numbers:
            postponed += 1
            continue

        EdiImport.objects.bulk_create(rows)
        done.add(key)
        numbers.add(invoice.invoice_number)
        exported.append(invoice.pk)

    ElectronicInvoice.objects.filter(pk__in=exported).update(
        export=True, error=False, error_text=None
    )
    # Avant les post-traitements : ils complètent eux-mêmes la trace en base
    summary = (
        f"{len(exported)} facture(s) reversée(s) dans les imports EDI, "
        f"{len(errors)} non reversée(s)"
    )

    if postponed:
        summary += f", {postponed} reportée(s) au prochain lancement (n° déjà dans ce lot)"

    trace.comment = "<br>".join([summary, *errors])
    trace.created_numbers_records = len(exported)
    trace.errors_numbers_records = len(errors)
    trace.errors = bool(errors)
    trace.save()

    return len(exported)


def export_to_edi_import(user) -> str:
    """
    Reverse les factures dans les imports EDI, puis lance les post-traitements EDI.
    Tout est annulé en cas d'erreur : les factures sont alors reprises au lancement suivant.
    :return: bilan, vide s'il n'y a rien à faire
    """
    if not ElectronicInvoice.objects.filter(
        export=False, invalid=False, xml__isnull=False
    ).exists():
        return ""

    if have_send_email_without_finalize():
        return "Reversement EDI reporté : la facturation est envoyée par mail mais non finalisée"

    get_action(action=EDI_ACTION)
    action = ActionInProgress.objects.filter(action=EDI_ACTION)

    # Même verrou que les imports EDI
    if (
        ActionInProgress.objects.filter(in_progress=True).exists()
        or not action.filter(in_progress=False).update(in_progress=True)
    ):
        return "Reversement EDI reporté : un import EDI ou une facturation est en cours"

    try:
        trace = get_trace(
            "Reversement Pennylane dans les imports EDI",
            "electronic_invoices",
            "electronic_invoices",
            FLOW_NAME,
            "",
        )
        trace.created_by = user
        trace.invoices = True

        try:
            with transaction.atomic():
                if insert_invoices(trace):
                    params = {"uuid_identification": trace.uuid_identification}

                    with connection.cursor() as cursor:
                        cursor.execute(SQL_QTY, params)
                        post_general(trace.uuid_identification, cursor)

                    post_processing_all()
                    set_exclusions()

        except Exception:
            LOGGER_EDI.exception("Pennylane : reversement EDI interrompu")
            trace.comment = "Reversement EDI interrompu, consulter les logs"
            trace.created_numbers_records = 0
            trace.errors = True
            trace.save()
            return trace.comment

        trace.time_to_process = (timezone.now() - trace.created_at).total_seconds()
        trace.save(update_fields=["time_to_process"])

        return trace.comment.split("<br>", maxsplit=1)[0]

    finally:
        action.update(in_progress=False)
