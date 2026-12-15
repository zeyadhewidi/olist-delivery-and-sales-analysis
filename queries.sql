-- Every number in the README comes from one of these queries.
-- analysis.py splits this file on the "-- name:" lines and prints each result.

-- name: overall
-- The headline. Late = delivered on a later calendar day than the promised date.
SELECT
    count(*)                                                          AS delivered_orders,
    sum(CASE WHEN delay_days > 0 THEN 1 ELSE 0 END)                   AS late_orders,
    round(100.0 * avg(CASE WHEN delay_days > 0 THEN 1 ELSE 0 END), 2) AS late_rate_pct,
    round(median(delay_days), 1)                                      AS median_days_vs_promise,
    round(avg(promised_days), 1)                                      AS avg_promised_days,
    round(avg(lead_days), 1)                                          AS avg_actual_days,
    round(avg(promised_days - lead_days), 1)                          AS avg_unused_buffer_days,
    round(100.0 * avg(CASE WHEN delay_days <= -7 THEN 1 ELSE 0 END), 1) AS pct_more_than_week_early
FROM orders_clean;

-- name: by_state
SELECT
    customer_state                                                    AS state,
    count(*)                                                          AS orders,
    round(100.0 * avg(CASE WHEN delay_days > 0 THEN 1 ELSE 0 END), 2) AS late_rate_pct,
    round(avg(lead_days), 1)                                          AS avg_delivery_days
FROM orders_clean
GROUP BY 1
HAVING count(*) >= 500
ORDER BY orders DESC;

-- name: by_region
SELECT
    CASE
        WHEN customer_state IN ('AC','AM','AP','PA','RO','RR','TO')             THEN 'North'
        WHEN customer_state IN ('AL','BA','CE','MA','PB','PE','PI','RN','SE')   THEN 'Northeast'
        WHEN customer_state IN ('DF','GO','MS','MT')                            THEN 'Central-West'
        WHEN customer_state IN ('ES','MG','RJ','SP')                            THEN 'Southeast'
        WHEN customer_state IN ('PR','RS','SC')                                 THEN 'South'
    END                                                               AS region,
    count(*)                                                          AS orders,
    round(100.0 * avg(CASE WHEN delay_days > 0 THEN 1 ELSE 0 END), 2) AS late_rate_pct,
    round(avg(lead_days), 1)                                          AS avg_delivery_days
FROM orders_clean
GROUP BY 1
ORDER BY orders DESC;

-- name: by_month
-- Late rate plus the two legs of the journey, so a bad month can be blamed on
-- the seller side or the carrier side instead of guessed at.
SELECT
    date_trunc('month', purchased_at)::DATE                           AS month,
    count(*)                                                          AS orders,
    round(100.0 * avg(CASE WHEN delay_days > 0 THEN 1 ELSE 0 END), 2) AS late_rate_pct,
    -- averaged over orders where both dates exist; unknown handover dates are
    -- counted separately by the handover query below, not assumed on time
    round(100.0 * avg(handover_late) FILTER (WHERE handover_late IS NOT NULL), 2) AS late_handover_pct,
    sum(handover_unknown)                                             AS orders_with_unknown_handover,
    round(avg(carrier_to_customer_days), 2)                           AS carrier_leg_days
FROM orders_clean
GROUP BY 1
HAVING count(*) >= 100
ORDER BY 1;

-- name: handover
-- Three groups, not two: an order whose handover date is missing cannot be
-- called on time, so it is reported on its own line instead of inside one.
SELECT
    CASE WHEN handover_late IS NULL THEN 'handover date unknown'
         WHEN handover_late = 1 THEN 'handed over late'
         ELSE 'handed over on time' END AS handover,
    count(*)                                                          AS orders,
    round(100.0 * avg(CASE WHEN delay_days > 0 THEN 1 ELSE 0 END), 2) AS late_rate_pct
FROM orders_clean
GROUP BY 1
ORDER BY orders;

-- name: cross_state
SELECT
    CASE WHEN is_cross_state = 1 THEN 'seller in another state' ELSE 'seller in the same state' END AS seller_location,
    count(*)                                                          AS orders,
    round(100.0 * avg(CASE WHEN delay_days > 0 THEN 1 ELSE 0 END), 2) AS late_rate_pct
FROM orders_clean
GROUP BY 1
ORDER BY orders;

-- name: distance
-- The 0. row is orders whose zip prefix is not in the geolocation file. It is a
-- row of its own so that unknown distance is never counted inside a bucket.
SELECT
    CASE
        WHEN distance_km IS NULL THEN '0. no distance'
        WHEN distance_km < 50   THEN '1. under 50 km'
        WHEN distance_km < 150  THEN '2. 50-150 km'
        WHEN distance_km < 400  THEN '3. 150-400 km'
        WHEN distance_km < 800  THEN '4. 400-800 km'
        WHEN distance_km < 1500 THEN '5. 800-1500 km'
        ELSE                         '6. over 1500 km'
    END                                                               AS distance_bucket,
    count(*)                                                          AS orders,
    round(100.0 * avg(CASE WHEN delay_days > 0 THEN 1 ELSE 0 END), 2) AS late_rate_pct
FROM orders_clean
GROUP BY 1
ORDER BY 1;

-- name: distance_same_state
-- The check that did not confirm the distance story: inside one state, distance
-- barely matters. This is why the README calls distance a proxy for the route.
SELECT
    CASE WHEN distance_km < 100 THEN 'under 100 km'
         WHEN distance_km < 400 THEN '100-400 km'
         ELSE 'over 400 km' END                                       AS distance_in_same_state,
    count(*)                                                          AS orders,
    round(100.0 * avg(CASE WHEN delay_days > 0 THEN 1 ELSE 0 END), 2) AS late_rate_pct
FROM orders_clean
WHERE is_cross_state = 0
GROUP BY 1
ORDER BY 1;

-- name: promise_window
SELECT
    CASE
        WHEN promised_days <= 7  THEN '1. up to 7 days'
        WHEN promised_days <= 14 THEN '2. 8-14 days'
        WHEN promised_days <= 21 THEN '3. 15-21 days'
        WHEN promised_days <= 30 THEN '4. 22-30 days'
        ELSE                          '5. over 30 days'
    END                                                               AS promised_window,
    count(*)                                                          AS orders,
    round(100.0 * avg(CASE WHEN delay_days > 0 THEN 1 ELSE 0 END), 2) AS late_rate_pct
FROM orders_clean
GROUP BY 1
ORDER BY 1;

-- name: reviews
SELECT
    CASE
        WHEN delay_days <= 0  THEN '1. on time or early'
        WHEN delay_days <= 3  THEN '2. 1-3 days late'
        WHEN delay_days <= 7  THEN '3. 4-7 days late'
        WHEN delay_days <= 14 THEN '4. 8-14 days late'
        ELSE                       '5. more than 14 days late'
    END                                                               AS delay_bucket,
    count(*)                                                          AS orders,
    round(avg(r.review_score), 2)                                     AS avg_review_score,
    round(100.0 * avg(CASE WHEN r.review_score <= 2 THEN 1 ELSE 0 END), 1) AS pct_1_or_2_star
FROM orders_clean o
JOIN reviews_clean r USING (order_id)
GROUP BY 1
ORDER BY 1;

-- name: reviews_late_vs_ontime
SELECT
    CASE WHEN o.delay_days > 0 THEN 'late' ELSE 'on time' END         AS delivery,
    count(*)                                                          AS orders,
    round(avg(r.review_score), 2)                                     AS avg_review_score,
    round(100.0 * avg(CASE WHEN r.review_score <= 2 THEN 1 ELSE 0 END), 1) AS pct_1_or_2_star
FROM orders_clean o
JOIN reviews_clean r USING (order_id)
GROUP BY 1;

-- name: freight
SELECT
    count(*)                                                          AS orders,
    round(sum(price_total), 0)                                        AS goods_value,
    round(sum(freight_total), 0)                                      AS freight_value,
    round(avg(freight_total), 2)                                      AS avg_freight_per_order,
    round(100.0 * sum(freight_total) / sum(price_total), 2)           AS freight_pct_of_goods_value
FROM orders_clean;

-- name: sales
SELECT
    count(DISTINCT o.order_id)                                        AS orders,
    round(sum(p.payment_value), 0)                                    AS revenue,
    round(sum(p.payment_value) / count(DISTINCT o.order_id), 2)       AS avg_order_value
FROM raw_orders o
JOIN raw_payments p USING (order_id)
WHERE o.order_status NOT IN ('canceled', 'unavailable');

-- name: repeat_rate
-- Has to use customer_unique_id. customer_id is created per order, so counting
-- that would say every customer ordered exactly once.
WITH per_customer AS (
    SELECT customer_unique_id, count(*) AS orders
    FROM orders_clean
    GROUP BY 1
)
SELECT
    count(*)                                                          AS customers,
    sum(CASE WHEN orders > 1 THEN 1 ELSE 0 END)                       AS repeat_customers,
    round(100.0 * avg(CASE WHEN orders > 1 THEN 1 ELSE 0 END), 2)     AS repeat_rate_pct
FROM per_customer;
