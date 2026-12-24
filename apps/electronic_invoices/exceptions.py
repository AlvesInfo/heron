# pylint: disable=
"""
FR : Module des exceptions des factures électroniques
EN : Electronic invoices exceptions module

Commentaire:

created at: 2026-12-23
created by: Paulo ALVES

modified at: 2026-12-24
modified by: Paulo ALVES
"""


class ElectronicInvoiceError(Exception):
    """Fichier qui n'est pas une facture électronique lisible"""
