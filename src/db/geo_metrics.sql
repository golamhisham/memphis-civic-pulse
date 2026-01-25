-- User Story 3.3: Produce choropleth-ready geo metrics
-- Polygons enriched with metrics for map visualization in Felt

-- Materialized table: Metrics by geographic area (User Story 3.3)
-- Pre-aggregated for fast map rendering
CREATE TABLE IF NOT EXISTS public.agg_geo_metrics (
    agg_geo_metric_id BIGSERIAL PRIMARY KEY,
    geo_area_id BIGINT NOT NULL REFERENCES public.dim_geo_area(geo_area_id),
    geo_type VARCHAR(50) NOT NULL,
    geo_id VARCHAR(100) NOT NULL,
    geo_name VARCHAR(255) NOT NULL,
    metric_date DATE NOT NULL,
    time_window VARCHAR(50) NOT NULL,  -- 'ALL_TIME', 'LAST_30', 'LAST_90', 'YTD'

    -- Count metrics
    total_events BIGINT DEFAULT 0,
    open_events BIGINT DEFAULT 0,
    closed_events BIGINT DEFAULT 0,
    events_per_sqmi NUMERIC(10, 2),

    -- Category breakdown
    street_maintenance_count BIGINT DEFAULT 0,
    traffic_control_count BIGINT DEFAULT 0,
    infrastructure_count BIGINT DEFAULT 0,
    public_safety_count BIGINT DEFAULT 0,
    code_enforcement_count BIGINT DEFAULT 0,
    parks_recreation_count BIGINT DEFAULT 0,
    utilities_count BIGINT DEFAULT 0,
    other_count BIGINT DEFAULT 0,

    -- Response metrics
    avg_response_hours NUMERIC(10, 2),
    median_response_hours NUMERIC(10, 2),
    pct_events_open NUMERIC(5, 2),

    -- Time range for this aggregation
    earliest_report TIMESTAMP,
    latest_report TIMESTAMP,

    -- Metadata
    event_count_for_metric BIGINT,  -- Number of events used in calculation
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,

    UNIQUE(geo_area_id, metric_date, time_window)
);

CREATE INDEX IF NOT EXISTS idx_agg_geo_metrics_area
    ON public.agg_geo_metrics(geo_area_id);
CREATE INDEX IF NOT EXISTS idx_agg_geo_metrics_type
    ON public.agg_geo_metrics(geo_type);
CREATE INDEX IF NOT EXISTS idx_agg_geo_metrics_date
    ON public.agg_geo_metrics(metric_date);
CREATE INDEX IF NOT EXISTS idx_agg_geo_metrics_time_window
    ON public.agg_geo_metrics(time_window);

-- Metadata table: Metric definitions for dashboard documentation (User Story 3.3)
CREATE TABLE IF NOT EXISTS public.geo_metric_definitions (
    metric_id SERIAL PRIMARY KEY,
    metric_name VARCHAR(100) NOT NULL UNIQUE,
    description TEXT NOT NULL,
    definition TEXT NOT NULL,  -- SQL or prose description
    data_type VARCHAR(50),     -- 'count', 'rate', 'average', 'median'
    unit VARCHAR(50),          -- 'events', 'hours', 'events/sqmi', '%'
    time_windows_supported TEXT,  -- JSON array: ['ALL_TIME', 'LAST_30', 'LAST_90', 'YTD']
    filters_applied TEXT,      -- JSON: {"status": "open", "date_range": "current_month"}
    notes TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Insert metric definitions (User Story 3.3)
INSERT INTO public.geo_metric_definitions
    (metric_name, description, definition, data_type, unit, time_windows_supported, filters_applied, notes)
VALUES
    ('total_events',
     'Total number of service requests in the geographic area',
     'COUNT(*) of fact_events where geo_matched_any = TRUE',
     'count',
     'events',
     '["ALL_TIME", "LAST_30", "LAST_90", "YTD"]',
     '{"status": "all", "open_or_closed": "both"}',
     'Includes all open and closed requests'),

    ('open_events',
     'Currently open (unresolved) service requests',
     'COUNT(*) of fact_events where is_open = TRUE',
     'count',
     'events',
     '["CURRENT"]',
     '{"status": "open"}',
     'Snapshot as of last ingestion run'),

    ('closed_events',
     'Resolved service requests',
     'COUNT(*) of fact_events where is_closed = TRUE',
     'count',
     'events',
     '["ALL_TIME", "LAST_30", "LAST_90", "YTD"]',
     '{"status": "closed"}',
     'Within date range specified by time_window'),

    ('events_per_sqmi',
     'Request density (events per square mile)',
     'total_events / dim_geo_area.area_sqmi',
     'rate',
     'events/sqmi',
     '["ALL_TIME", "LAST_30", "LAST_90", "YTD"]',
     '{"status": "all"}',
     'Useful for comparing areas of different sizes'),

    ('avg_response_hours',
     'Average time from report to resolution (hours)',
     'AVG(response_hours) for closed events only',
     'average',
     'hours',
     '["ALL_TIME", "LAST_30", "LAST_90", "YTD"]',
     '{"status": "closed"}',
     'Only includes events with both reported_at and closed_at'),

    ('median_response_hours',
     'Median time from report to resolution (hours)',
     'PERCENTILE_CONT(0.5) of response_hours for closed events',
     'median',
     'hours',
     '["ALL_TIME", "LAST_30", "LAST_90", "YTD"]',
     '{"status": "closed"}',
     'Less sensitive to outliers than average'),

    ('pct_events_open',
     'Percentage of events currently open',
     '100 * open_events / total_events',
     'rate',
     '%',
     '["CURRENT"]',
     '{"current": true}',
     'Snapshot of backlog as % of total'),

    ('street_maintenance_count',
     'Pothole and pavement requests',
     'COUNT(*) where category_group = ''STREET_MAINTENANCE''',
     'count',
     'events',
     '["ALL_TIME", "LAST_30", "LAST_90", "YTD"]',
     '{"category": "STREET_MAINTENANCE"}',
     'Used to identify maintenance hotspots')
ON CONFLICT DO NOTHING;

-- Function: Refresh geo metrics for all areas (User Story 3.3)
CREATE OR REPLACE FUNCTION public.refresh_geo_metrics(
    p_time_window VARCHAR DEFAULT 'ALL_TIME',
    p_metric_date DATE DEFAULT CURRENT_DATE
)
RETURNS TABLE(
    areas_updated BIGINT,
    metrics_inserted BIGINT,
    metrics_updated BIGINT
) AS $$
DECLARE
    v_areas_updated BIGINT := 0;
    v_metrics_inserted BIGINT := 0;
    v_metrics_updated BIGINT := 0;
    v_date_filter TIMESTAMP;
BEGIN
    -- Determine date range based on time_window
    v_date_filter := CASE
        WHEN p_time_window = 'LAST_30' THEN CURRENT_TIMESTAMP - INTERVAL '30 days'
        WHEN p_time_window = 'LAST_90' THEN CURRENT_TIMESTAMP - INTERVAL '90 days'
        WHEN p_time_window = 'YTD' THEN DATE_TRUNC('year', CURRENT_DATE)::TIMESTAMP
        ELSE '1900-01-01'::TIMESTAMP  -- ALL_TIME
    END;

    -- Insert or update metrics for each geographic area
    INSERT INTO public.agg_geo_metrics (
        geo_area_id, geo_type, geo_id, geo_name, metric_date, time_window,
        total_events, open_events, closed_events, events_per_sqmi,
        street_maintenance_count, traffic_control_count, infrastructure_count,
        public_safety_count, code_enforcement_count, parks_recreation_count,
        utilities_count, other_count,
        avg_response_hours, median_response_hours, pct_events_open,
        earliest_report, latest_report, event_count_for_metric
    )
    SELECT
        g.geo_area_id,
        g.geo_type,
        g.geo_id,
        g.geo_name,
        p_metric_date,
        p_time_window,
        COUNT(DISTINCT f.request_id) as total_events,
        COUNT(DISTINCT CASE WHEN f.is_open THEN f.request_id END) as open_events,
        COUNT(DISTINCT CASE WHEN f.is_closed THEN f.request_id END) as closed_events,
        ROUND(COUNT(DISTINCT f.request_id)::NUMERIC / NULLIF(g.area_sqmi, 0), 2) as events_per_sqmi,
        COUNT(DISTINCT CASE WHEN fc.category_group = 'STREET_MAINTENANCE' THEN f.request_id END),
        COUNT(DISTINCT CASE WHEN fc.category_group = 'TRAFFIC_CONTROL' THEN f.request_id END),
        COUNT(DISTINCT CASE WHEN fc.category_group = 'INFRASTRUCTURE' THEN f.request_id END),
        COUNT(DISTINCT CASE WHEN fc.category_group = 'PUBLIC_SAFETY' THEN f.request_id END),
        COUNT(DISTINCT CASE WHEN fc.category_group = 'CODE_ENFORCEMENT' THEN f.request_id END),
        COUNT(DISTINCT CASE WHEN fc.category_group = 'PARKS_RECREATION' THEN f.request_id END),
        COUNT(DISTINCT CASE WHEN fc.category_group = 'UTILITIES' THEN f.request_id END),
        COUNT(DISTINCT CASE WHEN fc.category_group = 'OTHER' THEN f.request_id END),
        ROUND(AVG(CASE WHEN f.is_closed THEN f.response_hours END)::NUMERIC, 2),
        ROUND(PERCENTILE_CONT(0.5) WITHIN GROUP (ORDER BY f.response_hours)
            FILTER (WHERE f.is_closed)::NUMERIC, 2),
        ROUND(100.0 * COUNT(DISTINCT CASE WHEN f.is_open THEN f.request_id END)
            / NULLIF(COUNT(DISTINCT f.request_id), 0), 2),
        MIN(f.reported_at),
        MAX(f.reported_at),
        COUNT(DISTINCT f.request_id)
    FROM public.dim_geo_area g
    LEFT JOIN public.fact_events f ON f.geo_area_id_primary = g.geo_area_id
        AND f.reported_at >= v_date_filter
    LEFT JOIN public.v_fact_events_with_categories fc ON f.request_id = fc.request_id
    GROUP BY g.geo_area_id, g.geo_type, g.geo_id, g.geo_name, g.area_sqmi
    ON CONFLICT (geo_area_id, metric_date, time_window)
    DO UPDATE SET
        total_events = EXCLUDED.total_events,
        open_events = EXCLUDED.open_events,
        closed_events = EXCLUDED.closed_events,
        events_per_sqmi = EXCLUDED.events_per_sqmi,
        street_maintenance_count = EXCLUDED.street_maintenance_count,
        traffic_control_count = EXCLUDED.traffic_control_count,
        infrastructure_count = EXCLUDED.infrastructure_count,
        public_safety_count = EXCLUDED.public_safety_count,
        code_enforcement_count = EXCLUDED.code_enforcement_count,
        parks_recreation_count = EXCLUDED.parks_recreation_count,
        utilities_count = EXCLUDED.utilities_count,
        other_count = EXCLUDED.other_count,
        avg_response_hours = EXCLUDED.avg_response_hours,
        median_response_hours = EXCLUDED.median_response_hours,
        pct_events_open = EXCLUDED.pct_events_open,
        earliest_report = EXCLUDED.earliest_report,
        latest_report = EXCLUDED.latest_report,
        event_count_for_metric = EXCLUDED.event_count_for_metric,
        updated_at = CURRENT_TIMESTAMP;

    SELECT COUNT(DISTINCT geo_area_id) INTO v_areas_updated
    FROM public.agg_geo_metrics
    WHERE metric_date = p_metric_date AND time_window = p_time_window;

    SELECT COUNT(*) INTO v_metrics_inserted
    FROM public.agg_geo_metrics
    WHERE metric_date = p_metric_date AND time_window = p_time_window;

    RETURN QUERY SELECT v_areas_updated, v_metrics_inserted, v_metrics_inserted;
END;
$$ LANGUAGE plpgsql;

-- View: Choropleth-ready data for map rendering (User Story 3.3)
-- Join geographic polygons with latest metrics for Felt or other map tools
CREATE OR REPLACE VIEW public.v_geo_choropleth_data AS
SELECT
    g.geo_area_id,
    g.geo_type,
    g.geo_id,
    g.geo_name,
    g.geometry,
    g.area_sqmi,
    g.population,
    m.total_events,
    m.open_events,
    m.closed_events,
    m.events_per_sqmi,
    m.avg_response_hours,
    m.median_response_hours,
    m.pct_events_open,
    m.metric_date,
    m.time_window,
    m.street_maintenance_count,
    m.traffic_control_count,
    m.infrastructure_count,
    m.public_safety_count,
    m.code_enforcement_count,
    m.parks_recreation_count,
    m.utilities_count,
    m.other_count
FROM public.dim_geo_area g
LEFT JOIN LATERAL (
    SELECT *
    FROM public.agg_geo_metrics
    WHERE agg_geo_metrics.geo_area_id = g.geo_area_id
    AND agg_geo_metrics.time_window = 'ALL_TIME'
    ORDER BY metric_date DESC
    LIMIT 1
) m ON TRUE
ORDER BY g.geo_type, g.geo_id;

-- View: Top problem areas by event density (User Story 3.3)
CREATE OR REPLACE VIEW public.v_geo_hotspots AS
SELECT
    ROW_NUMBER() OVER (ORDER BY m.events_per_sqmi DESC) as rank,
    g.geo_type,
    g.geo_name,
    m.events_per_sqmi,
    m.total_events,
    m.avg_response_hours,
    m.pct_events_open,
    m.metric_date
FROM public.agg_geo_metrics m
JOIN public.dim_geo_area g ON m.geo_area_id = g.geo_area_id
WHERE m.time_window = 'ALL_TIME'
AND m.metric_date = (SELECT MAX(metric_date) FROM public.agg_geo_metrics WHERE time_window = 'ALL_TIME')
ORDER BY m.events_per_sqmi DESC
LIMIT 25;

-- View: Service response comparison by area (User Story 3.3)
CREATE OR REPLACE VIEW public.v_geo_response_comparison AS
SELECT
    g.geo_type,
    g.geo_name,
    m.total_events,
    m.closed_events,
    m.avg_response_hours,
    m.median_response_hours,
    ROUND(100.0 * m.closed_events / NULLIF(m.total_events, 0), 1) as pct_closed,
    m.metric_date
FROM public.agg_geo_metrics m
JOIN public.dim_geo_area g ON m.geo_area_id = g.geo_area_id
WHERE m.time_window = 'ALL_TIME'
AND m.metric_date = (SELECT MAX(metric_date) FROM public.agg_geo_metrics WHERE time_window = 'ALL_TIME')
AND m.total_events > 0
ORDER BY m.avg_response_hours DESC;
