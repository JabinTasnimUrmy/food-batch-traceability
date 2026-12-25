CREATE OR REPLACE FUNCTION trace.recall_forward(p_raw_batch_id text)
RETURNS TABLE (
    store_name text, region text, product_name text, finished_batch_id text,
    delivered_at timestamp, expiry_date date, quantity_kg numeric
)
LANGUAGE sql STABLE AS $$
    SELECT s.store_name, s.region, p.product_name, f.finished_batch_id,
        d.delivered_at, f.expiry_date, d.quantity_kg
    FROM trace.batch_usage u
    JOIN trace.finished_batch f USING (finished_batch_id)
    JOIN trace.dim_product p USING (product_id)
    JOIN trace.fact_delivery d USING (finished_batch_id)
    JOIN trace.dim_store s USING (store_id)
    WHERE u.raw_batch_id = p_raw_batch_id
    ORDER BY s.store_name, d.delivered_at;
$$;

CREATE OR REPLACE FUNCTION trace.trace_back(p_finished_batch_id text)
RETURNS TABLE (
    supplier_name text, country text, raw_batch_id text, material text,
    received_at timestamp, temperature_c numeric, quantity_kg numeric
)
LANGUAGE sql STABLE AS $$
    SELECT s.supplier_name, s.country, r.raw_batch_id, r.material,
        r.received_at, r.temperature_c, u.quantity_kg
    FROM trace.batch_usage u
    JOIN trace.raw_batch r USING (raw_batch_id)
    JOIN trace.dim_supplier s USING (supplier_id)
    WHERE u.finished_batch_id = p_finished_batch_id
    ORDER BY u.quantity_kg DESC;
$$;

CREATE OR REPLACE VIEW trace.v_batch_balance AS
SELECT f.finished_batch_id, f.product_id, f.produced_at, f.quantity_kg AS produced_kg,
    coalesce(sum(d.quantity_kg), 0) AS delivered_kg,
    f.quantity_kg - coalesce(sum(d.quantity_kg), 0) AS difference_kg
FROM trace.finished_batch f
LEFT JOIN trace.fact_delivery d USING (finished_batch_id)
GROUP BY f.finished_batch_id;

CREATE OR REPLACE VIEW trace.v_store_daily AS
SELECT s.store_name, d.delivery_date, sum(d.quantity_kg) AS delivered_kg,
    round(avg(sum(d.quantity_kg)) OVER (
        PARTITION BY s.store_name ORDER BY d.delivery_date
        RANGE BETWEEN interval '6 days' PRECEDING AND CURRENT ROW
    ), 2) AS average_7_days_kg
FROM trace.fact_delivery d
JOIN trace.dim_store s USING (store_id)
GROUP BY s.store_name, d.delivery_date;

CREATE OR REPLACE VIEW trace.v_supplier_quality AS
SELECT s.supplier_name, count(*) AS batches,
    count(*) FILTER (WHERE r.temperature_c > 4) AS too_warm,
    round(100.0 * count(*) FILTER (WHERE r.temperature_c > 4) / count(*), 1) AS too_warm_percent
FROM trace.raw_batch r
JOIN trace.dim_supplier s USING (supplier_id)
GROUP BY s.supplier_name;

CREATE OR REPLACE VIEW trace.v_rejected_summary AS
SELECT source_table, reason, count(*) AS records
FROM trace.rejected_record
GROUP BY source_table, reason;

CREATE OR REPLACE FUNCTION trace.recall_open_items(p_raw_batch_id text)
RETURNS TABLE (delivery_id text, reason text, store_id text, finished_batch_id text, quantity_kg text)
LANGUAGE sql STABLE AS $$
    SELECT j.record_id, j.reason, j.record ->> 'store_id', j.record ->> 'finished_batch_id', j.record ->> 'quantity_kg'
    FROM trace.rejected_record j
    WHERE j.source_table = 'delivery'
        AND j.reason <> 'duplicate delivery number'
        AND (
            j.reason = 'unknown finished batch'
            OR j.record ->> 'finished_batch_id' IN (
                SELECT u.finished_batch_id FROM trace.batch_usage u WHERE u.raw_batch_id = p_raw_batch_id
            )
        )
    ORDER BY j.reason, j.record_id;
$$;

CREATE OR REPLACE FUNCTION trace.recall_stores(p_raw_batch_id text)
RETURNS TABLE (
    store_id text, store_name text, region text, products text,
    quantity_kg numeric, last_use_by date, called boolean, removed boolean
)
LANGUAGE sql STABLE AS $$
    SELECT s.store_id, s.store_name, s.region, string_agg(DISTINCT p.product_name, ', '),
        sum(d.quantity_kg), max(f.expiry_date), coalesce(bool_or(c.called), false), coalesce(bool_or(c.removed), false)
    FROM trace.batch_usage u
    JOIN trace.finished_batch f USING (finished_batch_id)
    JOIN trace.dim_product p USING (product_id)
    JOIN trace.fact_delivery d USING (finished_batch_id)
    JOIN trace.dim_store s USING (store_id)
    LEFT JOIN trace.recall_call c ON c.raw_batch_id = u.raw_batch_id AND c.store_id = s.store_id
    WHERE u.raw_batch_id = p_raw_batch_id
    GROUP BY s.store_id, s.store_name, s.region
    ORDER BY sum(d.quantity_kg) DESC;
$$;
