# pylint: disable=E0401
"""
FR : Module des vues des factures électroniques
EN : Electronic invoices views module

Commentaire:

created at: 2026-12-23
created by: Paulo ALVES

modified at: 2026-12-23
modified by: Paulo ALVES
"""
import uuid
from datetime import timedelta

from django.conf import settings
from django.http import JsonResponse
from django.shortcuts import render
from django.utils import timezone

from apps.core.models import SSEProgress
from apps.electronic_invoices.bin.start_month import get_start_month
from apps.electronic_invoices.tasks import launch_pennylane_import

IMPORT_TEMPLATE = "electronic_invoices/pennylane_import.html"
TASK_TYPE = "pennylane_import"


def import_pennylane(request):
    """Bouton de récupération des factures électroniques Pennylane"""
    # Au-delà de 2 h, la tâche a été coupée par le time-limit de Celery
    in_progress = SSEProgress.objects.filter(
        task_type=TASK_TYPE,
        status="in_progress",
        started_at__gte=timezone.now() - timedelta(hours=2),
    ).exists()
    start_month = get_start_month()

    if request.method == "POST":
        if in_progress or not settings.PENNYLANE_API_TOKEN or not start_month:
            return JsonResponse({"success": False})

        progress = SSEProgress.objects.create(
            job_id=str(uuid.uuid4()),
            user=request.user,
            task_type=TASK_TYPE,
            custom_title="Récupération des factures Pennylane",
            metadata={"success": [], "failed": []},
        )
        progress.mark_as_started()
        launch_pennylane_import.delay(request.user.pk, progress.job_id)

        return JsonResponse({"success": True, "job_id": progress.job_id})

    context = {
        "margin_table": 50,
        "titre_table": "Récupération des factures électroniques Pennylane",
        "in_progress": in_progress,
        "token_missing": not settings.PENNYLANE_API_TOKEN,
        "start_month": start_month,
    }

    return render(request, IMPORT_TEMPLATE, context=context)
