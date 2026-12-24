from django.urls import path

from apps.electronic_invoices.views import (
    # IMPORTS
    import_pennylane,
    # FACTURES EN ERREUR
    PennylaneErrorsList,
    pennylane_error_invalid,
    # FACTURES EN ATTENTE
    pennylane_pending_list,
    # MOIS DE DEMARRAGE
    pennylane_start_month,
)

app_name = "apps.electronic_invoices"

urlpatterns = [
    # Récupération des factures, lancée depuis l'écran des imports EDI
    path("import_pennylane/", import_pennylane, name="import_pennylane"),
    # Factures en erreur
    *[
        path(
            "pennylane_errors_list/",
            PennylaneErrorsList.as_view(),
            name="pennylane_errors_list",
        ),
        path(
            "pennylane_error_invalid/<int:pk>/",
            pennylane_error_invalid,
            name="pennylane_error_invalid",
        ),
    ],
    # Factures en attente de reversement dans les imports EDI
    path("pennylane_pending_list/", pennylane_pending_list, name="pennylane_pending_list"),
    # Mois à partir duquel les factures sont reprises
    path("pennylane_start_month/", pennylane_start_month, name="pennylane_start_month"),
]
