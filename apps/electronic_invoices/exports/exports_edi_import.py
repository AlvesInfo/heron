"""FR : Module de reversement des factures électroniques dans les imports EDI.

EN : Electronic invoices to EDI imports module

Commentaire:

created at: 2026-12-24
created by: Paulo ALVES

modified at: 2026-12-24
modified by: Paulo ALVES
"""

from datetime import timedelta

from django.db import connection, transaction
from django.utils import timezone
from django.utils.html import escape
from django_celery_results.models import TaskResult

from apps.book.models import Society
from apps.data_flux.trace import get_trace
from apps.edi.bin.duplicates_check import check_invoice_exists
from apps.edi.bin.edi_post_processing_pool import SQL_QTY, post_general, post_processing_all
from apps.edi.bin.exclusions import set_exclusions
from apps.edi.models import EdiImport, EdiImportControl
from apps.electronic_invoices.bin.edi_import_rows import FLOW_NAME, get_edi_rows
from apps.electronic_invoices.exceptions import ElectronicInvoiceError
from apps.electronic_invoices.models import ElectronicInvoice
from apps.parameters.bin.core import get_action, have_send_email_without_finalize
from apps.parameters.models import ActionInProgress
from heron.loggers import LOGGER_EDI

EDI_ACTION = "import_edi_invoices"
EXPORT_ACTION = "pennylane_to_edi"
# Tâches Celery qui lancent le reversement
EXPORT_TASKS = ("pennylane_import", "pennylane_to_edi")
RETRY_TEXT = "Les factures restent en attente et peuvent être relancées"


def get_suppliers() -> dict:
    """Tiers X3 par identifiant centrale."""
    return {
        identifier: third_party_num
        for third_party_num, identifiers in Society.objects.exclude(
            centers_suppliers_indentifier=None
        ).values_list("third_party_num", "centers_suppliers_indentifier")
        for identifier in (identifiers or "").split("|")
        if identifier
    }


def get_supplier_ident(invoice, suppliers: dict) -> str:
    """N° de TVA, SIREN ou SIRET du vendeur, celui qui est dans une fiche tiers.

    Tiers inconnu : le premier, qui sera ajouté à la fiche choisie dans l'écran des factures
    sans tiers X3, comme pour les imports EDI.
    """
    identifiers = [
        "".join(value.split())
        for value in (
            invoice.seller_vat_number,
            invoice.seller_legal_id,
            *(item.identifier for item in invoice.seller_identifiers.all()),
        )
        if value and len(value) <= 20
    ]

    # Sans identifiant, le choix du tiers s'appliquerait à tous les vendeurs dans ce cas
    if not identifiers:
        raise ElectronicInvoiceError("aucun identifiant du fournisseur dans la facture")

    return next((item for item in identifiers if item in suppliers), identifiers[0])


def get_statements() -> tuple[dict, dict]:
    """Regroupements par fournisseur et par mois de l'écran 2.1, pour les factures déjà reversées.

    :return: nom du fournisseur par identifiant, relevé saisi par (tiers, nom, mois)
    """
    names: dict = {}
    controls: dict = {}

    for supplier_ident, supplier, third_party_num, month, control in (
        EdiImport.objects.filter(flow_name=FLOW_NAME)
        .order_by("supplier_ident", "supplier")
        .values_list(
            "supplier_ident", "supplier", "third_party_num", "invoice_month", "uuid_control"
        )
        .distinct()
    ):
        names.setdefault(supplier_ident, supplier)

        if control:
            controls[(third_party_num, supplier, month)] = control

    return names, controls


def get_invoices_to_export():
    """Factures à reverser : ni déjà reversées, ni en erreur, ni invalidées."""
    return ElectronicInvoice.objects.filter(
        export=False, error=False, invalid=False, xml__isnull=False
    )


def insert_invoices(trace) -> int:  # noqa: C901, PLR0915 (même découpage que sur main)
    """Insère les factures à reverser, et note le motif sur celles qui ne peuvent pas l'être.

    Celles-ci passent en erreur et ne sont plus reversées.
    :return: nombre de factures reversées
    """
    suppliers = get_suppliers()
    names, controls = get_statements()
    to_check = set()
    exported, errors, done, numbers = [], [], set(), set()
    unknown = postponed = 0
    invoices = (
        get_invoices_to_export()
        .defer("xml")
        .order_by("pennylane_id")
        .prefetch_related("lines__allowances", "allowances", "seller_identifiers")
    )

    for invoice in invoices:
        try:
            supplier_ident = get_supplier_ident(invoice, suppliers)
            third_party_num = suppliers.get(supplier_ident)
            key = (third_party_num, invoice.invoice_number, invoice.invoice_year)
            rows = get_edi_rows(invoice, supplier_ident, trace.uuid_identification)

            # Le contrôle des imports EDI garderait la dernière arrivée et supprimerait l'autre
            if third_party_num and (
                key in done
                or check_invoice_exists(
                    third_party_num, invoice.invoice_number, invoice.invoice_year
                )
            ):
                raise ElectronicInvoiceError(  # noqa: TRY301 (motif noté sur la facture)
                    f"déjà présente dans Heron pour le tiers {third_party_num}"
                )

            # Tiers pas encore choisi : même contrôle, sur l'identifiant du fournisseur
            if (
                not third_party_num
                and EdiImport.objects.filter(
                    supplier_ident=supplier_ident,
                    invoice_number=invoice.invoice_number,
                    invoice_year=invoice.invoice_year,
                ).exists()
            ):
                raise ElectronicInvoiceError(  # noqa: TRY301 (motif noté sur la facture)
                    f"déjà présente dans les imports EDI pour le fournisseur {supplier_ident}"
                )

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

        # Même nom et même relevé que les autres factures du fournisseur pour ce mois, sinon
        # l'écran 2.1 les sépare
        supplier = names.setdefault(supplier_ident, rows[0].supplier)
        control = controls.get((third_party_num, supplier, invoice.invoice_date.replace(day=1)))

        if control:
            to_check.add(control)

        for row in rows:
            row.supplier = supplier
            row.uuid_control_id = control

        if not third_party_num:
            for row in rows:
                # Vide et non null, sinon l'écart de centimes de TVA n'est pas réparti
                row.third_party_num = ""

        EdiImport.objects.bulk_create(rows)
        done.add(key)
        numbers.add(invoice.invoice_number)
        exported.append(invoice.pk)
        unknown += not third_party_num

    ElectronicInvoice.objects.filter(pk__in=exported).update(export=True)
    # Le total intégré a changé : le relevé est à pointer de nouveau
    EdiImportControl.objects.filter(uuid_identification__in=to_check).update(valid=False)
    # Avant les post-traitements : ils complètent eux-mêmes la trace en base
    summary = (
        f"{len(exported)} facture(s) reversée(s) dans les imports EDI, "
        f"{len(errors)} non reversée(s)"
    )

    if unknown:
        summary += f", {unknown} sans tiers X3 à compléter"

    if postponed:
        summary += f", {postponed} reportée(s) au prochain lancement (n° déjà dans ce lot)"

    if to_check:
        summary += f", {len(to_check)} relevé(s) à pointer de nouveau"

    trace.comment = "<br>".join([summary, *errors])
    trace.created_numbers_records = len(exported)
    trace.errors_numbers_records = len(errors)
    trace.errors = bool(errors)
    trace.save()

    return len(exported)


def get_postponed_reason() -> str:
    """Motif qui empêche de toucher aux imports EDI pour le moment, vide s'il n'y en a pas."""
    if have_send_email_without_finalize():
        return "la facturation est envoyée par mail mais non finalisée"

    # Mêmes contrôles que have_action_in_progress, sans compter le reversement lui-même
    if (
        ActionInProgress.objects.filter(in_progress=True).exclude(action=EXPORT_ACTION).exists()
        or TaskResult.objects.filter(
            status="STARTED", date_created__gt=timezone.now() - timedelta(hours=2)
        )
        .exclude(task_name__in=EXPORT_TASKS)
        .exists()
    ):
        return "un import EDI ou une facturation est en cours"

    return ""


def is_export_running() -> bool:
    """Indique si un reversement est en cours : sa ligne est alors verrouillée en base.

    Un arrêt brutal libère la ligne mais laisse in_progress à True, il est remis à False ici.
    """
    get_action(action=EXPORT_ACTION)

    with transaction.atomic():
        action = (
            ActionInProgress.objects.select_for_update(skip_locked=True)
            .filter(action=EXPORT_ACTION)
            .first()
        )

        if action and action.in_progress:
            ActionInProgress.objects.filter(pk=action.pk).update(in_progress=False)

    return action is None


def export_to_edi_import(user) -> str:
    """Reverse les factures dans les imports EDI, puis lance les post-traitements EDI.

    Tout est annulé en cas d'erreur ou d'arrêt : les factures sont reprises au lancement suivant.
    :return: bilan, vide s'il n'y a rien à faire
    :raises ElectronicInvoiceError: reversement reporté ou interrompu
    """
    if not get_invoices_to_export().exists():
        return ""

    if is_export_running():
        raise ElectronicInvoiceError("Reversement EDI déjà en cours")

    get_action(action=EDI_ACTION)
    # Enregistrée avant de commencer : un arrêt brutal de Celery laisse cette trace en erreur
    trace = get_trace(
        "Reversement Pennylane dans les imports EDI",
        "electronic_invoices",
        "electronic_invoices",
        FLOW_NAME,
        f"Reversement EDI non terminé : il est en cours ou a été arrêté. {RETRY_TEXT}",
    )
    trace.created_by = user
    trace.invoices = True
    trace.errors = True
    trace.save()
    # Visible des autres modules pendant tout le reversement
    action = ActionInProgress.objects.filter(action=EXPORT_ACTION)
    action.update(in_progress=True)
    reason = ""

    try:
        with transaction.atomic():
            # Un import EDI lancé entre-temps attend la fin de la transaction
            list(
                ActionInProgress.objects.select_for_update()
                .filter(action__in=(EDI_ACTION, EXPORT_ACTION))
                .order_by("action")
            )
            reason = get_postponed_reason()

            if not reason and insert_invoices(trace):
                params = {"uuid_identification": trace.uuid_identification}

                with connection.cursor() as cursor:
                    # Sans statistiques sur ces nouvelles lignes, Postgresql peut mal les traiter
                    cursor.execute('analyze "edi_ediimport"')
                    cursor.execute(SQL_QTY, params)
                    post_general(trace.uuid_identification, cursor)

                # Null comme pour les imports EDI : aucun article n'est créé sans tiers
                EdiImport.objects.filter(**params, third_party_num="").update(third_party_num=None)

                post_processing_all()
                set_exclusions()

    except Exception as error:
        LOGGER_EDI.exception("Pennylane : reversement EDI interrompu")
        trace.refresh_from_db()
        trace.comment = (
            f"Reversement EDI interrompu par une erreur, consulter les logs. {RETRY_TEXT}"
        )
        trace.save()
        raise ElectronicInvoiceError(trace.comment) from error

    finally:
        action.update(in_progress=False)

    if reason:
        trace.comment = f"Reversement EDI reporté : {reason}. {RETRY_TEXT}"
        trace.save()
        raise ElectronicInvoiceError(trace.comment)

    trace.time_to_process = (timezone.now() - trace.created_at).total_seconds()
    trace.save(update_fields=["time_to_process"])

    return trace.comment.split("<br>", maxsplit=1)[0]
