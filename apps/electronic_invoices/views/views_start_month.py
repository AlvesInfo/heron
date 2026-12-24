"""FR : Module de la vue du mois de démarrage de la reprise des factures Pennylane.

EN : Pennylane invoices start month view module

Commentaire:

created at: 2026-12-24
created by: Paulo ALVES

modified at: 2026-12-24
modified by: Paulo ALVES
"""

from collections.abc import Iterable
from typing import cast

from django import forms
from django.contrib import messages
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils.formats import date_format

from apps.core.bin.change_traces import trace_change
from apps.electronic_invoices.bin.start_month import START_MONTH, get_start_month
from apps.parameters.models import Parameters
from apps.periods.forms import MonthForm


def pennylane_start_month(request):
    """Choix du mois à partir duquel les factures Pennylane sont reprises (changement tracé)."""
    start_month = get_start_month()
    form = MonthForm(request.POST or None)
    # Le mois enregistré peut sortir de la fenêtre M-12/M+12 du formulaire
    periodes = cast(forms.ChoiceField, form.fields["periode"]).choices
    form.initial["periode"] = next(
        (
            value
            for value, _ in cast(Iterable[tuple[str, str]], periodes)
            if start_month and value.startswith(start_month.isoformat())
        ),
        None,
    )

    if request.method == "POST" and form.is_valid():
        first_day, _ = form.cleaned_data["periode"].split("_")
        Parameters.objects.get_or_create(name=START_MONTH)
        changed, message = trace_change(
            request, Parameters, {"name": START_MONTH}, {"char_01": first_day}
        )
        level = 20 if changed else 50
        request.session["level"] = level
        messages.add_message(
            request, level, "Le mois de démarrage a bien été enregistré !" if changed else message
        )
        return redirect(reverse("electronic_invoices:pennylane_start_month"))

    current = date_format(start_month, "F Y") if start_month else "non renseigné"
    context = {
        "titre_table": f"MOIS DE DEMARRAGE DE LA REPRISE PENNYLANE : {current}",
        "titre_periode": "REPRISE A PARTIR DE",
        "form": form,
    }

    return render(request, "parameters/exchange_month.html", context=context)
