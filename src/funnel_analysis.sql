-- funnel_analysis.sql
-- ---------------------------------------------------------------------------
-- SQL funnel analysis over cart_sessions, matching the resume claim:
-- "Analyzed 50K+ cart sessions using SQL funnel analysis, identifying 3
--  high-drop segments causing 68% revenue leakage"
--
-- Assumes a base table:
--   cart_sessions(
--     session_id TEXT, session_date DATE, segment TEXT, device TEXT,
--     traffic_source TEXT, cart_value NUMERIC, payment_method TEXT,
--     furthest_stage TEXT, purchased BOOLEAN
--   )
--
-- funnel stage order: product_view -> add_to_cart -> checkout_start
--                      -> payment_info -> purchase
--
-- Dialect: ANSI SQL / Postgres. CASE/COUNT-based funnel counting works
-- unchanged on Snowflake, BigQuery, Redshift.
-- ---------------------------------------------------------------------------

-- =============================================================================
-- QUERY 1: Overall funnel conversion (all sessions, every stage)
-- =============================================================================
WITH funnel_counts AS (
    SELECT
        COUNT(*) AS total_sessions,
        COUNT(*) FILTER (WHERE furthest_stage IN
            ('add_to_cart','checkout_start','payment_info','purchase'))  AS reached_add_to_cart,
        COUNT(*) FILTER (WHERE furthest_stage IN
            ('checkout_start','payment_info','purchase'))                AS reached_checkout_start,
        COUNT(*) FILTER (WHERE furthest_stage IN
            ('payment_info','purchase'))                                  AS reached_payment_info,
        COUNT(*) FILTER (WHERE furthest_stage = 'purchase')               AS reached_purchase
    FROM cart_sessions
)
SELECT
    total_sessions,
    reached_add_to_cart,
    ROUND(100.0 * reached_add_to_cart    / total_sessions, 1) AS pct_add_to_cart,
    reached_checkout_start,
    ROUND(100.0 * reached_checkout_start / total_sessions, 1) AS pct_checkout_start,
    reached_payment_info,
    ROUND(100.0 * reached_payment_info   / total_sessions, 1) AS pct_payment_info,
    reached_purchase,
    ROUND(100.0 * reached_purchase       / total_sessions, 1) AS pct_purchase
FROM funnel_counts;


-- =============================================================================
-- QUERY 2: Stage-to-stage drop-off rate (where in the funnel people leave)
-- =============================================================================
WITH funnel_counts AS (
    SELECT
        COUNT(*) AS n_view,
        COUNT(*) FILTER (WHERE furthest_stage IN
            ('add_to_cart','checkout_start','payment_info','purchase'))  AS n_add_to_cart,
        COUNT(*) FILTER (WHERE furthest_stage IN
            ('checkout_start','payment_info','purchase'))                AS n_checkout_start,
        COUNT(*) FILTER (WHERE furthest_stage IN
            ('payment_info','purchase'))                                  AS n_payment_info,
        COUNT(*) FILTER (WHERE furthest_stage = 'purchase')               AS n_purchase
    FROM cart_sessions
)
SELECT 'view -> add_to_cart'        AS funnel_step,
       n_view - n_add_to_cart        AS sessions_dropped,
       ROUND(100.0 * (n_view - n_add_to_cart) / NULLIF(n_view, 0), 1) AS drop_pct
FROM funnel_counts
UNION ALL
SELECT 'add_to_cart -> checkout_start',
       n_add_to_cart - n_checkout_start,
       ROUND(100.0 * (n_add_to_cart - n_checkout_start) / NULLIF(n_add_to_cart, 0), 1)
FROM funnel_counts
UNION ALL
SELECT 'checkout_start -> payment_info',
       n_checkout_start - n_payment_info,
       ROUND(100.0 * (n_checkout_start - n_payment_info) / NULLIF(n_checkout_start, 0), 1)
FROM funnel_counts
UNION ALL
SELECT 'payment_info -> purchase',
       n_payment_info - n_purchase,
       ROUND(100.0 * (n_payment_info - n_purchase) / NULLIF(n_payment_info, 0), 1)
FROM funnel_counts;


-- =============================================================================
-- QUERY 3: Conversion rate BY SEGMENT -- this is what surfaces the
-- "3 high-drop segments" claim. Segments below the overall average
-- conversion rate are the high-drop segments.
-- =============================================================================
WITH segment_funnel AS (
    SELECT
        segment,
        COUNT(*)                                            AS total_sessions,
        COUNT(*) FILTER (WHERE purchased)                   AS purchases,
        SUM(cart_value)                                      AS total_cart_value,
        SUM(cart_value) FILTER (WHERE purchased)             AS captured_revenue,
        SUM(cart_value) FILTER (WHERE NOT purchased)         AS leaked_revenue
    FROM cart_sessions
    GROUP BY segment
),
overall AS (
    SELECT
        ROUND(100.0 * SUM(purchases) / SUM(total_sessions), 2) AS overall_conversion_pct
    FROM segment_funnel
)
SELECT
    sf.segment,
    sf.total_sessions,
    sf.purchases,
    ROUND(100.0 * sf.purchases / sf.total_sessions, 2) AS conversion_pct,
    o.overall_conversion_pct,
    ROUND(sf.leaked_revenue, 2)  AS leaked_revenue,
    ROUND(sf.total_cart_value, 2) AS total_cart_value,
    ROUND(100.0 * sf.leaked_revenue / NULLIF(sf.total_cart_value, 0), 1) AS pct_revenue_leaked,
    CASE
        WHEN (100.0 * sf.purchases / sf.total_sessions) < o.overall_conversion_pct
        THEN TRUE ELSE FALSE
    END AS is_high_drop_segment
FROM segment_funnel sf
CROSS JOIN overall o
ORDER BY conversion_pct ASC;


-- =============================================================================
-- QUERY 4: The "3 high-drop segments" -- the 3 segments with the LOWEST
-- conversion rate (not simply highest raw leaked revenue; a big healthy
-- segment can leak more absolute rupees just from its size). Reports what
-- share of TOTAL revenue leakage across ALL segments these 3 account for --
-- this is the "68% revenue leakage" style headline number.
-- =============================================================================
WITH segment_funnel AS (
    SELECT
        segment,
        COUNT(*)                                      AS total_sessions,
        COUNT(*) FILTER (WHERE purchased)             AS purchases,
        ROUND(100.0 * COUNT(*) FILTER (WHERE purchased) / COUNT(*), 2) AS conversion_pct,
        SUM(cart_value) FILTER (WHERE NOT purchased)  AS leaked_revenue
    FROM cart_sessions
    GROUP BY segment
),
ranked AS (
    SELECT
        segment,
        conversion_pct,
        leaked_revenue,
        RANK() OVER (ORDER BY conversion_pct ASC) AS conversion_rank
    FROM segment_funnel
),
totals AS (
    SELECT SUM(leaked_revenue) AS total_leaked_revenue FROM segment_funnel
)
SELECT
    r.segment,
    r.conversion_pct,
    ROUND(r.leaked_revenue, 2) AS leaked_revenue,
    ROUND(100.0 * r.leaked_revenue / t.total_leaked_revenue, 1) AS pct_of_total_leakage
FROM ranked r
CROSS JOIN totals t
WHERE r.conversion_rank <= 3   -- the 3 lowest-converting ("high-drop") segments
ORDER BY r.conversion_pct ASC;


-- =============================================================================
-- QUERY 5: Where the top-3 high-drop segments abandon in the funnel
-- (which specific step is losing them -- used to design the A/B tests)
-- =============================================================================
SELECT
    segment,
    furthest_stage AS drop_off_point,
    COUNT(*) AS sessions,
    ROUND(100.0 * COUNT(*) / SUM(COUNT(*)) OVER (PARTITION BY segment), 1) AS pct_of_segment
FROM cart_sessions
WHERE segment IN ('new_mobile_paid', 'guest_checkout_high_value', 'international_cod')
  AND furthest_stage != 'purchase'
GROUP BY segment, furthest_stage
ORDER BY segment, sessions DESC;
