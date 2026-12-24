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
        ElectronicInvoice.objects.filter(pennylane_id=pennylane_id, xml=None).delete()
        return False

    with transaction.atomic():
        # Remplace l'enregistrement en erreur d'un lancement précédent
        invoice, _ = ElectronicInvoice.objects.update_or_create(
            pennylane_id=pennylane_id,
            defaults={"file_name": file.name, "error": False, "error_text": None, **header},
        )
        for model, rows in groups.items():
            model.objects.bulk_create(model(invoice=invoice, **row) for row in rows)

        for values, line_groups in lines:
            line = ElectronicInvoiceLine.objects.create(invoice=invoice, **values)

            for model, rows in line_groups.items():
                model.objects.bulk_create(model(line=line, **row) for row in rows)

        shutil.move(file, ensure_directory(settings.BACKUP_PENNYLANE) / file.name)

    return True


def save_error(item: dict, error_text: str):
    """
    Enregistre une facture qui n'a pas pu être lue, pour l'écran des factures en erreur
    :param item: facture de la liste Pennylane
    :param error_text: motif de l'erreur
    """
    number = item["invoice_number"] or ""
    ElectronicInvoice.objects.update_or_create(
        pennylane_id=item["id"],
        defaults={
            "error": True,
            "error_text": error_text,
            "invoice_number": number[:100],
            "invoice_date": item.get("date"),
            # Pennylane ne donne pas le nom du fournisseur, mais un libellé "fournisseur - n°"
            "seller_name": (item.get("label") or "").removesuffix(f" - {number}"),
            "devise": item.get("currency"),
            "invoice_amount_without_tax": item.get("currency_amount_before_tax"),
            "invoice_amount_with_tax": item.get("currency_amount"),
        },
    )
