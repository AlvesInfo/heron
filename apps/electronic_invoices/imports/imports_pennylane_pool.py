# pylint: disable=E0401,W0703
"""
FR : Module d'import des factures électroniques fournisseurs depuis Pennylane
EN : Import module for suppliers electronic invoices from Pennylane

Commentaire:

created at: 2026-12-23
created by: Paulo ALVES

modified at: 2026-12-24
modified by: Paulo ALVES
"""
from datetime import timedelta

from django.db.models import Max
from django.utils import timezone
from django.utils.html import escape

from heron.loggers import LOGGER_EDI
from apps.data_flux.trace import get_trace
from apps.electronic_invoices.bin.api_pennylane import get, get_file_url, get_pages, get_session
from apps.electronic_invoices.bin.make_insertion_electronic_invoices import import_file
from apps.electronic_invoices.exceptions import ElectronicInvoiceError
from apps.electronic_invoices.models import ElectronicInvoice

# Une facture en erreur n'est pas en base : cette marge permet de la retenter à chaque lancement
RETRY_DAYS = 60


def get_last_id() -> int | None:
    """
    Id Pennylane à partir duquel relire la liste, None pour tout relire.
    Les id suivent l'ordre de création dans Pennylane.
    """
    limit = timezone.now() - timedelta(days=RETRY_DAYS)

    return ElectronicInvoice.objects.filter(created_at__lt=limit).aggregate(
        last_id=Max("pennylane_id")
    )["last_id"]


def import_pennylane_invoices(user, progress) -> str:
    """
    Récupère les factures électroniques de Pennylane qui ne sont pas encore en base
    :param user: utilisateur qui a lancé la récupération
    :param progress: SSEProgress à mettre à jour
    :return: bilan
    """
    session = get_session()
    created, duplicates, errors, not_electronic = 0, [], [], 0

    for items in get_pages(session, get_last_id()):
        known = set(
            ElectronicInvoice.objects.filter(
                pennylane_id__in=[item["id"] for item in items]
            ).values_list("pennylane_id", flat=True)
        )
        news = [item for item in items if item["id"] not in known]
        electronics = [item for item in news if get_file_url(item)]
        not_electronic += len(news) - len(electronics)
        progress.total_items += len(electronics)

        for item in electronics:
            # Échappé : la jauge et les traces affichent ce libellé en HTML
            name = escape(f"{item['invoice_number']} (Pennylane {item['id']})")
            failed, message = 0, f"{name} récupérée"

            try:
                if import_file(item["id"], get(session, get_file_url(item)).content):
                    created += 1
                else:
                    duplicates.append(name)
                    message = f"{name} déjà en base"

            except Exception as error:
                LOGGER_EDI.exception("Pennylane : erreur sur la facture %s", item["id"])
                reason = (
                    escape(error)
                    if isinstance(error, ElectronicInvoiceError)
                    else "erreur technique, consulter les logs"
                )
                failed, message = 1, f"{name} : {reason}"
                errors.append(message)

            progress.update_progress(
                processed=1, failed=failed, message=message[:500], item_name=name
            )

    summary = (
        f"{created} facture(s) récupérée(s), {len(duplicates)} doublon(s) ignoré(s), "
        f"{len(errors)} erreur(s), {not_electronic} facture(s) non électronique(s) ignorée(s)"
    )
    trace = get_trace(
        "Import factures électroniques Pennylane",
        "API Pennylane",
        "electronic_invoices",
        "Pennylane",
        "<br>".join(
            [summary, *(f"Doublon : {name}" for name in duplicates), *errors]
        ),
    )
    trace.created_by = user
    trace.created_numbers_records = created
    trace.errors_numbers_records = len(errors)
    trace.errors = bool(errors)
    trace.save()

    return summary
