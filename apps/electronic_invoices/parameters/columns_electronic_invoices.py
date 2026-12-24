"""FR : Emplacement (XPath) de chaque colonne des factures électroniques, en CII et en UBL.

     Factur-X embarque un XML CII.
EN : Location (XPath) of each electronic invoices column, in CII and in UBL

Commentaire:

created at: 2026-12-23
created by: Paulo ALVES

modified at: 2026-12-23
modified by: Paulo ALVES
"""

from apps.electronic_invoices.models import (
    ElectronicInvoiceAllowance,
    ElectronicInvoiceDocument,
    ElectronicInvoiceLineAllowance,
    ElectronicInvoiceLineAttribute,
    ElectronicInvoiceLineClassification,
    ElectronicInvoiceNote,
    ElectronicInvoicePayment,
    ElectronicInvoicePreceding,
    ElectronicInvoiceSellerIdentifier,
    ElectronicInvoiceVat,
)

NAMESPACES = {
    "rsm": "urn:un:unece:uncefact:data:standard:CrossIndustryInvoice:100",
    "ram": "urn:un:unece:uncefact:data:standard:ReusableAggregateBusinessInformationEntity:100",
    "udt": "urn:un:unece:uncefact:data:standard:UnqualifiedDataType:100",
    "cac": "urn:oasis:names:specification:ubl:schema:xsd:CommonAggregateComponents-2",
    "cbc": "urn:oasis:names:specification:ubl:schema:xsd:CommonBasicComponents-2",
}

CONTEXT = "rsm:ExchangedDocumentContext/"
TRANSACTION = "rsm:SupplyChainTradeTransaction/"
AGREEMENT = TRANSACTION + "ram:ApplicableHeaderTradeAgreement/"
DELIVERY = TRANSACTION + "ram:ApplicableHeaderTradeDelivery/"
SETTLEMENT = TRANSACTION + "ram:ApplicableHeaderTradeSettlement/"
TOTALS = SETTLEMENT + "ram:SpecifiedTradeSettlementHeaderMonetarySummation/"
CII_SELLER = AGREEMENT + "ram:SellerTradeParty/"
CII_BUYER = AGREEMENT + "ram:BuyerTradeParty/"
CII_PAYEE = SETTLEMENT + "ram:PayeeTradeParty/"
CII_TAX_REP = AGREEMENT + "ram:SellerTaxRepresentativeTradeParty/"
CII_SHIP_TO = DELIVERY + "ram:ShipToTradeParty/"

UBL_SELLER = "cac:AccountingSupplierParty/cac:Party/"
UBL_BUYER = "cac:AccountingCustomerParty/cac:Party/"
UBL_PAYEE = "cac:PayeeParty/"
UBL_TAX_REP = "cac:TaxRepresentativeParty/"
UBL_TOTALS = "cac:LegalMonetaryTotal/"
UBL_VAT_NUMBER = "cac:PartyTaxScheme[cac:TaxScheme/cbc:ID='VAT']/cbc:CompanyID"
# En UBL, l'identifiant du créancier SEPA (BT-90) est rangé avec ceux du vendeur
UBL_NOT_SEPA = "cac:PartyIdentification/cbc:ID[not(@schemeID='SEPA')]"
UBL_SEPA = "cac:PartyIdentification/cbc:ID[@schemeID='SEPA']"


def address(prefix: str, cii: str, ubl: str) -> dict:
    """Colonnes d'une adresse."""
    return {
        f"{prefix}_address_1": (cii + "ram:LineOne", ubl + "cbc:StreetName"),
        f"{prefix}_address_2": (cii + "ram:LineTwo", ubl + "cbc:AdditionalStreetName"),
        f"{prefix}_address_3": (cii + "ram:LineThree", ubl + "cac:AddressLine/cbc:Line"),
        f"{prefix}_city": (cii + "ram:CityName", ubl + "cbc:CityName"),
        f"{prefix}_postal_code": (cii + "ram:PostcodeCode", ubl + "cbc:PostalZone"),
        f"{prefix}_subdivision": (
            cii + "ram:CountrySubDivisionName",
            ubl + "cbc:CountrySubentity",
        ),
        f"{prefix}_country": (cii + "ram:CountryID", ubl + "cac:Country/cbc:IdentificationCode"),
    }


def party(prefix: str, cii: str, ubl: str) -> dict:
    """Colonnes communes au vendeur et à l'acheteur."""
    contact = cii + "ram:DefinedTradeContact/"

    return {
        f"{prefix}_name": (cii + "ram:Name", ubl + "cac:PartyLegalEntity/cbc:RegistrationName"),
        f"{prefix}_trading_name": (
            cii + "ram:SpecifiedLegalOrganization/ram:TradingBusinessName",
            ubl + "cac:PartyName/cbc:Name",
        ),
        f"{prefix}_legal_id": (
            cii + "ram:SpecifiedLegalOrganization/ram:ID",
            ubl + "cac:PartyLegalEntity/cbc:CompanyID",
        ),
        f"{prefix}_legal_id_scheme": (
            cii + "ram:SpecifiedLegalOrganization/ram:ID/@schemeID",
            ubl + "cac:PartyLegalEntity/cbc:CompanyID/@schemeID",
        ),
        f"{prefix}_vat_number": (
            cii + "ram:SpecifiedTaxRegistration/ram:ID[@schemeID='VA']",
            ubl + UBL_VAT_NUMBER,
        ),
        f"{prefix}_electronic_address": (
            cii + "ram:URIUniversalCommunication/ram:URIID",
            ubl + "cbc:EndpointID",
        ),
        f"{prefix}_electronic_address_scheme": (
            cii + "ram:URIUniversalCommunication/ram:URIID/@schemeID",
            ubl + "cbc:EndpointID/@schemeID",
        ),
        **address(prefix, cii + "ram:PostalTradeAddress/", ubl + "cac:PostalAddress/"),
        f"{prefix}_contact": (
            f"{contact}ram:PersonName | {contact}ram:DepartmentName",
            ubl + "cac:Contact/cbc:Name",
        ),
        f"{prefix}_phone": (
            contact + "ram:TelephoneUniversalCommunication/ram:CompleteNumber",
            ubl + "cac:Contact/cbc:Telephone",
        ),
        f"{prefix}_email": (
            contact + "ram:EmailURIUniversalCommunication/ram:URIID",
            ubl + "cac:Contact/cbc:ElectronicMail",
        ),
    }


HEADER = {
    "invoice_number": ("rsm:ExchangedDocument/ram:ID", "cbc:ID"),
    "invoice_date": ("rsm:ExchangedDocument/ram:IssueDateTime/*", "cbc:IssueDate"),
    "invoice_type": (
        "rsm:ExchangedDocument/ram:TypeCode",
        "cbc:InvoiceTypeCode | cbc:CreditNoteTypeCode",
    ),
    "devise": (SETTLEMENT + "ram:InvoiceCurrencyCode", "cbc:DocumentCurrencyCode"),
    "tax_currency": (SETTLEMENT + "ram:TaxCurrencyCode", "cbc:TaxCurrencyCode"),
    "tax_point_date": (
        SETTLEMENT + "ram:ApplicableTradeTax/ram:TaxPointDate/*",
        "cbc:TaxPointDate",
    ),
    "tax_point_code": (
        SETTLEMENT + "ram:ApplicableTradeTax/ram:DueDateTypeCode",
        "cac:InvoicePeriod/cbc:DescriptionCode",
    ),
    "due_date": (
        SETTLEMENT + "ram:SpecifiedTradePaymentTerms/ram:DueDateDateTime/*",
        "cbc:DueDate | cac:PaymentMeans/cbc:PaymentDueDate",
    ),
    "buyer_reference": (AGREEMENT + "ram:BuyerReference", "cbc:BuyerReference"),
    "project_reference": (
        AGREEMENT + "ram:SpecifiedProcuringProject/ram:ID",
        # Un avoir UBL n'a pas de ProjectReference
        (
            "cac:ProjectReference/cbc:ID"
            " | cac:AdditionalDocumentReference[cbc:DocumentTypeCode='50']/cbc:ID"
        ),
    ),
    "contract_reference": (
        AGREEMENT + "ram:ContractReferencedDocument/ram:IssuerAssignedID",
        "cac:ContractDocumentReference/cbc:ID",
    ),
    "order_reference": (
        AGREEMENT + "ram:BuyerOrderReferencedDocument/ram:IssuerAssignedID",
        "cac:OrderReference/cbc:ID",
    ),
    "sales_order_reference": (
        AGREEMENT + "ram:SellerOrderReferencedDocument/ram:IssuerAssignedID",
        "cac:OrderReference/cbc:SalesOrderID",
    ),
    "receiving_advice_reference": (
        DELIVERY + "ram:ReceivingAdviceReferencedDocument/ram:IssuerAssignedID",
        "cac:ReceiptDocumentReference/cbc:ID",
    ),
    "despatch_advice_reference": (
        DELIVERY + "ram:DespatchAdviceReferencedDocument/ram:IssuerAssignedID",
        "cac:DespatchDocumentReference/cbc:ID",
    ),
    "tender_reference": (
        AGREEMENT + "ram:AdditionalReferencedDocument[ram:TypeCode='50']/ram:IssuerAssignedID",
        "cac:OriginatorDocumentReference/cbc:ID",
    ),
    "invoiced_object": (
        AGREEMENT + "ram:AdditionalReferencedDocument[ram:TypeCode='130']/ram:IssuerAssignedID",
        "cac:AdditionalDocumentReference[cbc:DocumentTypeCode='130']/cbc:ID",
    ),
    "invoiced_object_scheme": (
        AGREEMENT + "ram:AdditionalReferencedDocument[ram:TypeCode='130']/ram:ReferenceTypeCode",
        "cac:AdditionalDocumentReference[cbc:DocumentTypeCode='130']/cbc:ID/@schemeID",
    ),
    "accounting_reference": (
        SETTLEMENT + "ram:ReceivableSpecifiedTradeAccountingAccount/ram:ID",
        "cbc:AccountingCost",
    ),
    "payment_terms": (
        SETTLEMENT + "ram:SpecifiedTradePaymentTerms/ram:Description",
        "cac:PaymentTerms/cbc:Note",
    ),
    "business_process": (
        CONTEXT + "ram:BusinessProcessSpecifiedDocumentContextParameter/ram:ID",
        "cbc:ProfileID",
    ),
    "profile": (
        CONTEXT + "ram:GuidelineSpecifiedDocumentContextParameter/ram:ID",
        "cbc:CustomizationID",
    ),
    **party("seller", CII_SELLER, UBL_SELLER),
    "seller_tax_number": (
        CII_SELLER + "ram:SpecifiedTaxRegistration/ram:ID[@schemeID='FC']",
        UBL_SELLER + "cac:PartyTaxScheme[not(cac:TaxScheme/cbc:ID='VAT')]/cbc:CompanyID",
    ),
    "seller_legal_info": (
        CII_SELLER + "ram:Description",
        UBL_SELLER + "cac:PartyLegalEntity/cbc:CompanyLegalForm",
    ),
    **party("buyer", CII_BUYER, UBL_BUYER),
    "buyer_identifier": (
        f"{CII_BUYER}ram:ID | {CII_BUYER}ram:GlobalID",
        UBL_BUYER + "cac:PartyIdentification/cbc:ID",
    ),
    "buyer_identifier_scheme": (
        CII_BUYER + "ram:GlobalID[not(../ram:ID)]/@schemeID",
        UBL_BUYER + "cac:PartyIdentification/cbc:ID/@schemeID",
    ),
    "payee_name": (CII_PAYEE + "ram:Name", UBL_PAYEE + "cac:PartyName/cbc:Name"),
    "payee_identifier": (
        f"{CII_PAYEE}ram:ID | {CII_PAYEE}ram:GlobalID",
        UBL_PAYEE + UBL_NOT_SEPA,
    ),
    "payee_identifier_scheme": (
        CII_PAYEE + "ram:GlobalID[not(../ram:ID)]/@schemeID",
        UBL_PAYEE + UBL_NOT_SEPA + "/@schemeID",
    ),
    "payee_legal_id": (
        CII_PAYEE + "ram:SpecifiedLegalOrganization/ram:ID",
        UBL_PAYEE + "cac:PartyLegalEntity/cbc:CompanyID",
    ),
    "payee_legal_id_scheme": (
        CII_PAYEE + "ram:SpecifiedLegalOrganization/ram:ID/@schemeID",
        UBL_PAYEE + "cac:PartyLegalEntity/cbc:CompanyID/@schemeID",
    ),
    "tax_representative_name": (
        CII_TAX_REP + "ram:Name",
        UBL_TAX_REP + "cac:PartyName/cbc:Name",
    ),
    "tax_representative_vat_number": (
        CII_TAX_REP + "ram:SpecifiedTaxRegistration/ram:ID[@schemeID='VA']",
        UBL_TAX_REP + UBL_VAT_NUMBER,
    ),
    **address(
        "tax_representative",
        CII_TAX_REP + "ram:PostalTradeAddress/",
        UBL_TAX_REP + "cac:PostalAddress/",
    ),
    "delivery_name": (
        CII_SHIP_TO + "ram:Name",
        "cac:Delivery/cac:DeliveryParty/cac:PartyName/cbc:Name",
    ),
    "delivery_identifier": (
        f"{CII_SHIP_TO}ram:ID | {CII_SHIP_TO}ram:GlobalID",
        "cac:Delivery/cac:DeliveryLocation/cbc:ID",
    ),
    "delivery_identifier_scheme": (
        CII_SHIP_TO + "ram:GlobalID[not(../ram:ID)]/@schemeID",
        "cac:Delivery/cac:DeliveryLocation/cbc:ID/@schemeID",
    ),
    "delivery_date": (
        DELIVERY + "ram:ActualDeliverySupplyChainEvent/ram:OccurrenceDateTime/*",
        "cac:Delivery/cbc:ActualDeliveryDate",
    ),
    "period_start": (
        SETTLEMENT + "ram:BillingSpecifiedPeriod/ram:StartDateTime/*",
        "cac:InvoicePeriod/cbc:StartDate",
    ),
    "period_end": (
        SETTLEMENT + "ram:BillingSpecifiedPeriod/ram:EndDateTime/*",
        "cac:InvoicePeriod/cbc:EndDate",
    ),
    **address(
        "delivery",
        CII_SHIP_TO + "ram:PostalTradeAddress/",
        "cac:Delivery/cac:DeliveryLocation/cac:Address/",
    ),
    "remittance_information": (
        SETTLEMENT + "ram:PaymentReference",
        "cac:PaymentMeans/cbc:PaymentID",
    ),
    "mandate_reference": (
        SETTLEMENT + "ram:SpecifiedTradePaymentTerms/ram:DirectDebitMandateID",
        "cac:PaymentMeans/cac:PaymentMandate/cbc:ID",
    ),
    "creditor_identifier": (
        SETTLEMENT + "ram:CreditorReferenceID",
        f"{UBL_SELLER}{UBL_SEPA} | {UBL_PAYEE}{UBL_SEPA}",
    ),
    "lines_amount": (TOTALS + "ram:LineTotalAmount", UBL_TOTALS + "cbc:LineExtensionAmount"),
    "allowance_amount": (
        TOTALS + "ram:AllowanceTotalAmount",
        UBL_TOTALS + "cbc:AllowanceTotalAmount",
    ),
    "charge_amount": (TOTALS + "ram:ChargeTotalAmount", UBL_TOTALS + "cbc:ChargeTotalAmount"),
    "invoice_amount_without_tax": (
        TOTALS + "ram:TaxBasisTotalAmount",
        UBL_TOTALS + "cbc:TaxExclusiveAmount",
    ),
    "invoice_amount_tax": (
        TOTALS + "ram:TaxTotalAmount"
        "[not(@currencyID) or @currencyID=../../ram:InvoiceCurrencyCode]",
        "cac:TaxTotal/cbc:TaxAmount[@currencyID=/*/cbc:DocumentCurrencyCode]",
    ),
    "invoice_amount_tax_currency": (
        TOTALS + "ram:TaxTotalAmount[@currencyID=../../ram:TaxCurrencyCode]",
        "cac:TaxTotal/cbc:TaxAmount[@currencyID=/*/cbc:TaxCurrencyCode]",
    ),
    "invoice_amount_with_tax": (
        TOTALS + "ram:GrandTotalAmount",
        UBL_TOTALS + "cbc:TaxInclusiveAmount",
    ),
    "prepaid_amount": (TOTALS + "ram:TotalPrepaidAmount", UBL_TOTALS + "cbc:PrepaidAmount"),
    "rounding_amount": (
        TOTALS + "ram:RoundingAmount",
        UBL_TOTALS + "cbc:PayableRoundingAmount",
    ),
    "due_amount": (TOTALS + "ram:DuePayableAmount", UBL_TOTALS + "cbc:PayableAmount"),
}

ALLOWANCE = {
    "is_charge": ("ram:ChargeIndicator/udt:Indicator", "cbc:ChargeIndicator"),
    "net_amount": ("ram:ActualAmount", "cbc:Amount"),
    "base_amount": ("ram:BasisAmount", "cbc:BaseAmount"),
    "percentage": ("ram:CalculationPercent", "cbc:MultiplierFactorNumeric"),
    "reason": ("ram:Reason", "cbc:AllowanceChargeReason"),
    "reason_code": ("ram:ReasonCode", "cbc:AllowanceChargeReasonCode"),
}

# Tables filles de la facture : (emplacement en CII, emplacement en UBL), colonnes
HEADER_GROUPS = {
    ElectronicInvoiceSellerIdentifier: (
        (f"{CII_SELLER}ram:ID | {CII_SELLER}ram:GlobalID", UBL_SELLER + UBL_NOT_SEPA),
        {"identifier": (".", "."), "scheme": ("@schemeID", "@schemeID")},
    ),
    ElectronicInvoiceNote: (
        ("rsm:ExchangedDocument/ram:IncludedNote", "cbc:Note"),
        {
            # En UBL, le code sujet préfixe le texte : #AAB#Pas d'escompte
            "subject_code": (
                "ram:SubjectCode",
                "substring-before(substring-after(self::*[starts-with(., '#')], '#'), '#')",
            ),
            "content": ("ram:Content", "."),
        },
    ),
    ElectronicInvoicePreceding: (
        (
            SETTLEMENT + "ram:InvoiceReferencedDocument",
            "cac:BillingReference/cac:InvoiceDocumentReference",
        ),
        {
            "number": ("ram:IssuerAssignedID", "cbc:ID"),
            "issue_date": ("ram:FormattedIssueDateTime/*", "cbc:IssueDate"),
        },
    ),
    ElectronicInvoicePayment: (
        (SETTLEMENT + "ram:SpecifiedTradeSettlementPaymentMeans", "cac:PaymentMeans"),
        {
            "means_code": ("ram:TypeCode", "cbc:PaymentMeansCode"),
            "means_text": ("ram:Information", "cbc:PaymentMeansCode/@name"),
            "account": (
                (
                    "ram:PayeePartyCreditorFinancialAccount/ram:IBANID"
                    " | ram:PayeePartyCreditorFinancialAccount/ram:ProprietaryID"
                ),
                "cac:PayeeFinancialAccount/cbc:ID",
            ),
            "account_name": (
                "ram:PayeePartyCreditorFinancialAccount/ram:AccountName",
                "cac:PayeeFinancialAccount/cbc:Name",
            ),
            "bic": (
                "ram:PayeeSpecifiedCreditorFinancialInstitution/ram:BICID",
                "cac:PayeeFinancialAccount/cac:FinancialInstitutionBranch/cbc:ID",
            ),
            "card_number": (
                "ram:ApplicableTradeSettlementFinancialCard/ram:ID",
                "cac:CardAccount/cbc:PrimaryAccountNumberID",
            ),
            "card_holder": (
                "ram:ApplicableTradeSettlementFinancialCard/ram:CardholderName",
                "cac:CardAccount/cbc:HolderName",
            ),
            "debited_account": (
                "ram:PayerPartyDebtorFinancialAccount/ram:IBANID",
                "cac:PaymentMandate/cac:PayerFinancialAccount/cbc:ID",
            ),
        },
    ),
    ElectronicInvoiceVat: (
        (SETTLEMENT + "ram:ApplicableTradeTax", "cac:TaxTotal/cac:TaxSubtotal"),
        {
            "taxable_amount": ("ram:BasisAmount", "cbc:TaxableAmount"),
            "tax_amount": ("ram:CalculatedAmount", "cbc:TaxAmount"),
            "category": ("ram:CategoryCode", "cac:TaxCategory/cbc:ID"),
            "rate": ("ram:RateApplicablePercent", "cac:TaxCategory/cbc:Percent"),
            "exemption_reason": (
                "ram:ExemptionReason",
                "cac:TaxCategory/cbc:TaxExemptionReason",
            ),
            "exemption_reason_code": (
                "ram:ExemptionReasonCode",
                "cac:TaxCategory/cbc:TaxExemptionReasonCode",
            ),
        },
    ),
    ElectronicInvoiceDocument: (
        (
            # 50 et 130 : appel d'offres (projet en UBL) et objet facturé, dans l'entête
            AGREEMENT + "ram:AdditionalReferencedDocument"
            "[not(ram:TypeCode='50' or ram:TypeCode='130')]",
            (
                "cac:AdditionalDocumentReference"
                "[not(cbc:DocumentTypeCode='50' or cbc:DocumentTypeCode='130')]"
            ),
        ),
        {
            "reference": ("ram:IssuerAssignedID", "cbc:ID"),
            "description": ("ram:Name", "cbc:DocumentDescription"),
            "url": ("ram:URIID", "cac:Attachment/cac:ExternalReference/cbc:URI"),
            "mime_code": (
                "ram:AttachmentBinaryObject/@mimeCode",
                "cac:Attachment/cbc:EmbeddedDocumentBinaryObject/@mimeCode",
            ),
            "file_name": (
                "ram:AttachmentBinaryObject/@filename",
                "cac:Attachment/cbc:EmbeddedDocumentBinaryObject/@filename",
            ),
        },
    ),
    ElectronicInvoiceAllowance: (
        (SETTLEMENT + "ram:SpecifiedTradeAllowanceCharge", "cac:AllowanceCharge"),
        {
            **ALLOWANCE,
            "vat_category": ("ram:CategoryTradeTax/ram:CategoryCode", "cac:TaxCategory/cbc:ID"),
            "vat_rate": (
                "ram:CategoryTradeTax/ram:RateApplicablePercent",
                "cac:TaxCategory/cbc:Percent",
            ),
        },
    ),
}

LINES = (
    TRANSACTION + "ram:IncludedSupplyChainTradeLineItem",
    "cac:InvoiceLine | cac:CreditNoteLine",
)
PRODUCT = "ram:SpecifiedTradeProduct/"
LINE_AGREEMENT = "ram:SpecifiedLineTradeAgreement/"
LINE_SETTLEMENT = "ram:SpecifiedLineTradeSettlement/"

LINE = {
    "line_number": ("ram:AssociatedDocumentLineDocument/ram:LineID", "cbc:ID"),
    "note": (
        "ram:AssociatedDocumentLineDocument/ram:IncludedNote/ram:Content",
        "cbc:Note",
    ),
    "invoiced_object": (
        LINE_SETTLEMENT
        + "ram:AdditionalReferencedDocument[ram:TypeCode='130']/ram:IssuerAssignedID",
        "cac:DocumentReference[cbc:DocumentTypeCode='130']/cbc:ID",
    ),
    "invoiced_object_scheme": (
        LINE_SETTLEMENT
        + "ram:AdditionalReferencedDocument[ram:TypeCode='130']/ram:ReferenceTypeCode",
        "cac:DocumentReference[cbc:DocumentTypeCode='130']/cbc:ID/@schemeID",
    ),
    "qty": (
        "ram:SpecifiedLineTradeDelivery/ram:BilledQuantity",
        "cbc:InvoicedQuantity | cbc:CreditedQuantity",
    ),
    "unit_code": (
        "ram:SpecifiedLineTradeDelivery/ram:BilledQuantity/@unitCode",
        "cbc:InvoicedQuantity/@unitCode | cbc:CreditedQuantity/@unitCode",
    ),
    "net_amount": (
        LINE_SETTLEMENT + "ram:SpecifiedTradeSettlementLineMonetarySummation/ram:LineTotalAmount",
        "cbc:LineExtensionAmount",
    ),
    "order_line_reference": (
        LINE_AGREEMENT + "ram:BuyerOrderReferencedDocument/ram:LineID",
        "cac:OrderLineReference/cbc:LineID",
    ),
    "accounting_reference": (
        LINE_SETTLEMENT + "ram:ReceivableSpecifiedTradeAccountingAccount/ram:ID",
        "cbc:AccountingCost",
    ),
    "period_start": (
        LINE_SETTLEMENT + "ram:BillingSpecifiedPeriod/ram:StartDateTime/*",
        "cac:InvoicePeriod/cbc:StartDate",
    ),
    "period_end": (
        LINE_SETTLEMENT + "ram:BillingSpecifiedPeriod/ram:EndDateTime/*",
        "cac:InvoicePeriod/cbc:EndDate",
    ),
    "net_unit_price": (
        LINE_AGREEMENT + "ram:NetPriceProductTradePrice/ram:ChargeAmount",
        "cac:Price/cbc:PriceAmount",
    ),
    "price_discount": (
        LINE_AGREEMENT
        + "ram:GrossPriceProductTradePrice/ram:AppliedTradeAllowanceCharge/ram:ActualAmount",
        "cac:Price/cac:AllowanceCharge/cbc:Amount",
    ),
    "gross_unit_price": (
        LINE_AGREEMENT + "ram:GrossPriceProductTradePrice/ram:ChargeAmount",
        "cac:Price/cac:AllowanceCharge/cbc:BaseAmount",
    ),
    "price_base_qty": (
        LINE_AGREEMENT + "ram:NetPriceProductTradePrice/ram:BasisQuantity",
        "cac:Price/cbc:BaseQuantity",
    ),
    "price_base_unit_code": (
        LINE_AGREEMENT + "ram:NetPriceProductTradePrice/ram:BasisQuantity/@unitCode",
        "cac:Price/cbc:BaseQuantity/@unitCode",
    ),
    "vat_category": (
        LINE_SETTLEMENT + "ram:ApplicableTradeTax/ram:CategoryCode",
        "cac:Item/cac:ClassifiedTaxCategory/cbc:ID",
    ),
    "vat_rate": (
        LINE_SETTLEMENT + "ram:ApplicableTradeTax/ram:RateApplicablePercent",
        "cac:Item/cac:ClassifiedTaxCategory/cbc:Percent",
    ),
    "libelle": (PRODUCT + "ram:Name", "cac:Item/cbc:Name"),
    "description": (PRODUCT + "ram:Description", "cac:Item/cbc:Description"),
    "reference_article": (
        PRODUCT + "ram:SellerAssignedID",
        "cac:Item/cac:SellersItemIdentification/cbc:ID",
    ),
    "buyer_reference": (
        PRODUCT + "ram:BuyerAssignedID",
        "cac:Item/cac:BuyersItemIdentification/cbc:ID",
    ),
    "ean_code": (
        PRODUCT + "ram:GlobalID",
        "cac:Item/cac:StandardItemIdentification/cbc:ID",
    ),
    "ean_code_scheme": (
        PRODUCT + "ram:GlobalID/@schemeID",
        "cac:Item/cac:StandardItemIdentification/cbc:ID/@schemeID",
    ),
    "origin_country": (
        PRODUCT + "ram:OriginTradeCountry/ram:ID",
        "cac:Item/cac:OriginCountry/cbc:IdentificationCode",
    ),
}

# Tables filles des lignes : (emplacement en CII, emplacement en UBL), colonnes
LINE_GROUPS = {
    ElectronicInvoiceLineClassification: (
        (
            PRODUCT + "ram:DesignatedProductClassification/ram:ClassCode",
            "cac:Item/cac:CommodityClassification/cbc:ItemClassificationCode",
        ),
        {
            "code": (".", "."),
            "scheme": ("@listID", "@listID"),
            "version": ("@listVersionID", "@listVersionID"),
        },
    ),
    ElectronicInvoiceLineAttribute: (
        (
            PRODUCT + "ram:ApplicableProductCharacteristic",
            "cac:Item/cac:AdditionalItemProperty",
        ),
        {"name": ("ram:Description", "cbc:Name"), "value": ("ram:Value", "cbc:Value")},
    ),
    ElectronicInvoiceLineAllowance: (
        (LINE_SETTLEMENT + "ram:SpecifiedTradeAllowanceCharge", "cac:AllowanceCharge"),
        ALLOWANCE,
    ),
}
