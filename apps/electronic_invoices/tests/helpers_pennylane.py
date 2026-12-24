"""Factures d'essai et API Pennylane simulée"""

import io
import json

import requests
from PyPDF2 import PdfWriter

from apps.electronic_invoices.bin.api_pennylane import INVOICES_URL
from apps.electronic_invoices.parameters.columns_electronic_invoices import NAMESPACES

FILES_HOST = "https://fichiers.example.com/"


def ubl(number="F-1", root="Invoice", siren="123456789", extra=""):
    """Facture ou avoir UBL"""
    code, line, qty = {
        "Invoice": ("Invoice", "InvoiceLine", "InvoicedQuantity"),
        "CreditNote": ("CreditNote", "CreditNoteLine", "CreditedQuantity"),
    }[root]
    type_code = "380" if root == "Invoice" else "381"

    return f"""<?xml version="1.0" encoding="UTF-8"?>
<{root} xmlns="urn:oasis:names:specification:ubl:schema:xsd:{root}-2"
 xmlns:cac="{NAMESPACES["cac"]}" xmlns:cbc="{NAMESPACES["cbc"]}">
<cbc:ID>{number}</cbc:ID><cbc:IssueDate>2026-09-15</cbc:IssueDate>
<cbc:{code}TypeCode>{type_code}</cbc:{code}TypeCode>
<cbc:Note>#AAB#Pas d'escompte</cbc:Note>
<cbc:DocumentCurrencyCode>EUR</cbc:DocumentCurrencyCode>{extra}
<cac:AccountingSupplierParty><cac:Party>
<cac:PartyIdentification><cbc:ID schemeID="SEPA">FR00ZZZ123</cbc:ID></cac:PartyIdentification>
<cac:PartyLegalEntity><cbc:RegistrationName>Étui &amp; Cie</cbc:RegistrationName>
<cbc:CompanyID schemeID="0002">{siren}</cbc:CompanyID></cac:PartyLegalEntity>
</cac:Party></cac:AccountingSupplierParty>
<cac:TaxTotal><cbc:TaxAmount currencyID="EUR">20.00</cbc:TaxAmount>
<cac:TaxSubtotal><cbc:TaxableAmount currencyID="EUR">100.00</cbc:TaxableAmount>
<cbc:TaxAmount currencyID="EUR">20.00</cbc:TaxAmount>
<cac:TaxCategory><cbc:ID>S</cbc:ID><cbc:Percent>20</cbc:Percent></cac:TaxCategory>
</cac:TaxSubtotal></cac:TaxTotal>
<cac:LegalMonetaryTotal><cbc:TaxExclusiveAmount currencyID="EUR">100.00</cbc:TaxExclusiveAmount>
<cbc:TaxInclusiveAmount currencyID="EUR">120.00</cbc:TaxInclusiveAmount></cac:LegalMonetaryTotal>
<cac:{line}><cbc:ID>1</cbc:ID><cbc:{qty} unitCode="C62">4</cbc:{qty}>
<cbc:LineExtensionAmount currencyID="EUR">100.00</cbc:LineExtensionAmount>
<cac:AllowanceCharge><cbc:ChargeIndicator>false</cbc:ChargeIndicator>
<cbc:Amount currencyID="EUR">5.00</cbc:Amount></cac:AllowanceCharge>
<cac:Item><cbc:Name>Monture</cbc:Name>
<cac:AdditionalItemProperty><cbc:Name>Couleur</cbc:Name><cbc:Value>Noir</cbc:Value>
</cac:AdditionalItemProperty></cac:Item>
<cac:Price><cbc:PriceAmount currencyID="EUR">26.25</cbc:PriceAmount></cac:Price></cac:{line}>
</{root}>""".encode()


def cii(number="C-1"):
    """Facture CII sans aucun élément facultatif, ni ligne (profil MINIMUM)"""
    return f"""<rsm:CrossIndustryInvoice xmlns:rsm="{NAMESPACES["rsm"]}"
 xmlns:ram="{NAMESPACES["ram"]}" xmlns:udt="{NAMESPACES["udt"]}">
<rsm:ExchangedDocument><ram:ID>{number}</ram:ID><ram:TypeCode>380</ram:TypeCode>
<ram:IssueDateTime><udt:DateTimeString format="102">20260915</udt:DateTimeString>
</ram:IssueDateTime></rsm:ExchangedDocument>
<rsm:SupplyChainTradeTransaction>
<ram:ApplicableHeaderTradeAgreement><ram:SellerTradeParty><ram:Name>Verres SA</ram:Name>
<ram:SpecifiedTaxRegistration><ram:ID schemeID="VA">FR12987654321</ram:ID>
</ram:SpecifiedTaxRegistration></ram:SellerTradeParty></ram:ApplicableHeaderTradeAgreement>
<ram:ApplicableHeaderTradeSettlement><ram:InvoiceCurrencyCode>EUR</ram:InvoiceCurrencyCode>
<ram:SpecifiedTradeSettlementHeaderMonetarySummation>
<ram:TaxBasisTotalAmount>0.00</ram:TaxBasisTotalAmount>
<ram:TaxTotalAmount currencyID="EUR">0.00</ram:TaxTotalAmount>
<ram:GrandTotalAmount>0.00</ram:GrandTotalAmount>
</ram:SpecifiedTradeSettlementHeaderMonetarySummation></ram:ApplicableHeaderTradeSettlement>
</rsm:SupplyChainTradeTransaction></rsm:CrossIndustryInvoice>""".encode()


def pdf(attachments=()):
    """PDF avec ses pièces jointes"""
    writer = PdfWriter()
    writer.add_blank_page(100, 100)

    for name, content in attachments:
        writer.add_attachment(name, content)

    file = io.BytesIO()
    writer.write(file)
    return file.getvalue()


class FakePennylane:
    """Remplace requests.Session.get : une page par liste de factures, puis les fichiers"""

    def __init__(self):
        self.pages, self.files, self.calls, self.status = [[]], {}, [], {}

    def add(self, pennylane_id, content, page=0, **values):
        """Ajoute une facture à la liste"""
        url = f"{FILES_HOST}{pennylane_id}"
        self.files[url] = content
        self.pages[page].append(
            {
                "id": pennylane_id,
                "invoice_number": f"<b>{pennylane_id}</b>",
                "source_file_url": url,
                "public_file_url": url,
                "e_invoicing": None,
                **values,
            }
        )

    def get(self, url, params=None, headers=None, timeout=None):
        """Réponse de l'API ou de l'hébergeur des fichiers"""
        self.calls.append((url, headers))
        response = requests.Response()
        response.status_code = self.status.get(url, 200)
        response.url = url

        if url == INVOICES_URL:
            page = int(params.get("cursor", 0))
            after_id = json.loads(params.get("filter", '[{"value": 0}]'))[0]["value"]
            has_more = page + 1 < len(self.pages)
            response.json = lambda: {
                "items": [item for item in self.pages[page] if item["id"] > after_id],
                "has_more": has_more,
                "next_cursor": str(page + 1) if has_more else None,
            }
        else:
            response._content = self.files[url]

        return response
