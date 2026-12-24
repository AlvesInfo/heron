"""FR : Module des tâches Celery des factures électroniques.

EN : Electronic invoices Celery tasks module

Commentaire:

created at: 2026-12-23
created by: Paulo ALVES

modified at: 2026-12-23
modified by: Paulo ALVES
"""

import time

from celery import shared_task

from apps.core.bin.clean_celery import clean_memory
from apps.core.models import SSEProgress
from apps.electronic_invoices.exceptions import ElectronicInvoiceError
from apps.electronic_invoices.exports.exports_edi_import import export_to_edi_import
from apps.electronic_invoices.imports.imports_pennylane_pool import import_pennylane_invoices
from apps.users.models import User
from heron.loggers import LOGGER_EDI


@shared_task(name="pennylane_import")
@clean_memory
def launch_pennylane_import(user_pk, job_id):
    """Récupération des factures électroniques fournisseurs depuis Pennylane."""
    start = time.time()
    # En warning, comme les tâches EDI : Celery et edi_logfile n'écrivent rien en dessous
    LOGGER_EDI.warning("TASK STARTED: flow='PENNYLANE' job_id=%r", job_id)
    progress = SSEProgress.objects.get(job_id=job_id)

    try:
        user = User.objects.get(pk=user_pk)
        summary = import_pennylane_invoices(user, progress)
        progress.update_progress(message="Import dans EDI en cours, patientez ...")

        try:
            exported = export_to_edi_import(user)
        except ElectronicInvoiceError as error:
            exported = str(error)

        summary = f"{summary}. {exported}" if exported else summary
    except Exception:
        LOGGER_EDI.exception("Pennylane : récupération interrompue")
        progress.mark_as_failed(
            "La récupération a été interrompue, consulter les logs. "
            "Les factures déjà récupérées sont conservées."
        )
        return {"Pennylane": "Erreur"}

    progress.completion_message = summary
    progress.mark_as_completed()
    LOGGER_EDI.warning(
        "Pennylane : récupération terminée en %.1f s. %s", time.time() - start, summary
    )

    return {"Pennylane": summary}


@shared_task(name="pennylane_to_edi")
@clean_memory
def launch_pennylane_to_edi(user_pk, job_id):
    """Reversement dans les imports EDI des factures Pennylane en attente."""
    LOGGER_EDI.warning("TASK STARTED: flow='PENNYLANE VERS EDI' job_id=%r", job_id)
    progress = SSEProgress.objects.get(job_id=job_id)

    try:
        summary = export_to_edi_import(User.objects.get(pk=user_pk))
    except Exception as error:  # noqa: BLE001 (la trace est déjà dans les logs)
        LOGGER_EDI.warning("Pennylane vers EDI : %r", error)
        progress.mark_as_failed(
            str(error)
            if isinstance(error, ElectronicInvoiceError)
            else "Le reversement a été interrompu, consulter les logs."
        )
        return {"Pennylane vers EDI": "Erreur"}

    progress.completion_message = summary or "Aucune facture en attente"
    progress.update_progress(processed=progress.total_items)
    progress.mark_as_completed()
    LOGGER_EDI.warning("Pennylane vers EDI : %s", progress.completion_message)

    return {"Pennylane vers EDI": progress.completion_message}
