# pylint: disable=E0401
"""
FR : Module du mois de démarrage de la reprise des factures Pennylane
EN : Pennylane invoices start month module

Commentaire:

created at: 2026-12-24
created by: Paulo ALVES

modified at: 2026-12-24
modified by: Paulo ALVES
"""
from datetime import date

from apps.parameters.models import Parameters

# Ligne de la table des paramètres généraux, le 1er jour du mois est dans char_01
START_MONTH = "PENNYLANE_START_MONTH"


def get_start_month() -> date | None:
    """Premier jour du mois à partir duquel les factures sont reprises, None s'il manque"""
    value = Parameters.objects.filter(name=START_MONTH).values_list("char_01", flat=True).first()

    return date.fromisoformat(value) if value else None
