# pylint: disable=E0401,E1101
"""
FR : Module des vues des factures électroniques en attente de reversement EDI
EN : Electronic invoices waiting for EDI export views module

Commentaire:

created at: 2026-12-24
created by: Paulo ALVES

modified at: 2026-12-24
modified by: Paulo ALVES
"""
import uuid

from django.http import JsonResponse
from django.shortcuts import render

from apps.core.models import SSEProgress
from apps.electronic_invoices.exports.exports_edi_import import (
    EXPORT_TASKS,
    get_invoices_to_export,
    get_postponed_reason,
    is_export_running,
)
from apps.electronic_invoices.tasks import launch_pennylane_to_edi
from apps.parameters.bin.core import set_message

PENDING_TEMPLATE = "electronic_invoices/pennylane_pending_list.html"


def pennylane_pending_list(request):
    """Factures Pennylane pas encore reversées, et bouton pour les reverser"""
    running = is_export_running()
    reason = "" if running else get_postponed_reason()
    invoices = get_invoices_to_export().defer("xml").order_by("-created_at", "-pennylane_id")

    if request.method == "POST":
        if running or reason or not invoices.exists():
            return JsonResponse({"success": False})

        progress = SSEProgress.objects.create(
            job_id=str(uuid.uuid4()),
            user=request.user,
            total_items=invoices.count(),
            task_type="pennylane_to_edi",
            custom_title="Import des factures Pennylane dans EDI",
            metadata={"success": [], "failed": []},
        )
        progress.mark_as_started()
        launch_pennylane_to_edi.delay(request.user.pk, progress.job_id)

        return JsonResponse({"success": True, "job_id": progress.job_id})

    if reason:
        set_message(request, 50, f"Import impossible pour le moment : {reason}")

    # Reversement déjà lancé, d'ici ou après une récupération : on reprend sa jauge
    progress = (
        SSEProgress.objects.filter(task_type__in=EXPORT_TASKS, status="in_progress")
        .order_by("-started_at")
        .first()
        if running
        else None
    )
    context = {
        "titre_table": "FACTURES PENNYLANE EN ATTENTE D'IMPORT EDI",
        "datatable_ordering": '"order": [],',
        "invoices": invoices,
        "can_launch": not running and not reason,
        "en_cours": running,
        "job_id": progress.job_id if progress else "",
    }

    return render(request, PENDING_TEMPLATE, context=context)
