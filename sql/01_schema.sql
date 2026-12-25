CREATE SCHEMA IF NOT EXISTS staging;
CREATE SCHEMA IF NOT EXISTS trace;

CREATE TABLE IF NOT EXISTS staging.supplier (supplier_id text, supplier_name text, country text);
CREATE TABLE IF NOT EXISTS staging.product (product_id text, product_name text, category text, shelf_life_days text);
CREATE TABLE IF NOT EXISTS staging.store (store_id text, store_name text, region text);
CREATE TABLE IF NOT EXISTS staging.raw_batch (raw_batch_id text, supplier_id text, material text, received_at text, expiry_date text, quantity_kg text, temperature_c text);
CREATE TABLE IF NOT EXISTS staging.finished_batch (finished_batch_id text, product_id text, produced_at text, expiry_date text, quantity_kg text);
CREATE TABLE IF NOT EXISTS staging.batch_usage (finished_batch_id text, raw_batch_id text, quantity_kg text);
CREATE TABLE IF NOT EXISTS staging.delivery (delivery_id text, finished_batch_id text, store_id text, delivered_at text, quantity_kg text);

CREATE TABLE IF NOT EXISTS trace.dim_date (
    date_key date PRIMARY KEY,
    year int NOT NULL,
    month int NOT NULL,
    iso_week int NOT NULL,
    weekday text NOT NULL
);

CREATE TABLE IF NOT EXISTS trace.dim_supplier (
    supplier_id text PRIMARY KEY,
    supplier_name text NOT NULL,
    country text NOT NULL
);

CREATE TABLE IF NOT EXISTS trace.dim_product (
    product_id text PRIMARY KEY,
    product_name text NOT NULL,
    category text NOT NULL,
    shelf_life_days int NOT NULL CHECK (shelf_life_days > 0)
);

CREATE TABLE IF NOT EXISTS trace.dim_store (
    store_id text PRIMARY KEY,
    store_name text NOT NULL,
    region text NOT NULL
);

CREATE TABLE IF NOT EXISTS trace.raw_batch (
    raw_batch_id text PRIMARY KEY,
    supplier_id text NOT NULL REFERENCES trace.dim_supplier,
    material text NOT NULL,
    received_at timestamp NOT NULL,
    expiry_date date NOT NULL,
    quantity_kg numeric(10, 2) NOT NULL CHECK (quantity_kg > 0),
    temperature_c numeric(4, 1)
);

CREATE TABLE IF NOT EXISTS trace.finished_batch (
    finished_batch_id text PRIMARY KEY,
    product_id text NOT NULL REFERENCES trace.dim_product,
    produced_at timestamp NOT NULL,
    expiry_date date NOT NULL,
    quantity_kg numeric(10, 2) NOT NULL CHECK (quantity_kg > 0)
);

CREATE TABLE IF NOT EXISTS trace.batch_usage (
    finished_batch_id text NOT NULL REFERENCES trace.finished_batch,
    raw_batch_id text NOT NULL REFERENCES trace.raw_batch,
    quantity_kg numeric(10, 2) NOT NULL CHECK (quantity_kg > 0),
    PRIMARY KEY (finished_batch_id, raw_batch_id)
);

CREATE TABLE IF NOT EXISTS trace.fact_delivery (
    delivery_id text PRIMARY KEY,
    finished_batch_id text NOT NULL REFERENCES trace.finished_batch,
    store_id text NOT NULL REFERENCES trace.dim_store,
    delivery_date date NOT NULL REFERENCES trace.dim_date,
    delivered_at timestamp NOT NULL,
    quantity_kg numeric(10, 2) NOT NULL CHECK (quantity_kg > 0)
);

CREATE TABLE IF NOT EXISTS trace.rejected_record (
    source_table text NOT NULL,
    record_id text NOT NULL,
    reason text NOT NULL,
    record jsonb NOT NULL
);

CREATE TABLE IF NOT EXISTS trace.recall_call (
    raw_batch_id text NOT NULL REFERENCES trace.raw_batch,
    store_id text NOT NULL REFERENCES trace.dim_store,
    called boolean NOT NULL DEFAULT false,
    removed boolean NOT NULL DEFAULT false,
    changed_at timestamp NOT NULL DEFAULT now(),
    PRIMARY KEY (raw_batch_id, store_id)
);

CREATE INDEX IF NOT EXISTS ix_usage_raw ON trace.batch_usage (raw_batch_id);
CREATE INDEX IF NOT EXISTS ix_delivery_batch ON trace.fact_delivery (finished_batch_id);
