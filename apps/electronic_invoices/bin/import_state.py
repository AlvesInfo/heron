# pylint: disable=E0401
"""
FR : Module de l'état de la récupération des factures Pennylane
EN : Pennylane invoices import state module

Commentaire:

created at: 2026-12-24
created by: Paulo ALVES

modified at: 2026-12-24
modified by: Paulo ALVES
"""
from datetime import timedelta

from django.conf import settings
from django.utils import timezone

from apps.core.models import SSEProgress
from apps.electronic_invoices.bin.start_month import get_start_month

TASK_TYPE = "pennylane_import"


def get_import_state() -> dict:
    """Ce qui permet ou empêche de lancer la récupération, pour l'écran des imports EDI"""
    return {
        "token_missing": not settings.PENNYLANE_API_TOKEN,
        "start_month": get_start_month(),
        # Au-delà de 2 h, la tâche a été coupée par le time-limit de Celery
        "in_progress": SSEProgress.objects.filter(
            task_type=TASK_TYPE,
            status="in_progress",
            started_at__gte=timezone.now() - timedelta(hours=2),
        ).exists(),
    }
