# pylint: disable=E0401
"""
Views du Paramètre de la période de facturation en cours
"""

from datetime import date

from django.contrib import messages
from django.db.models import Q
from django.shortcuts import redirect, render, reverse

from apps.core.bin.change_traces import trace_change
from apps.edi.models import EdiValidation
from apps.periods.forms import MonthForm


def billing_period_update(request):
    """
    Vue du changement de la période de facturation en cours (tracé dans core_changestrace)
    :param request: request au sens django
    :return: view
    """
    edi_validation = (
        EdiValidation.objects.filter(Q(final=False) | Q(final__isnull=True))
        .order_by("-id")
        .first()
    )

    if edi_validation is None:
        request.session["level"] = 50
        messages.add_message(request, 50, "Il n'y a pas de période de facturation en cours !")
        return redirect("home")

    period = edi_validation.billing_period
    form = MonthForm(request.POST or None)
    # la période en cours peut sortir de la fenêtre M-12/M+12 du formulaire
    initial = next(
        (value for value, _ in form.fields["periode"].choices if value[:7] == f"{period:%Y-%m}"),
        None,
    )
    form.initial["periode"] = initial

    if request.method == "POST" and form.is_valid():
        dte_d, _ = form.cleaned_data.get("periode").split("_")
        changed, message = trace_change(
            request,
            EdiValidation,
            {"uuid_identification": edi_validation.uuid_identification},
            {"billing_period": date.fromisoformat(dte_d)},
        )
        request.session["level"] = 20 if changed else 50
        messages.add_message(
            request,
            20 if changed else 50,
            "La période de facturation a bien été changée !" if changed else message,
        )
        return redirect(reverse("parameters:billing_period_update"))

    context = {
        "titre_table": "PERIODE DE FACTURATION EN COURS",
        "titre_periode": "PERIODE DE FACTURATION",
        "form": form,
    }

    return render(request, "parameters/exchange_month.html", context=context)
