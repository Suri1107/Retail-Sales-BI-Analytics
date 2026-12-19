-- Migration 009: Provision and activate all 5 regional tenants alongside TENANT_DEFAULT.
-- Preserves existing TENANT_DEFAULT, Bronze/Silver records, baseline Gold views, and user accounts.
USE retail_sales_db;

INSERT INTO app_tenants (tenant_id, tenant_name, company_registration, is_active)
VALUES
    ('TENANT_APAC', 'Asia-Pacific Retail Division', 'REG-APAC-2026-001', TRUE),
    ('TENANT_EUR', 'European Retail Division', 'REG-EUR-2026-001', TRUE),
    ('TENANT_US', 'North American Operations', 'REG-US-2026-001', TRUE),
    ('TENANT_SA', 'South American Operations', 'REG-SA-2026-001', TRUE),
    ('TENANT_MEA', 'Middle East & Africa Division', 'REG-MEA-2026-001', TRUE)
ON DUPLICATE KEY UPDATE
    tenant_name = VALUES(tenant_name),
    company_registration = VALUES(company_registration),
    is_active = TRUE;

INSERT IGNORE INTO app_tenant_settings (tenant_id, default_currency, timezone, retention_days, max_upload_mb, settings_json)
VALUES
    ('TENANT_APAC', 'INR', 'Asia/Kolkata', 365, 100, JSON_OBJECT('region', 'Asia-Pacific')),
    ('TENANT_EUR', 'EUR', 'Europe/London', 365, 100, JSON_OBJECT('region', 'Europe')),
    ('TENANT_US', 'USD', 'America/New_York', 365, 100, JSON_OBJECT('region', 'North America')),
    ('TENANT_SA', 'BRL', 'America/Sao_Paulo', 365, 100, JSON_OBJECT('region', 'South America')),
    ('TENANT_MEA', 'AED', 'Asia/Dubai', 365, 100, JSON_OBJECT('region', 'Middle East & Africa'));
