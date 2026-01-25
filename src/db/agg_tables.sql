-- User Story 2.3: Create BI-ready aggregated tables/views
-- Stable aggregation outputs for fast dashboard refresh

-- Time-based aggregations (for trend analysis)
CREATE TABLE IF NOT EXISTS public.agg_facts_by_date (
    agg_date DATE NOT NULL,
    total_requests INTEGER,
    new_requests INTEGER,
    closed_requests INTEGER,
    open_requests INTEGER,
    avg_response_hours NUMERIC,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (agg_date)
);

CREATE INDEX IF NOT EXISTS idx_agg_facts_by_date_date
    ON public.agg_facts_by_date(agg_date DESC);

-- Refresh daily aggregation
CREATE OR REPLACE VIEW public.v_agg_facts_by_date AS
SELECT
    DATE(f.reported_at) as agg_date,
    COUNT(*) as total_requests,
    COUNT(CASE WHEN f.reported_at = DATE(f.reported_at) THEN 1 END) as new_requests,
    COUNT(CASE WHEN f.is_closed AND DATE(f.closed_at) = DATE(f.reported_at) THEN 1 END) as closed_requests,
    COUNT(CASE WHEN f.is_open THEN 1 END) as open_requests,
    AVG(f.response_hours) as avg_response_hours
FROM public.v_fact_events f
GROUP BY DATE(f.reported_at)
ORDER BY agg_date DESC;

-- Monthly aggregations (for trend reports)
CREATE TABLE IF NOT EXISTS public.agg_facts_by_month (
    agg_year_month VARCHAR(7) NOT NULL,
    total_requests INTEGER,
    new_requests INTEGER,
    closed_requests INTEGER,
    avg_response_hours NUMERIC,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (agg_year_month)
);

CREATE INDEX IF NOT EXISTS idx_agg_facts_by_month_month
    ON public.agg_facts_by_month(agg_year_month DESC);

-- Refresh monthly aggregation
CREATE OR REPLACE VIEW public.v_agg_facts_by_month AS
SELECT
    TO_CHAR(DATE_TRUNC('month', f.reported_at), 'YYYY-MM') as agg_year_month,
    COUNT(*) as total_requests,
    COUNT(DISTINCT CASE WHEN DATE(f.reported_at) = DATE_TRUNC('month', f.reported_at)::DATE THEN f.request_id END) as new_requests,
    COUNT(CASE WHEN f.is_closed THEN 1 END) as closed_requests,
    AVG(f.response_hours) as avg_response_hours
FROM public.v_fact_events f
GROUP BY TO_CHAR(DATE_TRUNC('month', f.reported_at), 'YYYY-MM')
ORDER BY agg_year_month DESC;

-- Category trends (category + time)
CREATE TABLE IF NOT EXISTS public.agg_facts_by_category_date (
    agg_date DATE NOT NULL,
    category_group VARCHAR(50) NOT NULL,
    request_count INTEGER,
    open_count INTEGER,
    closed_count INTEGER,
    avg_response_hours NUMERIC,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (agg_date, category_group)
);

CREATE INDEX IF NOT EXISTS idx_agg_facts_category_date_date
    ON public.agg_facts_by_category_date(agg_date DESC);

CREATE INDEX IF NOT EXISTS idx_agg_facts_category_date_category
    ON public.agg_facts_by_category_date(category_group);

-- Refresh category by date aggregation
CREATE OR REPLACE VIEW public.v_agg_facts_by_category_date AS
SELECT
    DATE(f.reported_at) as agg_date,
    COALESCE(d.category_group, 'OTHER') as category_group,
    COUNT(*) as request_count,
    COUNT(CASE WHEN f.is_open THEN 1 END) as open_count,
    COUNT(CASE WHEN f.is_closed THEN 1 END) as closed_count,
    AVG(f.response_hours) as avg_response_hours
FROM public.v_fact_events f
LEFT JOIN public.dim_request_type d ON f.request_type_normalized = d.canonical_type
GROUP BY DATE(f.reported_at), COALESCE(d.category_group, 'OTHER')
ORDER BY agg_date DESC, category_group;

-- Status trends (status + time)
CREATE TABLE IF NOT EXISTS public.agg_facts_by_status_date (
    agg_date DATE NOT NULL,
    status_normalized VARCHAR(50) NOT NULL,
    request_count INTEGER,
    avg_response_hours NUMERIC,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (agg_date, status_normalized)
);

CREATE INDEX IF NOT EXISTS idx_agg_facts_status_date_date
    ON public.agg_facts_by_status_date(agg_date DESC);

CREATE INDEX IF NOT EXISTS idx_agg_facts_status_date_status
    ON public.agg_facts_by_status_date(status_normalized);

-- Refresh status by date aggregation
CREATE OR REPLACE VIEW public.v_agg_facts_by_status_date AS
SELECT
    DATE(f.reported_at) as agg_date,
    f.status_normalized,
    COUNT(*) as request_count,
    AVG(f.response_hours) as avg_response_hours
FROM public.v_fact_events f
GROUP BY DATE(f.reported_at), f.status_normalized
ORDER BY agg_date DESC, status_normalized;

-- Refresh function for all aggregations
CREATE OR REPLACE FUNCTION public.refresh_all_aggregations()
RETURNS TABLE(
    daily_records BIGINT,
    monthly_records BIGINT,
    category_date_records BIGINT,
    status_date_records BIGINT
) AS $$
BEGIN
    -- Refresh daily aggregation
    DELETE FROM public.agg_facts_by_date;
    INSERT INTO public.agg_facts_by_date
    SELECT * FROM public.v_agg_facts_by_date;

    -- Refresh monthly aggregation
    DELETE FROM public.agg_facts_by_month;
    INSERT INTO public.agg_facts_by_month
    SELECT * FROM public.v_agg_facts_by_month;

    -- Refresh category by date
    DELETE FROM public.agg_facts_by_category_date;
    INSERT INTO public.agg_facts_by_category_date
    SELECT * FROM public.v_agg_facts_by_category_date;

    -- Refresh status by date
    DELETE FROM public.agg_facts_by_status_date;
    INSERT INTO public.agg_facts_by_status_date
    SELECT * FROM public.v_agg_facts_by_status_date;

    RETURN QUERY
    SELECT
        (SELECT COUNT(*) FROM public.agg_facts_by_date),
        (SELECT COUNT(*) FROM public.agg_facts_by_month),
        (SELECT COUNT(*) FROM public.agg_facts_by_category_date),
        (SELECT COUNT(*) FROM public.agg_facts_by_status_date);
END;
$$ LANGUAGE plpgsql;

-- Geography rollups (User Story 2.3 - prepared for spatial join)
-- These will be populated in User Story 3.2 after loading polygon boundaries
CREATE TABLE IF NOT EXISTS public.agg_facts_by_geo_area (
    agg_date DATE NOT NULL,
    geo_area_id BIGINT NOT NULL,
    geo_area_type VARCHAR(50) NOT NULL,  -- 'CENSUS_TRACT', 'ZIP_CODE', 'WARD'
    request_count INTEGER,
    open_count INTEGER,
    closed_count INTEGER,
    avg_response_hours NUMERIC,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (agg_date, geo_area_id, geo_area_type)
);

CREATE INDEX IF NOT EXISTS idx_agg_facts_geo_date
    ON public.agg_facts_by_geo_area(agg_date DESC);

CREATE INDEX IF NOT EXISTS idx_agg_facts_geo_area
    ON public.agg_facts_by_geo_area(geo_area_id, geo_area_type);

-- BI-ready summary (no time dimension, just aggregates)
CREATE OR REPLACE VIEW public.v_bi_summary AS
SELECT
    (SELECT COUNT(*) FROM public.fact_events) as total_requests,
    (SELECT COUNT(*) FROM public.fact_events WHERE is_open = TRUE) as open_requests,
    (SELECT COUNT(*) FROM public.fact_events WHERE is_closed = TRUE) as closed_requests,
    (SELECT AVG(response_hours) FROM public.fact_events WHERE is_closed = TRUE) as avg_response_hours,
    (SELECT MIN(reported_at) FROM public.fact_events) as earliest_request,
    (SELECT MAX(reported_at) FROM public.fact_events) as latest_request,
    (SELECT COUNT(DISTINCT DATE(reported_at)) FROM public.fact_events) as days_with_requests;
