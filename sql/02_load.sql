TRUNCATE trace.rejected_record;

INSERT INTO trace.dim_supplier
SELECT supplier_id, supplier_name, country FROM staging.supplier
ON CONFLICT (supplier_id) DO UPDATE
SET supplier_name = excluded.supplier_name, country = excluded.country;

INSERT INTO trace.dim_product
SELECT product_id, product_name, category, shelf_life_days::int FROM staging.product
ON CONFLICT (product_id) DO UPDATE
SET product_name = excluded.product_name, category = excluded.category, shelf_life_days = excluded.shelf_life_days;

INSERT INTO trace.dim_store
SELECT store_id, store_name, region FROM staging.store
ON CONFLICT (store_id) DO UPDATE
SET store_name = excluded.store_name, region = excluded.region;

INSERT INTO trace.dim_date
SELECT d::date, extract(year FROM d), extract(month FROM d), extract(week FROM d), trim(to_char(d, 'Day'))
FROM generate_series(
    (SELECT min(received_at::timestamp)::date FROM staging.raw_batch),
    (SELECT max(expiry_date::date) FROM staging.finished_batch),
    interval '1 day'
) AS d
ON CONFLICT (date_key) DO NOTHING;

CREATE TEMP TABLE checked_raw ON COMMIT DROP AS
SELECT s.*,
    CASE
        WHEN sup.supplier_id IS NULL THEN 'unknown supplier'
        WHEN NOT pg_input_is_valid(s.quantity_kg, 'numeric') THEN 'invalid quantity'
        WHEN s.quantity_kg::numeric <= 0 THEN 'invalid quantity'
    END AS reason
FROM staging.raw_batch s
LEFT JOIN trace.dim_supplier sup USING (supplier_id);

INSERT INTO trace.raw_batch
SELECT raw_batch_id, supplier_id, material, received_at::timestamp, expiry_date::date,
    quantity_kg::numeric, temperature_c::numeric
FROM checked_raw WHERE reason IS NULL
ON CONFLICT (raw_batch_id) DO UPDATE
SET supplier_id = excluded.supplier_id, material = excluded.material, received_at = excluded.received_at,
    expiry_date = excluded.expiry_date, quantity_kg = excluded.quantity_kg, temperature_c = excluded.temperature_c;

INSERT INTO trace.finished_batch
SELECT finished_batch_id, product_id, produced_at::timestamp, expiry_date::date, quantity_kg::numeric
FROM staging.finished_batch
ON CONFLICT (finished_batch_id) DO UPDATE
SET product_id = excluded.product_id, produced_at = excluded.produced_at,
    expiry_date = excluded.expiry_date, quantity_kg = excluded.quantity_kg;

CREATE TEMP TABLE checked_usage ON COMMIT DROP AS
SELECT s.*,
    CASE
        WHEN f.finished_batch_id IS NULL THEN 'unknown finished batch'
        WHEN r.raw_batch_id IS NULL THEN 'unknown raw batch'
        WHEN r.expiry_date < f.produced_at::date THEN 'raw batch expired before production'
    END AS reason
FROM staging.batch_usage s
LEFT JOIN trace.finished_batch f USING (finished_batch_id)
LEFT JOIN trace.raw_batch r USING (raw_batch_id);

INSERT INTO trace.batch_usage
SELECT finished_batch_id, raw_batch_id, quantity_kg::numeric FROM checked_usage WHERE reason IS NULL
ON CONFLICT (finished_batch_id, raw_batch_id) DO UPDATE SET quantity_kg = excluded.quantity_kg;

CREATE TEMP TABLE checked_delivery ON COMMIT DROP AS
WITH numbered AS (
    SELECT s.*, row_number() OVER (PARTITION BY delivery_id ORDER BY delivered_at) AS copy_number
    FROM staging.delivery s
)
SELECT n.*,
    CASE
        WHEN n.copy_number > 1 THEN 'duplicate delivery number'
        WHEN f.finished_batch_id IS NULL THEN 'unknown finished batch'
        WHEN st.store_id IS NULL THEN 'unknown store'
        WHEN NOT pg_input_is_valid(n.quantity_kg, 'numeric') THEN 'invalid quantity'
        WHEN n.quantity_kg::numeric <= 0 THEN 'invalid quantity'
        WHEN n.delivered_at::timestamp < f.produced_at THEN 'delivered before production'
        WHEN n.delivered_at::date > f.expiry_date THEN 'delivered after expiry'
    END AS reason
FROM numbered n
LEFT JOIN trace.finished_batch f USING (finished_batch_id)
LEFT JOIN trace.dim_store st USING (store_id);

INSERT INTO trace.fact_delivery
SELECT delivery_id, finished_batch_id, store_id, delivered_at::date, delivered_at::timestamp, quantity_kg::numeric
FROM checked_delivery WHERE reason IS NULL
ON CONFLICT (delivery_id) DO UPDATE
SET finished_batch_id = excluded.finished_batch_id, store_id = excluded.store_id,
    delivery_date = excluded.delivery_date, delivered_at = excluded.delivered_at, quantity_kg = excluded.quantity_kg;

INSERT INTO trace.rejected_record
SELECT 'raw_batch', raw_batch_id, reason, to_jsonb(c) - 'reason' FROM checked_raw c WHERE reason IS NOT NULL
UNION ALL
SELECT 'batch_usage', finished_batch_id || ' / ' || raw_batch_id, reason, to_jsonb(c) - 'reason' FROM checked_usage c WHERE reason IS NOT NULL
UNION ALL
SELECT 'delivery', delivery_id, reason, to_jsonb(c) - 'reason' - 'copy_number' FROM checked_delivery c WHERE reason IS NOT NULL;
