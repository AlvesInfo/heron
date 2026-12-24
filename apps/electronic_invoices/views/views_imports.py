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

from django.http import JsonResponse
from django.views.decorators.http import require_POST

from apps.core.models import SSEProgress
from apps.electronic_invoices.bin.import_state import TASK_TYPE, get_import_state
from apps.electronic_invoices.tasks import launch_pennylane_import


@require_POST
def import_pennylane(request):
    """Lance la récupération des factures Pennylane, depuis l'écran des imports EDI"""
    state = get_import_state()

    if state["in_progress"] or state["token_missing"] or not state["start_month"]:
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
