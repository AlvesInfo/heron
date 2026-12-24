-- INDEX DE PERFORMANCE HERON (audit du 2026-12-24)
--
-- À LIRE AVANT DE LANCER
--   * D'abord en formation, puis en production, en dehors de la facturation et des imports.
--   * Une instruction à la fois, en autocommit : CONCURRENTLY refuse d'être dans une transaction.
--     Les écrans restent utilisables pendant la création.
--   * Les temps « avant » sont mesurés sur la base de formation (copie de la production).
--     Le changement de plan a été vérifié sur une base locale de 2,5 M de lignes.

set statement_timeout = 0;
set maintenance_work_mem = '1GB';


-- ============================================================================
-- 1. INDEX À POSER
-- ============================================================================

-- 1.1 Contrôle des doublons : année / fournisseur / n° de facture
--     apps/edi/bin/duplicates_check.py, apps/edi/sql_files/sql_checks.py
--     et la première page de l'écran de réaffectation des factures.
--     Avant : 2,5 s par facture nouvelle d'un gros fournisseur (BBGR).
create index concurrently if not exists idx_commondetails_tiers_facture_annee
    on invoices_invoicecommondetails (third_party_num, invoice_number, invoice_year);

-- 1.2 Dernier identifiant BBGR déjà intégré : max(bi_id) par flux
--     apps/edi/bin/bbgr_002_statment.py à bbgr_005_receptions.py.
--     Avant : 1,8 s par flux. Sert aussi au rapport des abonnements (filtre sur flow_name).
create index concurrently if not exists idx_commondetails_flow_bi_id
    on invoices_invoicecommondetails (flow_name, bi_id);

-- 1.3 Lignes non finalisées (suppression avant une nouvelle génération, mises à jour, finalisation)
--     apps/invoices/bin/invoices_insertions.py, apps/invoices/bin/finalize.py,
--     apps/invoices/sql_files/sql_invoices_insertions.py.
--     Avant : 1,8 s + 3,3 s + 4,5 s à chaque passage.
--     Index partiels : ils ne contiennent que les lignes du mois en cours.
create index concurrently if not exists idx_commondetails_non_final
    on invoices_invoicecommondetails (id) where final is null or final = false;

create index concurrently if not exists idx_invoicedetail_non_final
    on invoices_invoicedetail (id) where final is null or final = false;

create index concurrently if not exists idx_saleinvoicedetail_non_final
    on invoices_saleinvoicedetail (id) where final is null or final = false;

-- 1.4 Export des achats : famille et rayon Cosium par code EAN (calculé deux fois par export)
--     apps/invoices/sql_files/sql_export_achats.sql
--     Avant : 4,3 s par calcul.
create index concurrently if not exists idx_ventescosium_ean_famille_rayon
    on compta_ventescosium (code_ean, famille_cosium, rayon_cosium);

analyze invoices_invoicecommondetails;
analyze invoices_invoicedetail;
analyze invoices_saleinvoicedetail;
analyze compta_ventescosium;


-- ============================================================================
-- 2. CONTRÔLE : doit ne renvoyer aucune ligne
--    Un index listé ici est resté incomplet (création interrompue) :
--    drop index concurrently <nom>; puis relancer sa création.
-- ============================================================================
select indexrelid::regclass as index_incomplet from pg_index where not indisvalid;


-- ============================================================================
-- 3. INDEX EN DOUBLE À SUPPRIMER (environ 1 Go)
--    Chacun a un jumeau strictement identique, conservé. Les supprimer accélère les
--    insertions. Aucun de ces noms n'est connu de Django : pas de migration à prévoir.
-- ============================================================================

-- 3.1 À lancer d'abord : les 6 index conservés doivent tous ressortir, valides.
--     S'il en manque un, ne pas supprimer les doublons correspondants.
select c.relname as index_conserve, i.indisvalid as valide, pg_get_indexdef(c.oid) as definition
  from pg_class c
  join pg_index i on i.indexrelid = c.oid
 where c.relname in (
    'invoices_invoiceserials_import_uuid_identification_key',
    'invoices_saleinvoicedetail_import_uuid_identification_key',
    'invoices_saleinvoicedetail_uuid_invoice_fa733967',
    'idx_invoicedetail_flow_uuid',
    'invoices_invoice_uuid_identification_key',
    'idx_ventescosium_date_vente'
 );

-- 3.2 Suppressions
-- invoices_invoicecommondetails (import_uuid_identification) : posé 4 fois, 283 Mo chacun
drop index concurrently if exists idx_invoicecommondetails_import_uuid;
drop index concurrently if exists idx_invoice_common_import;

-- invoices_saleinvoicedetail (import_uuid_identification) : 251 Mo
drop index concurrently if exists idx_saleinvoicedetail_import_uuid;

-- invoices_saleinvoicedetail (uuid_invoice) : 59 Mo
drop index concurrently if exists idx_saleinvoicedetail_uuid_invoice;

-- invoices_invoicedetail (flow_name, uuid_invoice) : posé 3 fois, 69 Mo chacun
drop index concurrently if exists idx_invoice_detail_flow;
drop index concurrently if exists idx_invoicedetail_flow_bi;

-- invoices_invoice (uuid_identification) : 11 Mo
drop index concurrently if exists idx_invoice_uuid_bi;

-- compta_ventescosium (date_vente) : 33 Mo
drop index concurrently if exists idx_ventescosium_date;
