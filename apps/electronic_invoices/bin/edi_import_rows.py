# pylint: disable=E0401
"""
FR : Module de conversion d'une facture électronique en lignes d'import EDI
EN : Electronic invoice to EDI import rows module

Commentaire:

created at: 2026-12-24
created by: Paulo ALVES

modified at: 2026-12-24
modified by: Paulo ALVES
"""
from decimal import ROUND_HALF_UP, Decimal

from apps.edi.models import EdiImport
from apps.electronic_invoices.exceptions import ElectronicInvoiceError

FLOW_NAME = "Pennylane"

# Heron ne connaît que la facture (380) et l'avoir (381) ; 393 et 396 : les mêmes, affacturés
INVOICE_TYPES = {"380": "380", "393": "380", "381": "381", "396": "381"}


def cents(value: Decimal) -> Decimal:
    """Arrondi au centime, comme le round de Postgresql"""
    return value.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def get_amounts(net_amount: Decimal, gross_amount: Decimal, qty: Decimal, sign: int) -> dict:
    """Montants, quantité et prix d'une ligne : un montant négatif a une quantité négative"""
    net_amount, gross_amount = cents(net_amount * sign), cents(gross_amount * sign)
    qty = abs(qty or 1)

    return {
        "qty": -qty if net_amount < 0 else qty,
        "net_amount": net_amount,
        "gross_amount": gross_amount,
        # Calculés : le prix du fichier peut être à 0 ou porter sur plusieurs unités
        "net_unit_price": abs(net_amount / qty),
        "gross_unit_price": abs(gross_amount / qty),
    }


def check_totals(rows: list, amount_without_tax: Decimal, amount_with_tax: Decimal):
    """
    Vérifie que les lignes redonnent les totaux de la facture.
    Le post-traitement EDI répartit les écarts d'arrondi de TVA, d'un centime par ligne au plus.
    """
    lines_without_tax = sum(row.net_amount for row in rows)

    if lines_without_tax != amount_without_tax:
        raise ElectronicInvoiceError(
            f"total HT {amount_without_tax:.2f} différent de la somme des lignes "
            f"{lines_without_tax:.2f}"
        )

    lines_with_tax = sum(row.net_amount + cents(row.net_amount * row.vat_rate) for row in rows)
    delta = abs(amount_with_tax - lines_with_tax) * 100

    if delta > sum(1 for row in rows if row.vat_rate):
        raise ElectronicInvoiceError(
            f"total TTC {amount_with_tax:.2f} différent de la somme des lignes "
            f"{lines_with_tax:.2f}"
        )


def get_edi_rows(invoice, supplier_ident: str, uuid_identification) -> list:
    """
    Lignes à insérer dans la table des imports EDI
    :param invoice: facture électronique
    :param supplier_ident: identifiant du fournisseur, présent dans la fiche tiers
    :param uuid_identification: identifiant de la trace du reversement
    """
    if invoice.invoice_type not in INVOICE_TYPES:
        raise ElectronicInvoiceError(f"type de facture {invoice.invoice_type} non géré")

    if len(invoice.invoice_number) > 35:
        raise ElectronicInvoiceError("n° de facture de plus de 35 caractères")

    # Les montants d'un avoir sont positifs dans le fichier et négatifs dans Heron
    is_credit = INVOICE_TYPES[invoice.invoice_type] == "381"
    is_negative = invoice.invoice_amount_without_tax < 0
    sign = -1 if is_credit and not is_negative else 1
    amount_without_tax = cents(invoice.invoice_amount_without_tax * sign)
    amount_with_tax = cents(invoice.invoice_amount_with_tax * sign)
    # shortcut: emplacement du code magasin supposé, à vérifier sur les factures du vrai dossier
    code_maison = (
        invoice.delivery_identifier or invoice.buyer_reference or invoice.buyer_identifier or ""
    )
    header = {
        "uuid_identification": uuid_identification,
        "flow_name": FLOW_NAME,
        "bi_id": invoice.pennylane_id,
        "supplier": (invoice.seller_name or "")[:35],
        "supplier_ident": supplier_ident,
        "siret_payeur": (invoice.buyer_legal_id or "")[:20],
        "code_fournisseur": code_maison[:30],
        "code_maison": code_maison[:30],
        "maison": (invoice.delivery_name or invoice.buyer_name or "")[:80],
        "acuitis_order_number": (invoice.order_reference or "")[:80],
        "delivery_number": (invoice.despatch_advice_reference or "")[:80],
        "delivery_date": invoice.delivery_date,
        "invoice_number": invoice.invoice_number,
        "invoice_date": invoice.invoice_date,
        "invoice_year": invoice.invoice_year,
        "invoice_type": "381" if is_credit or is_negative else "380",
        "devise": invoice.devise,
        "invoice_amount_without_tax": amount_without_tax,
        "invoice_amount_tax": amount_with_tax - amount_without_tax,
        "invoice_amount_with_tax": amount_with_tax,
        "purchase_invoice": True,
        "sale_invoice": True,
        # Fournisseurs français uniquement : la TVA de la facture fait foi, pas le régime de la
        # fiche tiers, qui n'est lu par le post-traitement EDI que si celui-ci est vide
        "vat_regime": "FRA",
        "origin_id": 1,
    }
    rows = []

    for line in invoice.lines.all():
        # Une ligne sans catégorie de TVA est un sous-total ou un commentaire
        if not line.vat_category:
            continue

        discounts = sum(
            -item.net_amount if item.is_charge else item.net_amount
            for item in line.allowances.all()
        )
        libelle = line.libelle or line.description or ""
        rows.append(
            EdiImport(
                **header,
                **get_amounts(line.net_amount, line.net_amount + discounts, line.qty, sign),
                reference_article=(line.reference_article or line.ean_code or libelle)[:150],
                ean_code=(line.ean_code or "")[:35],
                libelle=libelle[:150],
                vat_rate=(line.vat_rate or 0) / Decimal(100),
            )
        )

    # Remises et frais de pied de facture
    for item in invoice.allowances.all():
        amount = item.net_amount if item.is_charge else -item.net_amount
        libelle = item.reason or ("FRAIS" if item.is_charge else "REMISE")
        rows.append(
            EdiImport(
                **header,
                **get_amounts(amount, amount, Decimal(1), sign),
                reference_article=libelle[:150],
                libelle=libelle[:150],
                famille=libelle[:80],
                vat_rate=(item.vat_rate or 0) / Decimal(100),
            )
        )

    if not rows:
        raise ElectronicInvoiceError("facture sans ligne de détail")

    check_totals(rows, amount_without_tax, amount_with_tax)

    return rows
