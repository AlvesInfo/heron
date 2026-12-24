# pylint: disable=E0401,W0703
"""
FR : Module des tâches Celery des factures électroniques
EN : Electronic invoices Celery tasks module

Commentaire:

created at: 2026-12-23
created by: Paulo ALVES

modified at: 2026-12-23
modified by: Paulo ALVES
"""
from celery import shared_task

from heron.loggers import LOGGER_EDI
from apps.core.bin.clean_celery import clean_memory
from apps.core.models import SSEProgress
from apps.electronic_invoices.imports.imports_pennylane_pool import import_pennylane_invoices
from apps.users.models import User


@shared_task(name="pennylane_import")
@clean_memory
def launch_pennylane_import(user_pk, job_id):
    """Récupération des factures électroniques fournisseurs depuis Pennylane"""
    progress = SSEProgress.objects.get(job_id=job_id)

    try:
        summary = import_pennylane_invoices(User.objects.get(pk=user_pk), progress)
    except Exception:
        LOGGER_EDI.exception("Pennylane : récupération interrompue")
        progress.mark_as_failed(
            "La récupération a été interrompue, consulter les logs. "
            "Les factures déjà récupérées sont conservées."
        )
        return {"Pennylane": "Erreur"}

    progress.completion_message = summary
    progress.mark_as_completed()

    return {"Pennylane": summary}
