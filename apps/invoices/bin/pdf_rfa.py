"""FR : Module de génération des factures de RFA en pdf.

EN : Module for generating invoices RFA in pdf.

Commentaire:

created at: 2023-04-11
created by: Paulo ALVES

modified at: 2023-04 -11
modified by: Paulo ALVES
"""

import tempfile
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
from apps.invoices.sql_files.sql_rfa import SQL_HEADER, SQL_RESUME_HEADER


def rfa_invoice_pdf(uuid_invoice: UUID, pdf_path: Path) -> None:
    """Génération des factures de rfa.

    :param uuid_invoice: uuid_identification de la facture
    :param pdf_path: Path du fichier pdf
    :return: None.
    """
    with connection.cursor() as cursor:
        # On fait un filter et non pas un get, pour pouvoir utiliser les éléments
        # tels que "general_footer_invoices.htmml" et "general_style_invoices"
        invoices = SaleInvoice.objects.filter(uuid_identification=uuid_invoice)

        # HEADER
        cursor.execute(SQL_HEADER, {"uuid_invoice": uuid_invoice})
        columns_header = [col[0] for col in cursor.description]
        headers = [dict(zip(columns_header, row, strict=False)) for row in cursor.fetchall()]

        # RESUME HEADER
        cursor.execute(SQL_RESUME_HEADER, {"uuid_invoice": uuid_invoice})
        columns_resume = [col[0] for col in cursor.description]
        resume = dict(zip(columns_resume, cursor.fetchall()[0], strict=False))

        # LANCEMENT
        context = {
            "invoices": invoices,
            "headers": headers,
            "resume": resume,
            "domain": settings.PDF_STATIC_DOMAIN,
            "logo": str(required(invoices[0].signboard, "enseigne").logo_signboard).replace(
                "logos/", ""
            ),
        }
        content = render_to_string("invoices/pdf_rfa.html", context)
        font_config = FontConfiguration()
        html = HTML(string=content, url_fetcher=static_url_fetcher)
        html.write_pdf(pdf_path, font_config=font_config)


if __name__ == "__main__":
    uuid_invoice_to_pdf = UUID("34c9b308-9677-4d4a-b061-d7bd1749a4b5")
    sale = SaleInvoice.objects.get(uuid_identification=uuid_invoice_to_pdf)
    rfa_invoice_pdf(uuid_invoice_to_pdf, Path(tempfile.gettempdir()) / f"{sale.invoice_number}.pdf")
