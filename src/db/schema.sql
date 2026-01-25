-- Memphis Civic Pulse Database Schema
-- PostgreSQL with PostGIS extension

-- Enable PostGIS extension
CREATE EXTENSION IF NOT EXISTS postgis;

-- Raw events table (stores raw API payloads)
CREATE TABLE IF NOT EXISTS public.raw_events (
    -- Primary key
    id BIGSERIAL PRIMARY KEY,

    -- Source tracking (User Story 1.2 requirement)
    source_system VARCHAR(50) NOT NULL DEFAULT 'memphis_311',
    source_object_id VARCHAR(100) NOT NULL,

    -- Raw payload (User Story 1.2 requirement)
    raw_payload JSONB NOT NULL,

    -- Metadata
    ingested_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,

    -- Unique constraint for idempotency (User Story 1.2 requirement)
    CONSTRAINT unique_source_record UNIQUE (source_system, source_object_id)
);

-- Indexes for performance
CREATE INDEX IF NOT EXISTS idx_raw_events_source_id
    ON public.raw_events(source_system, source_object_id);

CREATE INDEX IF NOT EXISTS idx_raw_events_ingested_at
    ON public.raw_events(ingested_at);

-- Processed requests table (normalized from raw_events)
CREATE TABLE IF NOT EXISTS public.requests_raw (
    request_id VARCHAR(50) PRIMARY KEY,
    request_type VARCHAR(100),
    description TEXT,
    submission_date TIMESTAMP,
    resolution_date TIMESTAMP,
    latitude NUMERIC(10, 8),
    longitude NUMERIC(11, 8),
    geocoding_method VARCHAR(50),
    geocoding_confidence NUMERIC(3, 2),
    source_system VARCHAR(50),
    address TEXT,
    status VARCHAR(50),
    ward VARCHAR(50),
    zipcode VARCHAR(10),
    agency_responsible VARCHAR(100),
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,

    -- Foreign key to raw event
    raw_event_id BIGINT REFERENCES public.raw_events(id)
);

-- Indexes for queries
CREATE INDEX IF NOT EXISTS idx_requests_raw_type
    ON public.requests_raw(request_type);

CREATE INDEX IF NOT EXISTS idx_requests_raw_status
    ON public.requests_raw(status);

CREATE INDEX IF NOT EXISTS idx_requests_raw_submission_date
    ON public.requests_raw(submission_date);

-- Spatial index (for future aggregation by census tracts)
CREATE INDEX IF NOT EXISTS idx_requests_raw_location
    ON public.requests_raw USING GIST (
        ST_SetSRID(ST_MakePoint(longitude, latitude), 4326)
    ) WHERE latitude IS NOT NULL AND longitude IS NOT NULL;

-- Census tracts reference table (2020 Census)
CREATE TABLE IF NOT EXISTS public.census_tracts_2020 (
    tract_geoid VARCHAR(12) PRIMARY KEY,
    tract_id VARCHAR(10),
    tract_name VARCHAR(100),
    county_fips VARCHAR(5),
    state_fips VARCHAR(2),
    geometry GEOMETRY(POLYGON, 4326),
    land_area_sqmi NUMERIC(10, 2),
    population_2020 INTEGER,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);

-- Spatial index for tract boundaries
CREATE INDEX IF NOT EXISTS idx_census_tracts_geometry
    ON public.census_tracts_2020 USING GIST (geometry);

-- Request categories reference table
CREATE TABLE IF NOT EXISTS public.request_categories (
    request_type VARCHAR(100) PRIMARY KEY,
    description TEXT,
    is_included_in_analysis BOOLEAN DEFAULT TRUE,
    category_group VARCHAR(50),
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);

-- Pipeline run log table (User Story 1.3: run logging & data freshness)
CREATE TABLE IF NOT EXISTS public.pipeline_runs (
    -- Primary key
    run_id BIGSERIAL PRIMARY KEY,

    -- Run metadata
    pipeline_name VARCHAR(100) NOT NULL,
    started_at TIMESTAMP NOT NULL,
    completed_at TIMESTAMP,
    duration_seconds NUMERIC(10, 2),

    -- Run status
    status VARCHAR(20) NOT NULL,  -- 'running', 'success', 'failed'
    error_message TEXT,

    -- Run metrics (User Story 1.3 requirement)
    records_fetched INTEGER DEFAULT 0,
    records_inserted INTEGER DEFAULT 0,
    records_skipped INTEGER DEFAULT 0,
    records_failed INTEGER DEFAULT 0,

    -- Data freshness metrics (User Story 1.3 requirement)
    max_event_date TIMESTAMP,
    data_lag_days NUMERIC(5, 1),

    -- Configuration snapshot
    config_snapshot JSONB,

    -- Metadata
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);

-- Indexes for run log queries
CREATE INDEX IF NOT EXISTS idx_pipeline_runs_pipeline_name
    ON public.pipeline_runs(pipeline_name);

CREATE INDEX IF NOT EXISTS idx_pipeline_runs_started_at
    ON public.pipeline_runs(started_at DESC);

CREATE INDEX IF NOT EXISTS idx_pipeline_runs_status
    ON public.pipeline_runs(status);

-- Aggregated data views will be created separately
-- See src/pipeline/aggregation.py for view definitions
