-- User Story 3.2: Point-in-polygon join
-- Assign each event to geographic areas and track match rates

-- Add geo columns to fact_events if they don't exist
ALTER TABLE public.fact_events
ADD COLUMN IF NOT EXISTS geo_area_id_primary BIGINT,
ADD COLUMN IF NOT EXISTS geo_area_id_ward BIGINT,
ADD COLUMN IF NOT EXISTS geo_area_id_zip BIGINT,
ADD COLUMN IF NOT EXISTS geo_matched_any BOOLEAN DEFAULT FALSE,
ADD COLUMN IF NOT EXISTS geo_match_count INTEGER DEFAULT 0,
ADD COLUMN IF NOT EXISTS geo_join_error TEXT;

-- Create indexes for geo joins
CREATE INDEX IF NOT EXISTS idx_fact_events_geo_primary
    ON public.fact_events(geo_area_id_primary);
CREATE INDEX IF NOT EXISTS idx_fact_events_geo_ward
    ON public.fact_events(geo_area_id_ward);
CREATE INDEX IF NOT EXISTS idx_fact_events_geo_zip
    ON public.fact_events(geo_area_id_zip);
CREATE INDEX IF NOT EXISTS idx_fact_events_geo_matched
    ON public.fact_events(geo_matched_any);

-- Helper function: Perform point-in-polygon join for fact_events (User Story 3.2)
-- Returns match statistics (matched count, unmatched count, match rate)
CREATE OR REPLACE FUNCTION public.refresh_fact_events_geo_joins()
RETURNS TABLE(
    total_events BIGINT,
    events_with_location BIGINT,
    events_matched BIGINT,
    events_unmatched BIGINT,
    match_rate_pct NUMERIC,
    primary_geo_type VARCHAR
) AS $$
DECLARE
    v_total_events BIGINT;
    v_with_location BIGINT;
    v_matched BIGINT;
    v_unmatched BIGINT;
    v_match_rate NUMERIC;
    v_geo_type VARCHAR;
BEGIN
    -- Get primary geo type (use WARD as primary for aggregation)
    v_geo_type := 'WARD';

    -- Count totals
    SELECT COUNT(*) INTO v_total_events FROM public.fact_events;
    SELECT COUNT(*) INTO v_with_location FROM public.fact_events
        WHERE latitude IS NOT NULL AND longitude IS NOT NULL;

    -- Reset geo columns
    UPDATE public.fact_events
    SET
        geo_area_id_primary = NULL,
        geo_area_id_ward = NULL,
        geo_area_id_zip = NULL,
        geo_matched_any = FALSE,
        geo_match_count = 0,
        geo_join_error = NULL;

    -- Perform point-in-polygon joins using spatial index
    -- Primary join: Find primary geographic area (WARD)
    UPDATE public.fact_events f
    SET
        geo_area_id_primary = g.geo_area_id,
        geo_area_id_ward = CASE
            WHEN g.geo_type = 'WARD' THEN g.geo_area_id
            ELSE NULL
        END,
        geo_matched_any = TRUE,
        geo_match_count = 1
    FROM (
        SELECT DISTINCT ON (f2.request_id)
            f2.request_id,
            g2.geo_area_id,
            g2.geo_type
        FROM public.fact_events f2
        CROSS JOIN LATERAL (
            SELECT g3.geo_area_id, g3.geo_type
            FROM public.dim_geo_area g3
            WHERE g3.geo_type = v_geo_type
            AND ST_Contains(
                g3.geometry,
                ST_SetSRID(ST_Point(f2.longitude, f2.latitude), 4326)
            )
            LIMIT 1
        ) g2
        WHERE f2.latitude IS NOT NULL AND f2.longitude IS NOT NULL
    ) g
    WHERE f.request_id = g.request_id;

    -- Secondary join: Find ZIP code area for matched events
    UPDATE public.fact_events f
    SET
        geo_area_id_zip = g.geo_area_id,
        geo_match_count = geo_match_count + 1
    FROM (
        SELECT DISTINCT ON (f2.request_id)
            f2.request_id,
            g2.geo_area_id
        FROM public.fact_events f2
        CROSS JOIN LATERAL (
            SELECT g3.geo_area_id
            FROM public.dim_geo_area g3
            WHERE g3.geo_type = 'ZIP_CODE'
            AND ST_Contains(
                g3.geometry,
                ST_SetSRID(ST_Point(f2.longitude, f2.latitude), 4326)
            )
            LIMIT 1
        ) g2
        WHERE f2.latitude IS NOT NULL AND f2.longitude IS NOT NULL
    ) g
    WHERE f.request_id = g.request_id;

    -- Count results
    SELECT COUNT(*) INTO v_matched FROM public.fact_events WHERE geo_matched_any = TRUE;
    v_unmatched := v_with_location - v_matched;
    v_match_rate := CASE
        WHEN v_with_location > 0 THEN ROUND(100.0 * v_matched / v_with_location, 2)
        ELSE 0
    END;

    -- Return statistics
    RETURN QUERY SELECT v_total_events, v_with_location, v_matched, v_unmatched, v_match_rate, v_geo_type;
END;
$$ LANGUAGE plpgsql;

-- View: Match statistics summary (User Story 3.2)
CREATE OR REPLACE VIEW public.v_geo_join_statistics AS
SELECT
    COUNT(*) as total_events,
    COUNT(CASE WHEN latitude IS NOT NULL AND longitude IS NOT NULL THEN 1 END) as events_with_location,
    COUNT(CASE WHEN geo_matched_any THEN 1 END) as events_matched,
    COUNT(CASE WHEN latitude IS NOT NULL AND longitude IS NOT NULL AND NOT geo_matched_any THEN 1 END) as events_unmatched,
    ROUND(100.0 * COUNT(CASE WHEN geo_matched_any THEN 1 END)
        / NULLIF(COUNT(CASE WHEN latitude IS NOT NULL AND longitude IS NOT NULL THEN 1 END), 0), 2) as match_rate_pct
FROM public.fact_events;

-- View: Unmatched events for investigation (User Story 3.2)
CREATE OR REPLACE VIEW public.v_geo_unmatched_events AS
SELECT
    request_id,
    request_type_normalized,
    reported_at,
    latitude,
    longitude,
    address,
    geo_join_error
FROM public.fact_events
WHERE latitude IS NOT NULL
AND longitude IS NOT NULL
AND NOT geo_matched_any
ORDER BY reported_at DESC
LIMIT 1000;

-- View: Match rate by request type (User Story 3.2)
CREATE OR REPLACE VIEW public.v_geo_match_rate_by_type AS
SELECT
    request_type_normalized,
    COUNT(*) as event_count,
    COUNT(CASE WHEN latitude IS NOT NULL AND longitude IS NOT NULL THEN 1 END) as with_location,
    COUNT(CASE WHEN geo_matched_any THEN 1 END) as matched,
    ROUND(100.0 * COUNT(CASE WHEN geo_matched_any THEN 1 END)
        / NULLIF(COUNT(CASE WHEN latitude IS NOT NULL AND longitude IS NOT NULL THEN 1 END), 0), 2) as match_rate_pct
FROM public.fact_events
WHERE latitude IS NOT NULL AND longitude IS NOT NULL
GROUP BY request_type_normalized
ORDER BY match_rate_pct DESC;

-- View: Match rate by category (User Story 3.2)
CREATE OR REPLACE VIEW public.v_geo_match_rate_by_category AS
SELECT
    category_group,
    COUNT(*) as event_count,
    COUNT(CASE WHEN latitude IS NOT NULL AND longitude IS NOT NULL THEN 1 END) as with_location,
    COUNT(CASE WHEN geo_matched_any THEN 1 END) as matched,
    ROUND(100.0 * COUNT(CASE WHEN geo_matched_any THEN 1 END)
        / NULLIF(COUNT(CASE WHEN latitude IS NOT NULL AND longitude IS NOT NULL THEN 1 END), 0), 2) as match_rate_pct
FROM public.v_fact_events_with_categories
WHERE latitude IS NOT NULL AND longitude IS NOT NULL
GROUP BY category_group
ORDER BY match_rate_pct DESC;
