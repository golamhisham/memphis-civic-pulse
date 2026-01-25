-- User Story 4.2 & 4.3: Choropleth layers for Felt
-- Layer 1: Request volume by area (counts and density)
-- Layer 2: Equity signals (response time and backlog metrics)

-- =============================================================================
-- LAYER 1: REQUEST VOLUME CHOROPLETH (User Story 4.2)
-- =============================================================================

-- View: Choropleth-ready volume data by area (User Story 4.2)
-- Pre-aggregated for fast rendering, includes legend-friendly field names
CREATE OR REPLACE VIEW public.v_choropleth_volume_layer AS
SELECT
    g.geo_area_id,
    g.geo_type,
    g.geo_id,
    g.geo_name,
    g.geometry,
    g.area_sqmi,
    g.population,

    -- Volume metrics
    m.total_events as request_count,
    ROUND(m.events_per_sqmi, 2) as request_density,
    m.open_events as open_requests,
    m.closed_events as closed_requests,
    ROUND(m.pct_events_open, 1) as percent_open,

    -- Category breakdown for pie chart/legend
    m.street_maintenance_count,
    m.traffic_control_count,
    m.infrastructure_count,
    m.public_safety_count,
    m.code_enforcement_count,
    m.parks_recreation_count,
    m.utilities_count,
    m.other_count,

    -- Top category by count
    (ARRAY[
        ('STREET_MAINTENANCE', m.street_maintenance_count),
        ('TRAFFIC_CONTROL', m.traffic_control_count),
        ('INFRASTRUCTURE', m.infrastructure_count),
        ('PUBLIC_SAFETY', m.public_safety_count),
        ('CODE_ENFORCEMENT', m.code_enforcement_count),
        ('PARKS_RECREATION', m.parks_recreation_count),
        ('UTILITIES', m.utilities_count),
        ('OTHER', m.other_count)
    ] ORDER BY (column2) DESC LIMIT 1)[1]::VARCHAR as dominant_category,

    -- Color assignment for density-based choropleth
    CASE
        WHEN m.events_per_sqmi >= 100 THEN '#8B0000'      -- Dark red (very high)
        WHEN m.events_per_sqmi >= 50 THEN '#FF0000'       -- Red (high)
        WHEN m.events_per_sqmi >= 25 THEN '#FFA500'       -- Orange (medium-high)
        WHEN m.events_per_sqmi >= 10 THEN '#FFFF00'       -- Yellow (medium)
        WHEN m.events_per_sqmi >= 5 THEN '#90EE90'        -- Light green (low)
        ELSE '#CCCCCC'                                     -- Gray (very low or no data)
    END as color_by_density,

    -- Metadata
    m.metric_date,
    m.time_window,
    m.earliest_report,
    m.latest_report,
    m.event_count_for_metric

FROM public.dim_geo_area g
LEFT JOIN public.agg_geo_metrics m ON g.geo_area_id = m.geo_area_id
    AND m.time_window = 'ALL_TIME'
    AND m.metric_date = (
        SELECT MAX(metric_date)
        FROM public.agg_geo_metrics
        WHERE time_window = 'ALL_TIME'
    )
WHERE g.geometry IS NOT NULL
ORDER BY g.geo_type, g.geo_id;

-- View: Volume layer for last 30 days (time-filtered variant)
CREATE OR REPLACE VIEW public.v_choropleth_volume_layer_last30 AS
SELECT
    g.geo_area_id,
    g.geo_type,
    g.geo_name,
    g.geometry,
    m.total_events as request_count,
    ROUND(m.events_per_sqmi, 2) as request_density,
    m.open_events,
    m.closed_events,
    ROUND(m.pct_events_open, 1) as percent_open,
    CASE
        WHEN m.events_per_sqmi >= 100 THEN '#8B0000'
        WHEN m.events_per_sqmi >= 50 THEN '#FF0000'
        WHEN m.events_per_sqmi >= 25 THEN '#FFA500'
        WHEN m.events_per_sqmi >= 10 THEN '#FFFF00'
        WHEN m.events_per_sqmi >= 5 THEN '#90EE90'
        ELSE '#CCCCCC'
    END as color_by_density,
    m.metric_date,
    m.time_window
FROM public.dim_geo_area g
LEFT JOIN public.agg_geo_metrics m ON g.geo_area_id = m.geo_area_id
    AND m.time_window = 'LAST_30'
    AND m.metric_date = (
        SELECT MAX(metric_date)
        FROM public.agg_geo_metrics
        WHERE time_window = 'LAST_30'
    )
WHERE g.geometry IS NOT NULL;

-- =============================================================================
-- LAYER 2: EQUITY SIGNAL CHOROPLETH - Response Time (User Story 4.3)
-- =============================================================================

-- View: Response time equity signal choropleth (User Story 4.3)
-- Highlights areas with slow response times (equity concern)
CREATE OR REPLACE VIEW public.v_choropleth_equity_response_time AS
SELECT
    g.geo_area_id,
    g.geo_type,
    g.geo_id,
    g.geo_name,
    g.geometry,
    g.population,

    -- Response time metrics (User Story 4.3)
    ROUND(m.avg_response_hours, 1) as avg_response_hours,
    ROUND(m.median_response_hours, 1) as median_response_hours,

    -- Quartile thresholds for response time
    PERCENTILE_CONT(0.75) WITHIN GROUP (ORDER BY m.avg_response_hours)
        OVER () as response_time_q75,
    PERCENTILE_CONT(0.90) WITHIN GROUP (ORDER BY m.avg_response_hours)
        OVER () as response_time_q90,

    -- Sample size for statistical significance
    m.event_count_for_metric as closed_events_in_period,

    -- Color by response time (red = slow, green = fast)
    CASE
        WHEN m.median_response_hours >= 168 THEN '#8B0000'     -- Dark red (≥7 days)
        WHEN m.median_response_hours >= 72 THEN '#FF0000'      -- Red (≥3 days)
        WHEN m.median_response_hours >= 48 THEN '#FFA500'      -- Orange (≥2 days)
        WHEN m.median_response_hours >= 24 THEN '#FFFF00'      -- Yellow (≥1 day)
        WHEN m.median_response_hours >= 6 THEN '#90EE90'       -- Light green (<1 day)
        ELSE '#006400'                                          -- Dark green (≤6 hours)
    END as color_by_response_time,

    -- Equity signal: Flag areas with concerning response times
    CASE
        WHEN m.median_response_hours >= 72 THEN 'HIGH - Concern'
        WHEN m.median_response_hours >= 48 THEN 'ELEVATED'
        WHEN m.median_response_hours >= 24 THEN 'MODERATE'
        ELSE 'LOW - Good'
    END as response_time_signal,

    -- Supporting metrics for equity assessment
    m.total_events,
    m.open_events,
    ROUND(m.pct_events_open, 1) as pct_open,

    -- Metadata
    m.metric_date,
    m.time_window,
    m.event_count_for_metric

FROM public.dim_geo_area g
LEFT JOIN public.agg_geo_metrics m ON g.geo_area_id = m.geo_area_id
    AND m.time_window = 'ALL_TIME'
    AND m.metric_date = (
        SELECT MAX(metric_date)
        FROM public.agg_geo_metrics
        WHERE time_window = 'ALL_TIME'
    )
WHERE g.geometry IS NOT NULL
AND m.event_count_for_metric > 0  -- Only areas with closed events
ORDER BY m.median_response_hours DESC;

-- =============================================================================
-- LAYER 3: EQUITY SIGNAL CHOROPLETH - Backlog (User Story 4.3)
-- =============================================================================

-- View: Backlog equity signal choropleth (User Story 4.3)
-- Highlights areas with high proportion of open requests (backlog concern)
CREATE OR REPLACE VIEW public.v_choropleth_equity_backlog AS
SELECT
    g.geo_area_id,
    g.geo_type,
    g.geo_id,
    g.geo_name,
    g.geometry,
    g.population,

    -- Backlog metrics (User Story 4.3)
    m.total_events as total_requests,
    m.open_events as open_requests,
    m.closed_events as closed_requests,
    ROUND(m.pct_events_open, 1) as percent_open,

    -- Average age of open requests
    ROUND(AVG(CASE
        WHEN f.is_open
        THEN EXTRACT(DAY FROM CURRENT_TIMESTAMP - f.reported_at)
        ELSE NULL
    END), 1) as avg_days_open,

    -- Oldest open request
    MIN(CASE WHEN f.is_open THEN f.reported_at ELSE NULL END) as oldest_open_request,

    -- Color by backlog percentage (red = high backlog, green = low)
    CASE
        WHEN m.pct_events_open >= 30 THEN '#8B0000'           -- Dark red (≥30% open)
        WHEN m.pct_events_open >= 20 THEN '#FF0000'           -- Red (≥20%)
        WHEN m.pct_events_open >= 10 THEN '#FFA500'           -- Orange (≥10%)
        WHEN m.pct_events_open >= 5 THEN '#FFFF00'            -- Yellow (≥5%)
        WHEN m.pct_events_open > 0 THEN '#90EE90'             -- Light green (<5%)
        ELSE '#006400'                                         -- Dark green (no backlog)
    END as color_by_backlog,

    -- Equity signal: Flag areas with concerning backlog
    CASE
        WHEN m.pct_events_open >= 20 THEN 'HIGH - Concern'
        WHEN m.pct_events_open >= 10 THEN 'ELEVATED'
        WHEN m.pct_events_open >= 5 THEN 'MODERATE'
        ELSE 'LOW - Good'
    END as backlog_signal,

    -- Supporting metrics for interpretation
    ROUND(AVG(CASE
        WHEN f.is_open
        THEN EXTRACT(DAY FROM CURRENT_TIMESTAMP - f.reported_at)
        ELSE NULL
    END)::NUMERIC, 1) as median_days_open,

    -- Metadata
    m.metric_date,
    m.time_window

FROM public.dim_geo_area g
LEFT JOIN public.agg_geo_metrics m ON g.geo_area_id = m.geo_area_id
    AND m.time_window = 'ALL_TIME'
    AND m.metric_date = (
        SELECT MAX(metric_date)
        FROM public.agg_geo_metrics
        WHERE time_window = 'ALL_TIME'
    )
LEFT JOIN public.fact_events f ON f.geo_area_id_primary = g.geo_area_id
WHERE g.geometry IS NOT NULL
GROUP BY
    g.geo_area_id, g.geo_type, g.geo_id, g.geo_name, g.geometry, g.population,
    m.total_events, m.open_events, m.closed_events, m.pct_events_open,
    m.metric_date, m.time_window
ORDER BY m.pct_events_open DESC;

-- =============================================================================
-- VIEW: Combined choropleth summary (all layers, for dashboard)
-- =============================================================================

-- View: Choropleth layer summary with all metrics (User Story 4.2 & 4.3)
CREATE OR REPLACE VIEW public.v_choropleth_layers_summary AS
SELECT
    g.geo_area_id,
    g.geo_type,
    g.geo_id,
    g.geo_name,

    -- Volume layer metrics
    m.total_events as volume_count,
    ROUND(m.events_per_sqmi, 2) as volume_density,

    -- Response time layer metrics
    ROUND(m.avg_response_hours, 1) as response_avg_hours,
    ROUND(m.median_response_hours, 1) as response_median_hours,

    -- Backlog layer metrics
    m.open_events as backlog_open_count,
    ROUND(m.pct_events_open, 1) as backlog_pct_open,

    -- Data quality
    m.event_count_for_metric as events_in_calculation,
    m.earliest_report,
    m.latest_report,

    -- Metadata
    m.metric_date,
    m.time_window,

    -- Completeness check
    CASE
        WHEN m.total_events > 0 THEN 'Complete'
        ELSE 'No data'
    END as data_availability

FROM public.dim_geo_area g
LEFT JOIN public.agg_geo_metrics m ON g.geo_area_id = m.geo_area_id
    AND m.time_window = 'ALL_TIME'
    AND m.metric_date = (
        SELECT MAX(metric_date)
        FROM public.agg_geo_metrics
        WHERE time_window = 'ALL_TIME'
    )
WHERE g.geometry IS NOT NULL
ORDER BY g.geo_type, g.geo_id;

-- =============================================================================
-- LAYER METADATA & DOCUMENTATION (User Story 4.2 & 4.3)
-- =============================================================================

-- Table: Choropleth layer definitions for Felt documentation
CREATE TABLE IF NOT EXISTS public.choropleth_layer_definitions (
    layer_id SERIAL PRIMARY KEY,
    layer_name VARCHAR(100) NOT NULL UNIQUE,
    short_name VARCHAR(50) NOT NULL,
    description TEXT NOT NULL,
    metric_field VARCHAR(100),
    metric_unit VARCHAR(50),
    metric_definition TEXT,
    color_scale_type VARCHAR(50),  -- 'sequential', 'diverging', 'categorical'
    color_stops JSON,  -- Color stops for legend
    time_window VARCHAR(50),
    intended_use TEXT,
    interpretation_notes TEXT,
    caveats TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Pre-populate layer definitions (User Story 4.2 & 4.3)
INSERT INTO public.choropleth_layer_definitions
    (layer_name, short_name, description, metric_field, metric_unit, metric_definition,
     color_scale_type, intended_use, interpretation_notes, caveats)
VALUES
    ('Request Volume Density',
     'Volume',
     'Service request density (requests per square mile) by geographic area',
     'request_density',
     'requests/sq mi',
     'COUNT(requests) / area_sqmi',
     'sequential',
     'Identify high-volume problem areas; understand baseline service demand',
     'Density normalizes by area size, so small high-density areas may need equal attention as large low-density areas',
     'Volume alone does not indicate service quality or equity; use with response time and backlog layers'),

    ('Response Time - Equity Signal',
     'Equity: Response Time',
     'Median time to resolve service requests (hours) - equity indicator',
     'median_response_hours',
     'hours',
     'PERCENTILE_CONT(0.5) of response_hours for closed requests only',
     'sequential',
     'Identify areas with slow response times (equity concern); prioritize resource allocation',
     'Red areas (≥3 days median) suggest potential equity issues. Green areas (≤1 day) are responsive. Compare to volume layer: slow response + high volume = critical priority',
     'Sample size matters: areas with <10 closed events may have unreliable medians. Only counts closed requests; does not include current open backlog'),

    ('Backlog - Equity Signal',
     'Equity: Backlog',
     'Proportion of open (unresolved) service requests - backlog/capacity indicator',
     'pct_events_open',
     'percent',
     '100 * COUNT(open_events) / COUNT(total_events)',
     'sequential',
     'Identify areas with high backlog; assess service capacity constraints',
     'High backlog (>10%) + high volume = severe bottleneck. Red areas need intervention. Consider seasonal variations in demand',
     'Does not account for request complexity or severity. Some categories (Code Enforcement) naturally have longer resolution times. Always cross-reference with specific category breakdown');

ON CONFLICT DO NOTHING;

-- View: Layer documentation for dashboard reference
CREATE OR REPLACE VIEW public.v_choropleth_layer_reference AS
SELECT
    layer_id,
    layer_name,
    short_name,
    description,
    metric_field,
    metric_unit,
    metric_definition,
    color_scale_type,
    intended_use,
    interpretation_notes,
    caveats
FROM public.choropleth_layer_definitions
ORDER BY layer_id;

-- =============================================================================
-- QUALITY ASSURANCE VIEWS
-- =============================================================================

-- View: Data quality checks for choropleth layers (User Story 4.2 & 4.3)
CREATE OR REPLACE VIEW public.v_choropleth_data_quality AS
SELECT
    'Volume Layer' as layer_name,
    COUNT(CASE WHEN m.total_events > 0 THEN 1 END) as areas_with_data,
    COUNT(*) as total_areas,
    ROUND(100.0 * COUNT(CASE WHEN m.total_events > 0 THEN 1 END) / COUNT(*), 1) as data_coverage_pct,
    MAX(m.total_events) as max_events_in_area,
    AVG(m.total_events) as avg_events_per_area,
    MAX(m.events_per_sqmi) as max_density
FROM public.dim_geo_area g
LEFT JOIN public.agg_geo_metrics m ON g.geo_area_id = m.geo_area_id
    AND m.time_window = 'ALL_TIME'
WHERE g.geometry IS NOT NULL
UNION ALL
SELECT
    'Response Time Layer' as layer_name,
    COUNT(CASE WHEN m.median_response_hours > 0 THEN 1 END) as areas_with_data,
    COUNT(*) as total_areas,
    ROUND(100.0 * COUNT(CASE WHEN m.median_response_hours > 0 THEN 1 END) / COUNT(*), 1) as data_coverage_pct,
    NULL::BIGINT as max_events_in_area,
    NULL::NUMERIC as avg_events_per_area,
    MAX(m.median_response_hours)::NUMERIC as max_density
FROM public.dim_geo_area g
LEFT JOIN public.agg_geo_metrics m ON g.geo_area_id = m.geo_area_id
    AND m.time_window = 'ALL_TIME'
WHERE g.geometry IS NOT NULL
UNION ALL
SELECT
    'Backlog Layer' as layer_name,
    COUNT(CASE WHEN m.open_events > 0 THEN 1 END) as areas_with_data,
    COUNT(*) as total_areas,
    ROUND(100.0 * COUNT(CASE WHEN m.open_events > 0 THEN 1 END) / COUNT(*), 1) as data_coverage_pct,
    MAX(m.open_events) as max_events_in_area,
    AVG(m.open_events)::NUMERIC as avg_events_per_area,
    MAX(m.pct_events_open)::NUMERIC as max_density
FROM public.dim_geo_area g
LEFT JOIN public.agg_geo_metrics m ON g.geo_area_id = m.geo_area_id
    AND m.time_window = 'ALL_TIME'
WHERE g.geometry IS NOT NULL;
