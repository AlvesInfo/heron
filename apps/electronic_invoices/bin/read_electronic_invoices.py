"""FR : Lecture d'une facture électronique, quel que soit son format (UBL, CII, Factur-X).

EN : Reading of an electronic invoice, whatever its format (UBL, CII, Factur-X)

Commentaire:

created at: 2026-12-23
created by: Paulo ALVES

modified at: 2026-12-23
modified by: Paulo ALVES
"""

import io
from datetime import datetime
from decimal import Decimal, InvalidOperation
from typing import Any

from django.db import models
from lxml import etree
from PyPDF2 import PdfReader

from apps.electronic_invoices.exceptions import ElectronicInvoiceError
from apps.electronic_invoices.models import ElectronicInvoice, ElectronicInvoiceLine
from apps.electronic_invoices.parameters.columns_electronic_invoices import (
    HEADER,
    HEADER_GROUPS,
    LINE,
    LINE_GROUPS,
    LINES,
    NAMESPACES,
)

CII_ROOT = f"{{{NAMESPACES['rsm']}}}CrossIndustryInvoice"
UBL_ROOTS = {
    f"{{urn:oasis:names:specification:ubl:schema:xsd:{name}-2}}{name}"
    for name in ("Invoice", "CreditNote")
}
REQUIRED = (
    "invoice_number",
    "invoice_date",
    "invoice_type",
    "devise",
    "seller_ident",
    "invoice_amount_without_tax",
    "invoice_amount_with_tax",
)


def get_embedded_xml(content: bytes) -> bytes:
    """Renvoie le XML embarqué dans un PDF Factur-X."""

    def walk(node):
        """Parcourt l'arbre des pièces jointes : /Names à plat, ou répartis dans des /Kids."""
        names = node.get("/Names", [])
        yield from zip(names[::2], names[1::2], strict=False)

        for kid in node.get("/Kids", []):
            yield from walk(kid.get_object())

    try:
        root: Any = PdfReader(io.BytesIO(content)).trailer["/Root"]
        files = {
            str(name).lower(): file_spec.get_object()["/EF"]["/F"]
            for name, file_spec in walk(root["/Names"]["/EmbeddedFiles"])
        }
        # Une facture peut porter d'autres pièces jointes XML : le nom normalisé d'abord
        for name in ("factur-x.xml", "zugferd-invoice.xml", "xrechnung.xml"):
            if name in files:
                return files[name].get_object().get_data()

    except Exception as error:
        raise ElectronicInvoiceError("PDF sans facture électronique lisible") from error

    raise ElectronicInvoiceError("PDF sans facture électronique (ce n'est pas un Factur-X)")


def convert(field: models.Field, value: str):
    """Convertit un texte XML dans le type de la colonne."""
    if isinstance(field, models.DateField):
        # 20261223 en CII, 2026-12-23 en UBL
        return datetime.strptime(value.replace("-", "")[:8], "%Y%m%d").date()  # noqa: DTZ007 (date sans heure)

    if isinstance(field, models.DecimalField):
        return Decimal(value)

    if isinstance(field, models.BooleanField):
        return value in ("true", "1")

    return value


def get_values(element, model, columns: dict, syntax: int) -> dict:
    """Lit les colonnes d'une table dans un élément XML, None pour les éléments absents.

    :param syntax: rang de l'emplacement dans le mapping, 0 pour CII, 1 pour UBL
    """
    values = {}

    for column, paths in columns.items():
        value = element.xpath(f"string({paths[syntax]})", namespaces=NAMESPACES).strip()

        try:
            values[column] = convert(model._meta.get_field(column), value) if value else None
        except (ValueError, InvalidOperation) as error:
            raise ElectronicInvoiceError(f"valeur invalide pour {column} : {value}") from error

    return values


def get_groups(element, groups: dict, syntax: int) -> dict:
    """Lit les tables filles d'un élément XML : {modèle: [valeurs, ...]}."""
    return {
        model: [
            get_values(child, model, columns, syntax)
            for child in element.xpath(paths[syntax], namespaces=NAMESPACES)
        ]
        for model, (paths, columns) in groups.items()
    }


def get_seller_ident(header: dict) -> str:
    """SIREN du vendeur, à défaut son n° de TVA, à défaut son nom."""
    legal_id = "".join((header["seller_legal_id"] or "").split())
    vat_number = "".join((header["seller_vat_number"] or "").split()).upper()

    if legal_id.isdigit() and len(legal_id) in (9, 14):
        return legal_id[:9]

    if vat_number.startswith("FR") and len(vat_number) == 13:
        return vat_number[-9:]

    return vat_number or legal_id or (header["seller_name"] or "")[:255]


def parse_invoice(content: bytes) -> tuple:
    """Lit une facture électronique.

    :param content: contenu du fichier, XML ou PDF
    :return: valeurs de l'entête, ses tables filles, [(valeurs de la ligne, ses tables filles)]
    """
    is_pdf = b"%PDF-" in content[:1024]
    # Le XML vient de l'extérieur : ni entités, ni DTD, ni accès réseau
    parser = etree.XMLParser(resolve_entities=False, load_dtd=False, no_network=True)

    try:
        root = etree.fromstring(get_embedded_xml(content) if is_pdf else content, parser)
    except etree.XMLSyntaxError as error:
        raise ElectronicInvoiceError(f"XML illisible : {error}") from error

    if root.tag != CII_ROOT and root.tag not in UBL_ROOTS:
        raise ElectronicInvoiceError(f"format inconnu : {root.tag}")

    syntax = 0 if root.tag == CII_ROOT else 1
    header = get_values(root, ElectronicInvoice, HEADER, syntax)
    header["seller_ident"] = get_seller_ident(header)
    # Un montant à 0 est valable, d'où la comparaison à None et ""
    missing = [column for column in REQUIRED if header[column] in (None, "")]

    if missing:
        raise ElectronicInvoiceError(f"éléments obligatoires absents : {', '.join(missing)}")

    header["invoice_year"] = header["invoice_date"].year
    header["xml"] = etree.tostring(root, encoding="unicode")
    header["syntax"] = (
        ElectronicInvoice.Syntax.FACTURX
        if is_pdf
        else (ElectronicInvoice.Syntax.CII, ElectronicInvoice.Syntax.UBL)[syntax]
    )
    lines = [
        (
            get_values(line, ElectronicInvoiceLine, LINE, syntax),
            get_groups(line, LINE_GROUPS, syntax),
        )
        for line in root.xpath(LINES[syntax], namespaces=NAMESPACES)
    ]

    return header, get_groups(root, HEADER_GROUPS, syntax), lines
