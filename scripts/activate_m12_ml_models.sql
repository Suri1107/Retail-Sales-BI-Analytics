-- ==============================================================================
-- Script: scripts/activate_m12_ml_models.sql
-- Purpose: Activate trained M12 ML models MDL_PURC_066F4C22AE (Propensity, ROC-AUC=0.7442)
--          and MDL_PROD_289B3943D6 (Basket CF, NDCG@5=0.1587) for TENANT_DEFAULT.
-- Target Database: retail_sales_db (MySQL 8.4 LTS)
-- ==============================================================================

USE retail_sales_db;

-- Deactivate prior active models for these two domains on TENANT_DEFAULT
UPDATE ml_model_registry
SET is_active = FALSE,
    training_status = CASE WHEN training_status = 'ACTIVE' THEN 'ARCHIVED' ELSE training_status END
WHERE tenant_id = 'TENANT_DEFAULT'
  AND model_name IN ('PURCHASE_PROPENSITY', 'PRODUCT_RECOMMENDATION')
  AND model_version_id NOT IN ('MDL_PURC_066F4C22AE', 'MDL_PROD_289B3943D6');

-- Activate MDL_PURC_066F4C22AE (Customer Propensity, ROC-AUC=0.7442)
UPDATE ml_model_registry
SET is_active = TRUE,
    training_status = 'ACTIVE'
WHERE model_version_id = 'MDL_PURC_066F4C22AE';

-- Activate MDL_PROD_289B3943D6 (Basket CF, NDCG@5=0.1587)
UPDATE ml_model_registry
SET is_active = TRUE,
    training_status = 'ACTIVE'
WHERE model_version_id = 'MDL_PROD_289B3943D6';

-- ==============================================================================
-- ROLLBACK (uncomment to revert activation):
-- UPDATE ml_model_registry
-- SET is_active = FALSE, training_status = 'REGISTERED'
-- WHERE model_version_id IN ('MDL_PURC_066F4C22AE', 'MDL_PROD_289B3943D6');
-- ==============================================================================
