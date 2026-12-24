from django.urls import path

from apps.electronic_invoices.views import import_pennylane

app_name = "apps.electronic_invoices"

urlpatterns = [
    path("import_pennylane/", import_pennylane, name="import_pennylane"),
]
