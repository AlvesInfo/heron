"""Envoi des factures de vente par e-mail via l'API Gmail."""

import time

from celery import group
from django.db import transaction

from apps.core.functions.functions_postgresql import close_thread_db_connections
from apps.core.models import SSEProgress
from apps.parameters.bin.core import get_action
from apps.parameters.models import ActionInProgress
from heron import celery_app
from heron.loggers import LOGGER_EMAIL


@close_thread_db_connections
def send_invoices_emails_gmail(user: int, job_id: str):
    """Envoi en masse des emails par gmail."""
    result = ""
    info = ""
    progress = None

    # S'assurer que l'objet ActionInProgress existe
    get_action(action="send_mass_mail")

    # 1. Marque l'action comme en cours (transaction courte, commitée immédiatement)
    with transaction.atomic():
        active_action = ActionInProgress.objects.select_for_update().get(action="send_mass_mail")
        active_action.in_progress = True
        active_action.save()

    # 2. Exécution de la tâche Celery EN DEHORS de la transaction
    try:
        progress = SSEProgress.objects.get(job_id=job_id)

        start_all = time.time()

        # On regroupe les tâches celery à lancer
        result = group(
            *[
                celery_app.signature(
                    "celery_send_invoices_emails_gmail",
                    kwargs={
                        "user_pk": str(user),
                        "job_id": job_id,
                    },
                )
            ]
        )().get(3600)
        info = str(result)
        LOGGER_EMAIL.warning("result : %r,\nin %s s", result, time.time() - start_all)

        # Marquer comme terminé, mais avant rafraîchir pour avoir les dernières valeurs
        progress.refresh_from_db()
        progress.mark_as_completed()

    except Exception as error:
        info = f"Erreur : {error!r}"
        LOGGER_EMAIL.exception(
            "Erreur détectée dans "
            "apps.invoices.loops.send_emails_with_gmail.send_invoices_emails_gmail()"
        )
        # Marquer comme échoué
        try:
            if job_id and not progress:
                progress = SSEProgress.objects.get(job_id=job_id)
            if progress:
                progress.mark_as_failed(str(error))
        except Exception:
            LOGGER_EMAIL.exception("Impossible de marquer le SSEProgress comme failed")

    finally:
        # 3. Remet l'action en cours à False (transaction courte, toujours exécutée)
        with transaction.atomic():
            active_action.refresh_from_db()
            active_action.in_progress = False
            active_action.save()

    return "Erreur" in info, info
