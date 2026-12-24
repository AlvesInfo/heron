"""FR : Module de génération des factures de Personnel en pdf.

EN : Module for generating invoices Personnal/Staff in pdf.

Commentaire:

created at: 2023-04-11
created by: Paulo ALVES

modified at: 2023-04-11
modified by: Paulo ALVES
"""

from pathlib import Path
from uuid import UUID

from django.conf import settings
from django.db import connection
from django.template.loader import render_to_string
from weasyprint import HTML
from weasyprint.text.fonts import FontConfiguration

from apps.core.bin.typing_helpers import required
from apps.invoices.bin.pdf_url_fetcher import static_url_fetcher
from apps.invoices.models import SaleInvoice
from apps.invoices.sql_files.sql_staff import SQL_DETAILS, SQL_RESUME


def invoice_staff_pdf(uuid_invoice: UUID, pdf_path: Path) -> None:
    """Generation de la facture de personnel.

    :param uuid_invoice: uuid_identification de la facture
    :param pdf_path: Path du fichier pdf
    :return: None.
    """
    with connection.cursor() as cursor:
        # On fait un filter et non pas un get, pour pouvoir utiliser les éléments
        # tels que "general_footer_invoices.htmml" et "general_style_invoices"
        invoices = SaleInvoice.objects.filter(uuid_identification=uuid_invoice)

        # DETAILS
        cursor.execute(SQL_DETAILS, {"uuid_invoice": uuid_invoice})
        columns_header = [col[0] for col in cursor.description]
        personnels = [dict(zip(columns_header, row, strict=False)) for row in cursor.fetchall()]

        # RESUME
        cursor.execute(SQL_RESUME, {"uuid_invoice": uuid_invoice})
        columns_resume = [col[0] for col in cursor.description]
        resume = dict(zip(columns_resume, cursor.fetchall()[0], strict=False))

        # LANCEMENT
        context = {
            "invoices": invoices,
            "personnels": personnels,
            "resume": resume,
            "domain": settings.PDF_STATIC_DOMAIN,
            "logo": str(required(invoices[0].signboard, "enseigne").logo_signboard).replace(
                "logos/", ""
            ),
        }
        content = render_to_string("invoices/pdf_staff.html", context)
        font_config = FontConfiguration()
        html = HTML(string=content, url_fetcher=static_url_fetcher)
        html.write_pdf(pdf_path, font_config=font_config)


if __name__ == "__main__":
    uuid_invoice_to_pdf = UUID("8288e10f-b2db-43ad-ab74-542980ddd210")
    sale = SaleInvoice.objects.get(uuid_identification=uuid_invoice_to_pdf)

    personnel_path = Path(settings.SALES_INVOICES_FILES_DIR) / f"{sale.cct}_personnel.pdf"
    invoice_staff_pdf(uuid_invoice=uuid_invoice_to_pdf, pdf_path=personnel_path)
