-- ====================================================================
-- Retail Sales & Business Intelligence Analytics Database Schema
-- Database: retail_bi
-- Table: retail_transactions
-- ====================================================================

-- 1. Create the Database if it does not already exist
CREATE DATABASE IF NOT EXISTS retail_bi
CHARACTER SET utf8mb4 
COLLATE utf8mb4_unicode_ci;

USE retail_bi;

-- 2. Create the Cleaned Transactions Table
-- Designed for high analytical query performance with optimized data types
DROP TABLE IF EXISTS retail_transactions;

CREATE TABLE retail_transactions (
    -- Auto-incrementing surrogate primary key for clean relational integrity
    transaction_id INT AUTO_INCREMENT PRIMARY KEY,
    
    -- Transaction Identifiers
    invoice_no VARCHAR(20) NOT NULL,
    stock_code VARCHAR(20) NOT NULL,
    description VARCHAR(255) NOT NULL,
    
    -- Transaction Quantities & Values
    quantity INT NOT NULL,
    invoice_date DATETIME NOT NULL,
    unit_price DECIMAL(10, 2) NOT NULL,
    total_amount DECIMAL(12, 2) NOT NULL,
    
    -- Customer & Geographical Dimensions
    customer_id INT NULL,  -- NULL represents Guest Checkouts
    country VARCHAR(50) NOT NULL,
    
    -- Business Flags & Engineered Time Features
    is_cancelled BOOLEAN NOT NULL DEFAULT FALSE,
    invoice_year INT NOT NULL,
    invoice_month INT NOT NULL,
    year_month VARCHAR(7) NOT NULL,      -- e.g. '2011-01'
    day_of_week VARCHAR(15) NOT NULL,     -- e.g. 'Monday'
    invoice_hour INT NOT NULL,
    
    -- Indexes to drastically accelerate Power BI / SQL analytical aggregations
    INDEX idx_invoice_date (invoice_date),
    INDEX idx_year_month (year_month),
    INDEX idx_customer (customer_id),
    INDEX idx_stock_code (stock_code),
    INDEX idx_country (country),
    INDEX idx_is_cancelled (is_cancelled)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

