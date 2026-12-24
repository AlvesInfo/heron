# pylint: disable=E0401
"""
FR : Module de vérification des doublons de factures électroniques
EN : Electronic invoices duplicates check module

Commentaire:

created at: 2026-12-23
created by: Paulo ALVES

modified at: 2026-12-24
modified by: Paulo ALVES
"""
from apps.electronic_invoices.models import ElectronicInvoice


def check_invoice_exists(header: dict) -> bool:
    """
    Vérifie si la facture est déjà en base, quel que soit son id Pennylane
    :param header: valeurs de l'entête de la facture
    :return: True/False
    """
    return ElectronicInvoice.objects.filter(
        seller_ident=header["seller_ident"],
        invoice_number=header["invoice_number"],
        invoice_year=header["invoice_year"],
        invoice_type=header["invoice_type"],
    ).exists()
