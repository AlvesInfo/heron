# pylint: disable=E0401,E1101,R0901
"""
FR : Module des vues des factures électroniques en erreur
EN : Electronic invoices in error views module

Commentaire:

created at: 2026-12-24
created by: Paulo ALVES

modified at: 2026-12-24
modified by: Paulo ALVES
"""
from django.db import transaction
from django.http import JsonResponse
from django.utils import timezone
from django.views.decorators.http import require_POST
from django.views.generic import ListView

from apps.core.models import ChangesTrace
from apps.electronic_invoices.models import ElectronicInvoice


class PennylaneErrorsList(ListView):
    """Factures Pennylane en erreur, qui n'ont pas été invalidées"""

    queryset = (
        ElectronicInvoice.objects.filter(error=True, invalid=False)
        .defer("xml")
        .order_by("-created_at", "-pennylane_id")
    )
    context_object_name = "invoices"
    template_name = "electronic_invoices/pennylane_errors_list.html"
    extra_context = {
        "titre_table": "FACTURES PENNYLANE EN ERREUR",
        "datatable_ordering": '"order": [],',
    }


@require_POST
@transaction.atomic
def pennylane_error_invalid(request, pk):
    """Invalide une facture en erreur : elle n'est plus affichée, ni retentée si illisible"""
    updated = ElectronicInvoice.objects.filter(pk=pk, error=True, invalid=False).update(
        invalid=True, modified_at=timezone.now()
    )

    if updated:
        before, after = {"id": pk, "invalid": False}, {"id": pk, "invalid": True}
        ChangesTrace.objects.create(
            action_type=ChangesTrace.UPDATE,
            function_name="pennylane_error_invalid",
            action_by=request.user,
            before=before,
            after=after,
            difference={"avant": {"invalid": False}, "après": {"invalid": True}},
            model_name=ElectronicInvoice._meta.model_name,
            model=ElectronicInvoice._meta.model,
            db_table=ElectronicInvoice._meta.db_table,
        )

    return JsonResponse({"success": bool(updated)})
