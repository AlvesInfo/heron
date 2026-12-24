select
    "third_party_num",
    case
        when "purchase_invoice" = true and "sale_invoice" = true then 'AC/VE'
        when "purchase_invoice" = true then 'AC'
        when "sale_invoice" = true then 'VE'
    end as "achat_vente",
    coalesce("supplier", 'INCONNU') as "supplier",
    "invoice_amount_without_tax" as "invoice_amount_without_tax",
    "invoice_amount_with_tax" as "invoice_amount_with_tax",
    "qty_invoices" as "qty_invoices",
    "invoice_month",
    '' as "sep",
    coalesce("statement_without_tax", 0) as "amount_invoice_ht",
    coalesce("statement_with_tax", 0) as "amount_invoice_ttc",
    '' as "sep_delta",
    "invoice_amount_without_tax" - coalesce("statement_without_tax", 0) as "delta_ht",
    "invoice_amount_with_tax" - coalesce("statement_with_tax", 0) as "delta_ttc",
    "comment",
    "net_amount" as "net_amount",
    case
	    when "net_amount" != "invoice_amount_without_tax" then true
	    else false
	end as "error",
    "uuid_identification",
    (
        "third_party_num"
        || '||' ||
        coalesce("supplier", '')
        || '||' ||
        "invoice_month"
        || '||' ||
        "flow_name"
    ) as "enc_param",
    "pk",
    (
        '{"third_party_num": "'
        || "third_party_num" ||
        '", "supplier": "'
        || coalesce("supplier", '') ||
        '", "invoice_month": "'
        || "invoice_month" ||
        '", "delete": "'
        || 'false' ||
        '"}'
    )::json as "str_json",
    "cct_error" as "cct_error",
    case when "uuid_control" isnull then 0 else 1 end "have_control",
    "origin",
    "icon",
    ('Source : ' || "origin_name") as "data_content",
    "validation",
    "uuid_control"
from (
    -- Une ligne par groupe : le relevé et l'icône ne sont joints qu'ensuite, sur peu de lignes
    select
        "groupes".*,
        "ec"."statement_without_tax",
        "ec"."statement_with_tax",
        "ec"."comment",
        "ec"."uuid_identification",
        "ec"."id" as "pk",
        "ec"."uuid_identification" as "uuid_control",
        "ec"."valid" as "validation",
        case when "groupes"."origin_id" isnull then 'question circle' else "pic"."icon" end as "icon",
        coalesce("groupes"."origin_id", 0) as "origin",
        case
            when "groupes"."origin_id" isnull then 'INCONNUE' else "pic"."origin_name"
        end as "origin_name"
    from (
        select
            "supplier",
            "invoice_month",
            "third_party_num",
            "purchase_invoice",
            "sale_invoice",
            "flow_name",
            "origin" as "origin_id",
            "uuid_control" as "control_id",
            sum("net_amount") as "net_amount",
            sum("invoice_amount_without_tax") as "invoice_amount_without_tax",
            sum("invoice_amount_with_tax") as "invoice_amount_with_tax",
            count(*) as "qty_invoices",
            sum("cct_error") as "cct_error"
        from (
            -- Une ligne par facture : ses totaux sont répétés sur chacune de ses lignes
            select
                "supplier",
                "invoice_number",
                "invoice_amount_without_tax",
                "invoice_amount_with_tax",
                "invoice_month",
                "third_party_num",
                "purchase_invoice",
                "sale_invoice",
                "flow_name",
                "origin",
                "uuid_control",
                sum("net_amount") as "net_amount",
                count(*) filter (where "cct_uuid_identification" is null) as "cct_error"
            from "edi_ediimport"
            where ("delete" = false or "delete" isnull)
              and "valid" = true
            group by "supplier",
                     "invoice_number",
                     "invoice_amount_without_tax",
                     "invoice_amount_with_tax",
                     "invoice_month",
                     "third_party_num",
                     "purchase_invoice",
                     "sale_invoice",
                     "flow_name",
                     "origin",
                     "uuid_control",
                     "is_multi_store"
        ) "factures"
        group by "supplier",
                 "invoice_month",
                 "third_party_num",
                 "purchase_invoice",
                 "sale_invoice",
                 "flow_name",
                 "origin",
                 "uuid_control"
    ) "groupes"
    left join "edi_ediimportcontrol" "ec"
    on "groupes"."control_id" = "ec"."uuid_identification"
    left join "parameters_iconoriginchoice" "pic"
    on "groupes"."origin_id" = "pic"."origin"
) edi
order by third_party_num,
         "supplier",
         "invoice_month"
