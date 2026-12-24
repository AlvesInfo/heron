# pylint: disable=E0401
"""
FR : Module d'insertion en base des factures électroniques
EN : Electronic invoices database insertion module

Commentaire:

created at: 2026-12-23
created by: Paulo ALVES

modified at: 2026-12-24
modified by: Paulo ALVES
"""
import shutil

from django.conf import settings
from django.db import transaction

from heron.utils.directories import safe_write_bytes, ensure_directory
from apps.electronic_invoices.bin.duplicates_check import check_invoice_exists
from apps.electronic_invoices.bin.read_electronic_invoices import parse_invoice
from apps.electronic_invoices.models import ElectronicInvoice, ElectronicInvoiceLine


def import_file(pennylane_id: int, content: bytes) -> bool:
    """
    Dépose le fichier dans le répertoire de traitement, l'insère en base puis l'archive.
    En cas d'erreur, le fichier reste dans le répertoire de traitement.
    :return: False si la facture est déjà en base sous un autre id Pennylane
    """
    suffix = "pdf" if b"%PDF-" in content[:1024] else "xml"
    file = settings.PENNYLANE_DIR / f"{pennylane_id}.{suffix}"
    safe_write_bytes(file, content)
    header, groups, lines = parse_invoice(content)

    # shortcut: un doublon n'est pas enregistré, il est donc retéléchargé à chaque lancement,
    # l'enregistrer s'ils deviennent nombreux
    if check_invoice_exists(header):
        file.unlink()
        return False

    with transaction.atomic():
        invoice = ElectronicInvoice.objects.create(
            pennylane_id=pennylane_id, file_name=file.name, **header
        )
        for model, rows in groups.items():
            model.objects.bulk_create(model(invoice=invoice, **row) for row in rows)

        for values, line_groups in lines:
            line = ElectronicInvoiceLine.objects.create(invoice=invoice, **values)

            for model, rows in line_groups.items():
                model.objects.bulk_create(model(line=line, **row) for row in rows)

        shutil.move(file, ensure_directory(settings.BACKUP_PENNYLANE) / file.name)

    return True
