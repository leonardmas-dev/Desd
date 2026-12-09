-- Bristol Regional Food Network - Use Case 1 Database Schema
CREATE DATABASE IF NOT EXISTS brfn_db
  CHARACTER SET utf8mb4
  COLLATE utf8mb4_unicode_ci;

USE brfn_db;

-- 1. Producers
CREATE TABLE producers (
    producer_id     VARCHAR(50)  PRIMARY KEY,
    business_name   VARCHAR(150) NOT NULL,
    contact_email   VARCHAR(255) NOT NULL UNIQUE,
    farm_origin     VARCHAR(150) NOT NULL,
    postcode        VARCHAR(12)  NULL,
    created_at      TIMESTAMP    NOT NULL DEFAULT CURRENT_TIMESTAMP
);

-- 2. Product Categories (3NF lookup table)
CREATE TABLE categories (
    category_id     INT          AUTO_INCREMENT PRIMARY KEY,
    category_name   VARCHAR(50)  NOT NULL UNIQUE
);

-- 3. Products (Catalogue & Live Inventory State)
CREATE TABLE products (
    product_id            VARCHAR(50)   PRIMARY KEY,
    producer_id           VARCHAR(50)   NOT NULL,
    category_id           INT           NOT NULL,
    product_name          VARCHAR(150)  NOT NULL,
    description           TEXT          NOT NULL,
    product_price         DECIMAL(10,2) NOT NULL,
    stock_quantity        INT           NOT NULL DEFAULT 0,
    available_start       DATE          NOT NULL,
    available_end         DATE          NOT NULL,
    harvest_date          DATE          NULL,
    best_before_date      DATE          NULL,
    product_origin        VARCHAR(150)  NOT NULL,
    product_allergen      VARCHAR(255)  NULL,
    hygiene_confirmed     BOOLEAN       NOT NULL DEFAULT FALSE,
    organic_claimed       BOOLEAN       NOT NULL DEFAULT FALSE,
    organic_cert_num      VARCHAR(100)  NULL,
    organic_badge         BOOLEAN       NOT NULL DEFAULT FALSE,
    published             BOOLEAN       NOT NULL DEFAULT FALSE,
    inventory_initialised BOOLEAN       NOT NULL DEFAULT FALSE,
    available             BOOLEAN       NOT NULL DEFAULT FALSE,
    catalogue_status      ENUM('ACTIVE', 'UNAVAILABLE_OUT_OF_STOCK', 'UNAVAILABLE_OFF_SEASON')
                          NOT NULL DEFAULT 'UNAVAILABLE_OFF_SEASON',
    created_at            TIMESTAMP     NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at            TIMESTAMP     NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,

    CONSTRAINT fk_products_producer FOREIGN KEY (producer_id) REFERENCES producers(producer_id),
    CONSTRAINT fk_products_category FOREIGN KEY (category_id) REFERENCES categories(category_id),
    CONSTRAINT chk_product_price    CHECK (product_price >= 0),
    CONSTRAINT chk_stock_quantity   CHECK (stock_quantity >= 0),
    CONSTRAINT chk_avail_dates      CHECK (available_end >= available_start),
    CONSTRAINT chk_freshness_dates  CHECK (best_before_date IS NULL OR harvest_date IS NULL OR best_before_date >= harvest_date)
);

-- 4. Product Submissions (Validation Workflow & Correction Loop)
CREATE TABLE product_submissions (
    submission_id          VARCHAR(100) PRIMARY KEY,
    product_id             VARCHAR(50)  NOT NULL,
    producer_id            VARCHAR(50)  NOT NULL,
    status                 ENUM('SUBMITTED', 'CORRECTION_REQUESTED', 'CERTIFICATION_PENDING', 'PUBLISHED', 'REJECTED')
                           NOT NULL DEFAULT 'SUBMITTED',
    validation_passed      BOOLEAN      NOT NULL DEFAULT FALSE,
    validation_message     TEXT         NULL,
    certification_failures INT          NOT NULL DEFAULT 0,
    submitted_at           TIMESTAMP    NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at             TIMESTAMP    NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,

    CONSTRAINT fk_submissions_product  FOREIGN KEY (product_id)  REFERENCES products(product_id),
    CONSTRAINT fk_submissions_producer FOREIGN KEY (producer_id) REFERENCES producers(producer_id),
    CONSTRAINT chk_cert_failures       CHECK (certification_failures >= 0)
);

-- 5. Organic Certification Verifications & Manual Admin Reviews
CREATE TABLE certification_verifications (
    verification_id      INT          AUTO_INCREMENT PRIMARY KEY,
    submission_id        VARCHAR(100) NOT NULL,
    organic_cert_num     VARCHAR(100) NOT NULL,
    attempt_number       INT          NOT NULL DEFAULT 1,
    certification_result ENUM('valid', 'invalid', 'unavailable', 'unexpected') NOT NULL,
    review_approved      BOOLEAN      NULL,
    cert_rev_notes       TEXT         NULL,
    checked_at           TIMESTAMP    NOT NULL DEFAULT CURRENT_TIMESTAMP,

    CONSTRAINT fk_cert_submission FOREIGN KEY (submission_id) REFERENCES product_submissions(submission_id),
    CONSTRAINT chk_attempt_num    CHECK (attempt_number >= 1)
);

-- 6. Stock Movements (Inventory Audit Trail)
CREATE TABLE stock_movements (
    movement_id     INT          AUTO_INCREMENT PRIMARY KEY,
    product_id      VARCHAR(50)  NOT NULL,
    movement_type   ENUM('INITIAL_LISTING', 'CUSTOMER_ORDER', 'PRODUCER_RESTOCK') NOT NULL,
    quantity_change INT          NOT NULL,
    resulting_stock INT          NOT NULL,
    reference_id    VARCHAR(100) NULL,
    zeebe_job_key   VARCHAR(100) NULL UNIQUE,
    created_at      TIMESTAMP    NOT NULL DEFAULT CURRENT_TIMESTAMP,

    CONSTRAINT fk_movements_product FOREIGN KEY (product_id) REFERENCES products(product_id),
    CONSTRAINT chk_resulting_stock  CHECK (resulting_stock >= 0)
);

-- 7. Inventory Error Investigations (Marketplace Admin Escalations)
CREATE TABLE inventory_error_investigations (
    investigation_id INT         AUTO_INCREMENT PRIMARY KEY,
    product_id       VARCHAR(50) NOT NULL,
    error_code       ENUM('INVENTORY_DEDUCTION_FAILED', 'INVENTORY_UPDATE_FAILED') NOT NULL,
    resolution       ENUM('resolved', 'escalated') NULL,
    admin_notes      TEXT        NULL,
    created_at       TIMESTAMP   NOT NULL DEFAULT CURRENT_TIMESTAMP,
    resolved_at      TIMESTAMP   NULL,

    CONSTRAINT fk_investigations_product FOREIGN KEY (product_id) REFERENCES products(product_id)
);

-- 8. Processed Zeebe Jobs (Idempotency Store)
CREATE TABLE processed_zeebe_jobs (
    job_key      VARCHAR(100) PRIMARY KEY,
    job_type     VARCHAR(100) NOT NULL,
    product_id   VARCHAR(50)  NULL,
    result_json  JSON         NOT NULL,
    processed_at TIMESTAMP    NOT NULL DEFAULT CURRENT_TIMESTAMP,

    CONSTRAINT fk_jobs_product FOREIGN KEY (product_id) REFERENCES products(product_id)
);


-- Sample Seed Data (Ready for Demo & Testing)

INSERT INTO categories (category_name) VALUES
    ('Vegetable'),
    ('Fruit'),
    ('Meat'),
    ('Dairy'),
    ('Bakery'),
    ('Preserves'),
    ('Seasonal Specialities'),
    ('Other');

INSERT INTO producers (producer_id, business_name, contact_email, farm_origin, postcode) VALUES
    ('FARM-001', 'Somerset Valley Orchards', 'orders@somersetorchards.example', 'Chew Valley, Bristol', 'BS40 8TR'),
    ('FARM-002', 'Avon Green Organics',      'hello@avongreen.example',         'Long Ashton, Bristol', 'BS41 9LU');

INSERT INTO products (
    product_id, producer_id, category_id, product_name, description,
    product_price, stock_quantity, available_start, available_end,
    harvest_date, best_before_date, product_origin, product_allergen,
    hygiene_confirmed, organic_claimed, organic_cert_num, organic_badge,
    published, inventory_initialised, available, catalogue_status
) VALUES (
    'PROD-001', 'FARM-001', 2, 'Organic Cox Apples (1kg)', 'Crisp locally grown Cox apples harvested this week.',
    3.50, 10, '2026-09-01', '2026-12-31',
    '2026-12-01', '2026-12-28', 'Chew Valley, Bristol', 'None',
    TRUE, TRUE, 'BRFN-VALID-001', TRUE,
    TRUE, TRUE, TRUE, 'ACTIVE'
);

INSERT INTO product_submissions (
    submission_id, product_id, producer_id, status, validation_passed, certification_failures
) VALUES (
    'SUB-DEMO-001', 'PROD-001', 'FARM-001', 'PUBLISHED', TRUE, 0
);

INSERT INTO certification_verifications (
    submission_id, organic_cert_num, attempt_number, certification_result
) VALUES (
    'SUB-DEMO-001', 'BRFN-VALID-001', 1, 'valid'
);

INSERT INTO stock_movements (
    product_id, movement_type, quantity_change, resulting_stock, reference_id
) VALUES (
    'PROD-001', 'INITIAL_LISTING', 10, 10, 'SUB-DEMO-001'
);