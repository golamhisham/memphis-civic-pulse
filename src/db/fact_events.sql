-- User Story 2.1: Create canonical "clean" fact events
-- Standardized fact_events table with normalized data for BI

-- Normalized request status mapping
CREATE TABLE IF NOT EXISTS public.status_mapping (
    source_status VARCHAR(100) PRIMARY KEY,
    canonical_status VARCHAR(50) NOT NULL,
    is_open BOOLEAN NOT NULL,
    is_closed BOOLEAN NOT NULL,
    description TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Populate status mapping with common variations
INSERT INTO public.status_mapping (source_status, canonical_status, is_open, is_closed, description)
VALUES
    ('Open', 'OPEN', TRUE, FALSE, 'Request is open/active'),
    ('open', 'OPEN', TRUE, FALSE, 'Request is open/active'),
    ('OPEN', 'OPEN', TRUE, FALSE, 'Request is open/active'),
    ('In Progress', 'IN_PROGRESS', TRUE, FALSE, 'Request is being worked on'),
    ('In progress', 'IN_PROGRESS', TRUE, FALSE, 'Request is being worked on'),
    ('IN_PROGRESS', 'IN_PROGRESS', TRUE, FALSE, 'Request is being worked on'),
    ('Pending', 'PENDING', TRUE, FALSE, 'Request is pending action'),
    ('pending', 'PENDING', TRUE, FALSE, 'Request is pending action'),
    ('PENDING', 'PENDING', TRUE, FALSE, 'Request is pending action'),
    ('Closed', 'CLOSED', FALSE, TRUE, 'Request is closed/resolved'),
    ('closed', 'CLOSED', FALSE, TRUE, 'Request is closed/resolved'),
    ('CLOSED', 'CLOSED', FALSE, TRUE, 'Request is closed/resolved'),
    ('Resolved', 'CLOSED', FALSE, TRUE, 'Request is closed/resolved'),
    ('resolved', 'CLOSED', FALSE, TRUE, 'Request is closed/resolved'),
    ('RESOLVED', 'CLOSED', FALSE, TRUE, 'Request is closed/resolved'),
    ('Completed', 'CLOSED', FALSE, TRUE, 'Request is closed/resolved'),
    ('completed', 'CLOSED', FALSE, TRUE, 'Request is closed/resolved'),
    ('COMPLETED', 'CLOSED', FALSE, TRUE, 'Request is closed/resolved'),
    ('Cancelled', 'CANCELLED', FALSE, TRUE, 'Request was cancelled'),
    ('cancelled', 'CANCELLED', FALSE, TRUE, 'Request was cancelled'),
    ('CANCELLED', 'CANCELLED', FALSE, TRUE, 'Request was cancelled'),
    ('Duplicate', 'DUPLICATE', FALSE, TRUE, 'Request is a duplicate'),
    ('duplicate', 'DUPLICATE', FALSE, TRUE, 'Request is a duplicate'),
    ('DUPLICATE', 'DUPLICATE', FALSE, TRUE, 'Request is a duplicate'),
    (NULL, 'UNKNOWN', TRUE, FALSE, 'Status is missing/unknown')
ON CONFLICT DO NOTHING;

-- Request type standardization table
CREATE TABLE IF NOT EXISTS public.request_type_mapping (
    source_type VARCHAR(100) PRIMARY KEY,
    canonical_type VARCHAR(50) NOT NULL,
    category_group VARCHAR(50) NOT NULL,
    description TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Canonical fact_events view (User Story 2.1)
-- Standardized, cleaned data for BI and analytics
CREATE OR REPLACE VIEW public.v_fact_events AS
SELECT
    -- Keys
    r.request_id,
    r.raw_event_id,

    -- Request details (normalized)
    COALESCE(t.canonical_type, r.request_type, 'UNKNOWN') as request_type_normalized,
    COALESCE(t.category_group, 'OTHER') as request_category,
    COALESCE(s.canonical_status, 'UNKNOWN') as status_normalized,

    -- Status flags (User Story 2.1 derived fields)
    COALESCE(s.is_open, r.status IS NULL OR r.status NOT IN ('Closed', 'closed', 'CLOSED', 'Resolved', 'resolved', 'RESOLVED', 'Completed', 'completed', 'COMPLETED', 'Cancelled', 'cancelled', 'CANCELLED', 'Duplicate', 'duplicate', 'DUPLICATE')) as is_open,
    COALESCE(s.is_closed, r.status IN ('Closed', 'closed', 'CLOSED', 'Resolved', 'resolved', 'RESOLVED', 'Completed', 'completed', 'COMPLETED', 'Cancelled', 'cancelled', 'CANCELLED', 'Duplicate', 'duplicate', 'DUPLICATE')) as is_closed,

    -- Standardized timestamps (User Story 2.1)
    r.submission_date as reported_at,
    r.resolution_date as closed_at,

    -- Response time (User Story 2.1 derived field)
    CASE
        WHEN r.resolution_date IS NOT NULL
        THEN EXTRACT(EPOCH FROM (r.resolution_date - r.submission_date)) / 3600.0
        ELSE NULL
    END as response_hours,

    -- Location
    r.latitude,
    r.longitude,
    r.address,
    r.ward,
    r.zipcode,

    -- Source metadata
    r.source_system,
    r.geocoding_confidence,
    r.geocoding_method,

    -- Timestamps
    r.submission_date,
    r.resolution_date,
    r.created_at,
    CURRENT_TIMESTAMP as fact_event_created_at

FROM public.requests_raw r
LEFT JOIN public.request_type_mapping t ON r.request_type = t.source_type
LEFT JOIN public.status_mapping s ON r.status = s.source_status;

-- Materialized fact_events table for performance (optional)
CREATE TABLE IF NOT EXISTS public.fact_events AS
SELECT * FROM public.v_fact_events;

-- Index for fact_events
CREATE INDEX IF NOT EXISTS idx_fact_events_request_id
    ON public.fact_events(request_id);

CREATE INDEX IF NOT EXISTS idx_fact_events_status
    ON public.fact_events(status_normalized);

CREATE INDEX IF NOT EXISTS idx_fact_events_reported_at
    ON public.fact_events(reported_at DESC);

CREATE INDEX IF NOT EXISTS idx_fact_events_is_open
    ON public.fact_events(is_open);

-- Refresh function to update fact_events from raw
CREATE OR REPLACE FUNCTION public.refresh_fact_events()
RETURNS TABLE(records_updated BIGINT) AS $$
BEGIN
    DELETE FROM public.fact_events;
    INSERT INTO public.fact_events
    SELECT * FROM public.v_fact_events;
    RETURN QUERY SELECT COUNT(*) FROM public.fact_events;
END;
$$ LANGUAGE plpgsql;

-- Summary view for BI reporting
CREATE OR REPLACE VIEW public.v_fact_events_summary AS
SELECT
    status_normalized,
    request_type_normalized,
    COUNT(*) as event_count,
    COUNT(CASE WHEN is_open THEN 1 END) as open_count,
    COUNT(CASE WHEN is_closed THEN 1 END) as closed_count,
    AVG(response_hours) as avg_response_hours,
    MIN(reported_at) as earliest_report,
    MAX(reported_at) as latest_report
FROM public.v_fact_events
GROUP BY status_normalized, request_type_normalized
ORDER BY event_count DESC;
