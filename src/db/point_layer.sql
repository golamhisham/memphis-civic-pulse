-- User Story 4.1: Publish point layer (recent events)
-- Points filterable by time window and category group with popup attributes

-- View: Recent events as GeoJSON-ready points (User Story 4.1)
-- Last 30 days, ordered by recency, includes all attributes for popups
CREATE OR REPLACE VIEW public.v_point_layer_recent AS
SELECT
    request_id,
    request_type_normalized,
    category_group,
    reported_at,
    closed_at,
    latitude,
    longitude,
    address,
    status_normalized,
    is_open,
    is_closed,
    response_hours,
    ward,
    zipcode,
    CASE
        WHEN is_closed THEN ROUND(response_hours::NUMERIC, 1)
        ELSE NULL
    END as response_time_hours,
    CASE
        WHEN is_closed THEN 'CLOSED'
        WHEN is_open THEN 'OPEN'
        ELSE 'UNKNOWN'
    END as status_display,
    ST_SetSRID(ST_Point(longitude, latitude), 4326) as geometry
FROM public.fact_events
WHERE latitude IS NOT NULL
AND longitude IS NOT NULL
AND reported_at >= (CURRENT_TIMESTAMP - INTERVAL '30 days')
ORDER BY reported_at DESC;

-- View: All-time events as points (filterable by time window)
CREATE OR REPLACE VIEW public.v_point_layer_all_time AS
SELECT
    request_id,
    request_type_normalized,
    category_group,
    reported_at,
    closed_at,
    latitude,
    longitude,
    address,
    status_normalized,
    is_open,
    is_closed,
    response_hours,
    ward,
    zipcode,
    CASE
        WHEN is_closed THEN ROUND(response_hours::NUMERIC, 1)
        ELSE NULL
    END as response_time_hours,
    CASE
        WHEN is_closed THEN 'CLOSED'
        WHEN is_open THEN 'OPEN'
        ELSE 'UNKNOWN'
    END as status_display,
    ST_SetSRID(ST_Point(longitude, latitude), 4326) as geometry
FROM public.fact_events
WHERE latitude IS NOT NULL
AND longitude IS NOT NULL
ORDER BY reported_at DESC;

-- View: Points by time window (User Story 4.1)
-- Enables dynamic filtering by time range
CREATE OR REPLACE VIEW public.v_point_layer_by_time_window AS
SELECT
    request_id,
    request_type_normalized,
    category_group,
    reported_at,
    latitude,
    longitude,
    address,
    status_display,
    response_time_hours,
    geometry,
    -- Time window classification
    CASE
        WHEN reported_at >= (CURRENT_TIMESTAMP - INTERVAL '7 days') THEN 'LAST_7'
        WHEN reported_at >= (CURRENT_TIMESTAMP - INTERVAL '30 days') THEN 'LAST_30'
        WHEN reported_at >= (CURRENT_TIMESTAMP - INTERVAL '90 days') THEN 'LAST_90'
        WHEN reported_at >= DATE_TRUNC('year', CURRENT_DATE)::TIMESTAMP THEN 'YTD'
        ELSE 'OLDER'
    END as time_window
FROM (
    SELECT
        request_id,
        request_type_normalized,
        category_group,
        reported_at,
        latitude,
        longitude,
        address,
        CASE
            WHEN is_closed THEN 'CLOSED'
            WHEN is_open THEN 'OPEN'
            ELSE 'UNKNOWN'
        END as status_display,
        CASE
            WHEN is_closed THEN ROUND(response_hours::NUMERIC, 1)
            ELSE NULL
        END as response_time_hours,
        ST_SetSRID(ST_Point(longitude, latitude), 4326) as geometry
    FROM public.fact_events
    WHERE latitude IS NOT NULL AND longitude IS NOT NULL
) x;

-- View: Points by category group (User Story 4.1)
-- Filter by one or more category groups for focused analysis
CREATE OR REPLACE VIEW public.v_point_layer_by_category AS
SELECT
    request_id,
    request_type_normalized,
    category_group,
    reported_at,
    closed_at,
    latitude,
    longitude,
    address,
    status_display,
    response_time_hours,
    geometry,
    -- Category color codes for map styling
    CASE
        WHEN category_group = 'STREET_MAINTENANCE' THEN '#FF6B6B'
        WHEN category_group = 'TRAFFIC_CONTROL' THEN '#4ECDC4'
        WHEN category_group = 'INFRASTRUCTURE' THEN '#45B7D1'
        WHEN category_group = 'PUBLIC_SAFETY' THEN '#FFA07A'
        WHEN category_group = 'CODE_ENFORCEMENT' THEN '#98D8C8'
        WHEN category_group = 'PARKS_RECREATION' THEN '#F7DC6F'
        WHEN category_group = 'UTILITIES' THEN '#BB8FCE'
        WHEN category_group = 'OTHER' THEN '#95A5A6'
        ELSE '#CCCCCC'
    END as category_color
FROM (
    SELECT
        request_id,
        request_type_normalized,
        category_group,
        reported_at,
        closed_at,
        latitude,
        longitude,
        address,
        CASE
            WHEN is_closed THEN 'CLOSED'
            WHEN is_open THEN 'OPEN'
            ELSE 'UNKNOWN'
        END as status_display,
        CASE
            WHEN is_closed THEN ROUND(response_hours::NUMERIC, 1)
            ELSE NULL
        END as response_time_hours,
        ST_SetSRID(ST_Point(longitude, latitude), 4326) as geometry
    FROM public.fact_events
    WHERE latitude IS NOT NULL AND longitude IS NOT NULL
) x;

-- View: Open (unresolved) points only (User Story 4.1)
-- Highlights active issues needing attention
CREATE OR REPLACE VIEW public.v_point_layer_open_issues AS
SELECT
    request_id,
    request_type_normalized,
    category_group,
    reported_at,
    latitude,
    longitude,
    address,
    'OPEN' as status_display,
    NULL::NUMERIC as response_time_hours,
    ST_SetSRID(ST_Point(longitude, latitude), 4326) as geometry,
    DATE_PART('day', CURRENT_TIMESTAMP - reported_at)::INTEGER as days_open
FROM public.fact_events
WHERE latitude IS NOT NULL
AND longitude IS NOT NULL
AND is_open = TRUE
ORDER BY reported_at ASC;  -- Oldest first

-- View: Recently closed points (User Story 4.1)
-- Shows completed work for context
CREATE OR REPLACE VIEW public.v_point_layer_recently_closed AS
SELECT
    request_id,
    request_type_normalized,
    category_group,
    reported_at,
    closed_at,
    latitude,
    longitude,
    address,
    'CLOSED' as status_display,
    ROUND(response_hours::NUMERIC, 1) as response_time_hours,
    ST_SetSRID(ST_Point(longitude, latitude), 4326) as geometry,
    DATE_PART('day', closed_at - reported_at)::INTEGER as days_to_resolve
FROM public.fact_events
WHERE latitude IS NOT NULL
AND longitude IS NOT NULL
AND is_closed = TRUE
AND closed_at >= (CURRENT_TIMESTAMP - INTERVAL '30 days')
ORDER BY closed_at DESC;

-- View: Slow-response open issues (User Story 4.1)
-- Highlights backlog items with high wait times
CREATE OR REPLACE VIEW public.v_point_layer_slow_open_issues AS
SELECT
    request_id,
    request_type_normalized,
    category_group,
    reported_at,
    latitude,
    longitude,
    address,
    'OPEN (SLOW)' as status_display,
    NULL::NUMERIC as response_time_hours,
    ST_SetSRID(ST_Point(longitude, latitude), 4326) as geometry,
    DATE_PART('day', CURRENT_TIMESTAMP - reported_at)::INTEGER as days_open,
    'High Priority' as priority
FROM public.fact_events
WHERE latitude IS NOT NULL
AND longitude IS NOT NULL
AND is_open = TRUE
AND DATE_PART('day', CURRENT_TIMESTAMP - reported_at) >= 30  -- Open 30+ days
ORDER BY reported_at ASC;

-- Table: Point layer snapshots (for Felt map versions)
-- Store point data at specific time points for historical versions
CREATE TABLE IF NOT EXISTS public.point_layer_snapshot (
    snapshot_id BIGSERIAL PRIMARY KEY,
    snapshot_date TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    time_window VARCHAR(50),  -- 'LAST_7', 'LAST_30', 'LAST_90', 'YTD', 'ALL_TIME'
    category_filter VARCHAR(50),  -- Category group filter, NULL for all
    status_filter VARCHAR(50),  -- 'OPEN', 'CLOSED', 'ALL'
    point_count BIGINT,
    geojson_url TEXT,  -- URL where GeoJSON export is stored
    metadata_json JSONB,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_point_layer_snapshot_date
    ON public.point_layer_snapshot(snapshot_date DESC);

-- Function: Generate GeoJSON export from point layer (User Story 4.1)
-- Returns GeoJSON FeatureCollection suitable for Felt import
CREATE OR REPLACE FUNCTION public.generate_point_layer_geojson(
    p_time_window VARCHAR DEFAULT 'LAST_30',
    p_category_group VARCHAR DEFAULT NULL,
    p_status VARCHAR DEFAULT 'ALL'
)
RETURNS JSON AS $$
DECLARE
    v_geojson JSON;
BEGIN
    SELECT json_build_object(
        'type', 'FeatureCollection',
        'features', json_agg(
            json_build_object(
                'type', 'Feature',
                'geometry', json_build_object(
                    'type', 'Point',
                    'coordinates', json_build_array(longitude, latitude)
                ),
                'properties', json_build_object(
                    'request_id', request_id,
                    'type', request_type_normalized,
                    'category', category_group,
                    'reported_date', reported_at::DATE,
                    'status', status_display,
                    'address', address,
                    'response_hours', response_time_hours,
                    'days_open', CASE WHEN is_open THEN
                        DATE_PART('day', CURRENT_TIMESTAMP - reported_at)::INTEGER
                        ELSE NULL END
                )
            )
        )
    ) INTO v_geojson
    FROM (
        SELECT
            f.request_id,
            f.request_type_normalized,
            fc.category_group,
            f.reported_at,
            f.latitude,
            f.longitude,
            f.address,
            CASE
                WHEN f.is_closed THEN 'CLOSED'
                WHEN f.is_open THEN 'OPEN'
                ELSE 'UNKNOWN'
            END as status_display,
            CASE WHEN f.is_closed THEN ROUND(f.response_hours::NUMERIC, 1)
                ELSE NULL END as response_time_hours,
            f.is_open,
            f.is_closed
        FROM public.fact_events f
        LEFT JOIN public.v_fact_events_with_categories fc ON f.request_id = fc.request_id
        WHERE f.latitude IS NOT NULL AND f.longitude IS NOT NULL
        AND CASE
            WHEN p_time_window = 'LAST_7' THEN f.reported_at >= (CURRENT_TIMESTAMP - INTERVAL '7 days')
            WHEN p_time_window = 'LAST_30' THEN f.reported_at >= (CURRENT_TIMESTAMP - INTERVAL '30 days')
            WHEN p_time_window = 'LAST_90' THEN f.reported_at >= (CURRENT_TIMESTAMP - INTERVAL '90 days')
            WHEN p_time_window = 'YTD' THEN f.reported_at >= DATE_TRUNC('year', CURRENT_DATE)::TIMESTAMP
            ELSE TRUE
        END
        AND (p_category_group IS NULL OR fc.category_group = p_category_group)
        AND (p_status = 'ALL' OR
             (p_status = 'OPEN' AND f.is_open) OR
             (p_status = 'CLOSED' AND f.is_closed))
        ORDER BY f.reported_at DESC
    ) points;

    RETURN v_geojson;
END;
$$ LANGUAGE plpgsql;

-- View: Point layer summary statistics (User Story 4.1)
-- For dashboard/info panel on map
CREATE OR REPLACE VIEW public.v_point_layer_summary AS
SELECT
    COUNT(*) as total_visible_points,
    COUNT(CASE WHEN status_display = 'OPEN' THEN 1 END) as open_count,
    COUNT(CASE WHEN status_display = 'CLOSED' THEN 1 END) as closed_count,
    MIN(reported_at) as oldest_point,
    MAX(reported_at) as newest_point,
    COUNT(DISTINCT category_group) as categories_represented,
    ROUND(AVG(response_time_hours), 1) as avg_response_hours_closed
FROM (
    SELECT
        CASE
            WHEN is_closed THEN 'CLOSED'
            WHEN is_open THEN 'OPEN'
            ELSE 'UNKNOWN'
        END as status_display,
        category_group,
        reported_at,
        CASE WHEN is_closed THEN response_hours ELSE NULL END as response_time_hours,
        is_open,
        is_closed
    FROM public.v_fact_events_with_categories
    WHERE latitude IS NOT NULL AND longitude IS NOT NULL
    AND reported_at >= (CURRENT_TIMESTAMP - INTERVAL '30 days')
) x;
