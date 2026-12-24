# pylint: disable=E0401,R0903
"""
FR : Module des factures électroniques fournisseurs (UBL, CII, Factur-X)
EN : Suppliers electronic invoices module (UBL, CII, Factur-X)

Une colonne par élément de la norme EN 16931, commune aux trois formats. Le libellé de
chaque colonne commence par son code dans la norme (BT-xxx). Les groupes qui se répètent
ont leur table. Les éléments facultatifs absents du fichier sont à NULL.

Commentaire:

created at: 2026-12-23
created by: Paulo ALVES

modified at: 2026-12-23
modified by: Paulo ALVES
"""
from django.db import models

from heron.models import DatesTable


def text(verbose_name):
    """Texte ou code facultatif : la norme ne fixe pas de longueur"""
    return models.TextField(null=True, verbose_name=verbose_name)


def date(verbose_name):
    """Date facultative"""
    return models.DateField(null=True, verbose_name=verbose_name)


def amount(verbose_name):
    """Montant ou taux facultatif"""
    return models.DecimalField(
        null=True, max_digits=20, decimal_places=5, verbose_name=verbose_name
    )


def quantity(verbose_name):
    """Quantité ou prix unitaire facultatif : la norme ne limite pas les décimales"""
    return models.DecimalField(
        null=True, max_digits=30, decimal_places=10, verbose_name=verbose_name
    )


class ElectronicInvoice(DatesTable):
    """
    FR : Entête des factures électroniques fournisseurs
    EN : Suppliers electronic invoices header
    """

    class Syntax(models.TextChoices):
        """Format du fichier reçu"""

        UBL = "UBL", "UBL"
        CII = "CII", "CII"
        FACTURX = "FACTUR-X", "Factur-X"

    # Récupération
    pennylane_id = models.BigIntegerField(unique=True)

    # Suivi des actions
    error = models.BooleanField(default=False, verbose_name="facture en erreur")
    error_text = text("motif de l'erreur")
    export = models.BooleanField(default=False, verbose_name="facture exportée")
    invalid = models.BooleanField(default=False, verbose_name="facture invalidée")

    # Une facture illisible est enregistrée sans ces colonnes, xml est alors vide.
    # Pour les autres, parse_invoice garantit qu'elles sont remplies.
    file_name = models.CharField(
        null=True, max_length=80, verbose_name="fichier dans le backup PENNYLANE"
    )
    syntax = models.CharField(null=True, max_length=10, choices=Syntax.choices)
    invoice_year = models.IntegerField(null=True)
    # SIREN, à défaut n° de TVA, à défaut nom : sert au contrôle des doublons
    seller_ident = models.CharField(null=True, max_length=255)
    # Document complet : garde aussi les extensions à la norme et les pièces jointes
    xml = models.TextField(null=True)

    # Facture (les montants sont ceux du fichier : ceux d'un avoir sont donc positifs)
    invoice_number = models.CharField(
        null=True, max_length=100, verbose_name="BT-1 n° de facture"
    )
    invoice_date = models.DateField(null=True, verbose_name="BT-2 date de facture")
    invoice_type = models.CharField(
        null=True, max_length=10, verbose_name="BT-3 type FA:380, AV:381"
    )
    devise = models.CharField(null=True, max_length=3, verbose_name="BT-5 devise")
    tax_currency = text("BT-6 devise de comptabilisation de la TVA")
    tax_point_date = date("BT-7 date d'exigibilité de la TVA")
    tax_point_code = text("BT-8 code de date d'exigibilité de la TVA")
    due_date = date("BT-9 date d'échéance")
    buyer_reference = text("BT-10 référence de l'acheteur (code service)")
    project_reference = text("BT-11 projet")
    contract_reference = text("BT-12 contrat")
    order_reference = text("BT-13 bon de commande")
    sales_order_reference = text("BT-14 ordre de vente")
    receiving_advice_reference = text("BT-15 avis de réception")
    despatch_advice_reference = text("BT-16 bon de livraison")
    tender_reference = text("BT-17 appel d'offres ou lot")
    invoiced_object = text("BT-18 objet facturé")
    invoiced_object_scheme = text("BT-18-1 type d'identifiant de l'objet facturé")
    accounting_reference = text("BT-19 référence comptable de l'acheteur")
    payment_terms = text("BT-20 conditions de paiement")
    business_process = text("BT-23 cadre de facturation")
    profile = text("BT-24 profil")

    # Vendeur
    seller_name = text("BT-27 vendeur, raison sociale")
    seller_trading_name = text("BT-28 vendeur, nom commercial")
    seller_legal_id = text("BT-30 vendeur, identifiant légal (SIREN)")
    seller_legal_id_scheme = text("BT-30-1 vendeur, type d'identifiant légal")
    seller_vat_number = text("BT-31 vendeur, n° de TVA")
    seller_tax_number = text("BT-32 vendeur, identifiant fiscal")
    seller_legal_info = text("BT-33 vendeur, informations légales")
    seller_electronic_address = text("BT-34 vendeur, adresse électronique")
    seller_electronic_address_scheme = text("BT-34-1 vendeur, type d'adresse électronique")
    seller_address_1 = text("BT-35 vendeur, adresse 1")
    seller_address_2 = text("BT-36 vendeur, adresse 2")
    seller_address_3 = text("BT-162 vendeur, adresse 3")
    seller_city = text("BT-37 vendeur, ville")
    seller_postal_code = text("BT-38 vendeur, code postal")
    seller_subdivision = text("BT-39 vendeur, région")
    seller_country = text("BT-40 vendeur, pays")
    seller_contact = text("BT-41 vendeur, contact")
    seller_phone = text("BT-42 vendeur, téléphone")
    seller_email = text("BT-43 vendeur, email")

    # Acheteur
    buyer_name = text("BT-44 acheteur, raison sociale")
    buyer_trading_name = text("BT-45 acheteur, nom commercial")
    buyer_identifier = text("BT-46 acheteur, identifiant")
    buyer_identifier_scheme = text("BT-46-1 acheteur, type d'identifiant")
    buyer_legal_id = text("BT-47 acheteur, identifiant légal (SIREN)")
    buyer_legal_id_scheme = text("BT-47-1 acheteur, type d'identifiant légal")
    buyer_vat_number = text("BT-48 acheteur, n° de TVA")
    buyer_electronic_address = text("BT-49 acheteur, adresse électronique")
    buyer_electronic_address_scheme = text("BT-49-1 acheteur, type d'adresse électronique")
    buyer_address_1 = text("BT-50 acheteur, adresse 1")
    buyer_address_2 = text("BT-51 acheteur, adresse 2")
    buyer_address_3 = text("BT-163 acheteur, adresse 3")
    buyer_city = text("BT-52 acheteur, ville")
    buyer_postal_code = text("BT-53 acheteur, code postal")
    buyer_subdivision = text("BT-54 acheteur, région")
    buyer_country = text("BT-55 acheteur, pays")
    buyer_contact = text("BT-56 acheteur, contact")
    buyer_phone = text("BT-57 acheteur, téléphone")
    buyer_email = text("BT-58 acheteur, email")

    # Bénéficiaire du paiement, s'il n'est pas le vendeur
    payee_name = text("BT-59 bénéficiaire, nom")
    payee_identifier = text("BT-60 bénéficiaire, identifiant")
    payee_identifier_scheme = text("BT-60-1 bénéficiaire, type d'identifiant")
    payee_legal_id = text("BT-61 bénéficiaire, identifiant légal")
    payee_legal_id_scheme = text("BT-61-1 bénéficiaire, type d'identifiant légal")

    # Représentant fiscal du vendeur
    tax_representative_name = text("BT-62 représentant fiscal, nom")
    tax_representative_vat_number = text("BT-63 représentant fiscal, n° de TVA")
    tax_representative_address_1 = text("BT-64 représentant fiscal, adresse 1")
    tax_representative_address_2 = text("BT-65 représentant fiscal, adresse 2")
    tax_representative_address_3 = text("BT-164 représentant fiscal, adresse 3")
    tax_representative_city = text("BT-66 représentant fiscal, ville")
    tax_representative_postal_code = text("BT-67 représentant fiscal, code postal")
    tax_representative_subdivision = text("BT-68 représentant fiscal, région")
    tax_representative_country = text("BT-69 représentant fiscal, pays")

    # Livraison
    delivery_name = text("BT-70 livraison, nom")
    delivery_identifier = text("BT-71 livraison, identifiant du lieu")
    delivery_identifier_scheme = text("BT-71-1 livraison, type d'identifiant du lieu")
    delivery_date = date("BT-72 livraison, date")
    period_start = date("BT-73 période de facturation, début")
    period_end = date("BT-74 période de facturation, fin")
    delivery_address_1 = text("BT-75 livraison, adresse 1")
    delivery_address_2 = text("BT-76 livraison, adresse 2")
    delivery_address_3 = text("BT-165 livraison, adresse 3")
    delivery_city = text("BT-77 livraison, ville")
    delivery_postal_code = text("BT-78 livraison, code postal")
    delivery_subdivision = text("BT-79 livraison, région")
    delivery_country = text("BT-80 livraison, pays")

    # Paiement (les moyens de paiement sont dans ElectronicInvoicePayment)
    remittance_information = text("BT-83 avis de paiement")
    mandate_reference = text("BT-89 référence du mandat de prélèvement")
    creditor_identifier = text("BT-90 identifiant du créancier")

    # Totaux
    lines_amount = amount("BT-106 somme des lignes HT")
    allowance_amount = amount("BT-107 somme des remises de pied")
    charge_amount = amount("BT-108 somme des frais de pied")
    invoice_amount_without_tax = models.DecimalField(
        null=True, max_digits=20, decimal_places=5, verbose_name="BT-109 total HT"
    )
    invoice_amount_tax = amount("BT-110 total TVA")
    invoice_amount_tax_currency = amount("BT-111 total TVA en devise de comptabilisation")
    invoice_amount_with_tax = models.DecimalField(
        null=True, max_digits=20, decimal_places=5, verbose_name="BT-112 total TTC"
    )
    prepaid_amount = amount("BT-113 montant déjà payé")
    rounding_amount = amount("BT-114 arrondi")
    due_amount = amount("BT-115 net à payer")

    def __str__(self):
        return f"{self.seller_name} - {self.invoice_number}"

    class Meta:
        """class Meta du modèle django"""

        ordering = ["-invoice_date", "invoice_number"]
        constraints = [
            models.UniqueConstraint(
                fields=["seller_ident", "invoice_number", "invoice_year", "invoice_type"],
                name="electronic_invoice_unique",
            )
        ]


class ElectronicInvoiceSellerIdentifier(models.Model):
    """FR : Identifiants du vendeur (SIRET, GLN, code interne...)"""

    invoice = models.ForeignKey(
        ElectronicInvoice, on_delete=models.CASCADE, related_name="seller_identifiers"
    )
    identifier = text("BT-29 identifiant")
    scheme = text("BT-29-1 type d'identifiant")


class ElectronicInvoiceNote(models.Model):
    """FR : Notes, dont les mentions légales (en UBL, le code reste aussi dans le texte)"""

    invoice = models.ForeignKey(
        ElectronicInvoice, on_delete=models.CASCADE, related_name="notes"
    )
    subject_code = text("BT-21 code sujet")
    content = text("BT-22 note")


class ElectronicInvoicePreceding(models.Model):
    """FR : Factures antérieures, par exemple la facture d'origine d'un avoir"""

    invoice = models.ForeignKey(
        ElectronicInvoice, on_delete=models.CASCADE, related_name="precedings"
    )
    number = text("BT-25 n° de la facture antérieure")
    issue_date = date("BT-26 date de la facture antérieure")


class ElectronicInvoicePayment(models.Model):
    """FR : Moyens de paiement"""

    invoice = models.ForeignKey(
        ElectronicInvoice, on_delete=models.CASCADE, related_name="payments"
    )
    means_code = text("BT-81 code du moyen de paiement")
    means_text = text("BT-82 libellé du moyen de paiement")
    account = text("BT-84 compte à créditer (IBAN)")
    account_name = text("BT-85 titulaire du compte à créditer")
    bic = text("BT-86 BIC")
    card_number = text("BT-87 n° de carte (tronqué)")
    card_holder = text("BT-88 titulaire de la carte")
    debited_account = text("BT-91 compte à débiter (IBAN)")


class ElectronicInvoiceVat(models.Model):
    """FR : Ventilation de la TVA"""

    invoice = models.ForeignKey(
        ElectronicInvoice, on_delete=models.CASCADE, related_name="vats"
    )
    taxable_amount = amount("BT-116 base HT")
    tax_amount = amount("BT-117 montant de TVA")
    category = text("BT-118 catégorie de TVA")
    rate = amount("BT-119 taux de TVA")
    exemption_reason = text("BT-120 motif d'exonération")
    exemption_reason_code = text("BT-121 code du motif d'exonération")


class ElectronicInvoiceDocument(models.Model):
    """FR : Pièces justificatives (le contenu des fichiers joints est dans la colonne xml)"""

    invoice = models.ForeignKey(
        ElectronicInvoice, on_delete=models.CASCADE, related_name="documents"
    )
    reference = text("BT-122 référence de la pièce")
    description = text("BT-123 description de la pièce")
    url = text("BT-124 lien vers la pièce")
    mime_code = text("BT-125-1 type du fichier joint")
    file_name = text("BT-125-2 nom du fichier joint")


class ElectronicInvoiceLine(models.Model):
    """
    FR : Lignes (les profils Factur-X MINIMUM et BASIC WL n'en ont pas)
    EN : Suppliers electronic invoices lines
    """

    invoice = models.ForeignKey(
        ElectronicInvoice, on_delete=models.CASCADE, related_name="lines"
    )
    line_number = text("BT-126 n° de ligne")
    note = text("BT-127 note")
    invoiced_object = text("BT-128 objet facturé")
    invoiced_object_scheme = text("BT-128-1 type d'identifiant de l'objet facturé")
    qty = quantity("BT-129 quantité")
    unit_code = text("BT-130 unité")
    net_amount = amount("BT-131 montant net HT")
    order_line_reference = text("BT-132 ligne du bon de commande")
    accounting_reference = text("BT-133 référence comptable de l'acheteur")
    period_start = date("BT-134 période, début")
    period_end = date("BT-135 période, fin")
    net_unit_price = quantity("BT-146 prix unitaire net")
    price_discount = quantity("BT-147 remise sur le prix unitaire")
    gross_unit_price = quantity("BT-148 prix unitaire brut")
    price_base_qty = quantity("BT-149 nombre d'unités couvertes par le prix (vide = 1)")
    price_base_unit_code = text("BT-150 unité du prix")
    vat_category = text("BT-151 catégorie de TVA")
    vat_rate = amount("BT-152 taux de TVA")
    libelle = text("BT-153 article, nom")
    description = text("BT-154 article, description")
    reference_article = text("BT-155 article, référence du vendeur")
    buyer_reference = text("BT-156 article, référence de l'acheteur")
    ean_code = text("BT-157 article, identifiant standard (EAN)")
    ean_code_scheme = text("BT-157-1 article, type d'identifiant standard")
    origin_country = text("BT-159 article, pays d'origine")

    class Meta:
        """class Meta du modèle django"""

        ordering = ["id"]


class ElectronicInvoiceLineClassification(models.Model):
    """FR : Classifications des articles"""

    line = models.ForeignKey(
        ElectronicInvoiceLine, on_delete=models.CASCADE, related_name="classifications"
    )
    code = text("BT-158 code de classification")
    scheme = text("BT-158-1 nomenclature")
    version = text("BT-158-2 version de la nomenclature")


class ElectronicInvoiceLineAttribute(models.Model):
    """FR : Attributs des articles (couleur, taille...)"""

    line = models.ForeignKey(
        ElectronicInvoiceLine, on_delete=models.CASCADE, related_name="attributes"
    )
    name = text("BT-160 attribut")
    value = text("BT-161 valeur")


class AllowanceCharge(models.Model):
    """Table abstraite des remises et des frais"""

    is_charge = models.BooleanField(verbose_name="frais (sinon remise)")
    net_amount = amount("BT-92, 99, 136, 141 montant HT")
    base_amount = amount("BT-93, 100, 137, 142 assiette")
    percentage = amount("BT-94, 101, 138, 143 pourcentage")
    reason = text("BT-97, 104, 139, 144 motif")
    reason_code = text("BT-98, 105, 140, 145 code du motif")

    class Meta:
        """class Meta du modèle django"""

        abstract = True


class ElectronicInvoiceAllowance(AllowanceCharge):
    """FR : Remises et frais de pied"""

    invoice = models.ForeignKey(
        ElectronicInvoice, on_delete=models.CASCADE, related_name="allowances"
    )
    vat_category = text("BT-95, 102 catégorie de TVA")
    vat_rate = amount("BT-96, 103 taux de TVA")


class ElectronicInvoiceLineAllowance(AllowanceCharge):
    """FR : Remises et frais de ligne"""

    line = models.ForeignKey(
        ElectronicInvoiceLine, on_delete=models.CASCADE, related_name="allowances"
    )
