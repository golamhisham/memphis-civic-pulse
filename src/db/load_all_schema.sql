-- Memphis Civic Pulse - Master Schema Loading Script
-- This file loads all database schema files in the correct order
-- Execute this single file in PgAdmin to set up the entire database
-- Created: January 23, 2026

-- ============================================================================
-- STEP 1: schema.sql - Core tables
-- ============================================================================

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


-- ============================================================================
-- STEP 2: fact_events.sql - Fact table and status mappings
-- ============================================================================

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

-- ============================================================================
-- STEP 3: dim_request_type.sql - Request type dimension table
-- ============================================================================

-- Dimension table for request types (User Story 2.2)
CREATE TABLE IF NOT EXISTS public.dim_request_type (
    request_type_id BIGSERIAL PRIMARY KEY,
    source_type VARCHAR(100) NOT NULL UNIQUE,
    canonical_type VARCHAR(100) NOT NULL,
    category_group VARCHAR(50) NOT NULL,
    category_description TEXT,
    is_active BOOLEAN DEFAULT TRUE,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Create indexes
CREATE INDEX IF NOT EXISTS idx_dim_request_type_source
    ON public.dim_request_type(source_type);

CREATE INDEX IF NOT EXISTS idx_dim_request_type_category
    ON public.dim_request_type(category_group);

-- Pre-populate with common Memphis 311 request types and categories
-- Organized into 8 human-friendly buckets for readability (User Story 2.2)

-- 1. STREET_MAINTENANCE
INSERT INTO public.dim_request_type (source_type, canonical_type, category_group, category_description)
VALUES
    ('Pothole', 'Pothole', 'STREET_MAINTENANCE', 'Damaged pavement - potholes and cracks'),
    ('pothole', 'Pothole', 'STREET_MAINTENANCE', 'Damaged pavement - potholes and cracks'),
    ('POTHOLE', 'Pothole', 'STREET_MAINTENANCE', 'Damaged pavement - potholes and cracks'),
    ('Road Damage', 'Road Damage', 'STREET_MAINTENANCE', 'Damaged pavement - potholes and cracks'),
    ('Pavement', 'Pavement', 'STREET_MAINTENANCE', 'Damaged pavement - potholes and cracks'),
    ('Street Repair', 'Street Repair', 'STREET_MAINTENANCE', 'Damaged pavement - potholes and cracks'),
    ('Asphalt', 'Asphalt', 'STREET_MAINTENANCE', 'Damaged pavement - potholes and cracks')
ON CONFLICT DO NOTHING;

-- 2. TRAFFIC_CONTROL
INSERT INTO public.dim_request_type (source_type, canonical_type, category_group, category_description)
VALUES
    ('Traffic Signal', 'Traffic Signal', 'TRAFFIC_CONTROL', 'Traffic signals, markings, and signs'),
    ('traffic signal', 'Traffic Signal', 'TRAFFIC_CONTROL', 'Traffic signals, markings, and signs'),
    ('TRAFFIC_SIGNAL', 'Traffic Signal', 'TRAFFIC_CONTROL', 'Traffic signals, markings, and signs'),
    ('Street Sign', 'Street Sign', 'TRAFFIC_CONTROL', 'Traffic signals, markings, and signs'),
    ('street sign', 'Street Sign', 'TRAFFIC_CONTROL', 'Traffic signals, markings, and signs'),
    ('Parking Sign', 'Parking Sign', 'TRAFFIC_CONTROL', 'Traffic signals, markings, and signs'),
    ('Lane Marking', 'Lane Marking', 'TRAFFIC_CONTROL', 'Traffic signals, markings, and signs'),
    ('Striping', 'Striping', 'TRAFFIC_CONTROL', 'Traffic signals, markings, and signs')
ON CONFLICT DO NOTHING;

-- 3. INFRASTRUCTURE
INSERT INTO public.dim_request_type (source_type, canonical_type, category_group, category_description)
VALUES
    ('Sidewalk', 'Sidewalk', 'INFRASTRUCTURE', 'Sidewalks, curbs, and drainage issues'),
    ('sidewalk', 'Sidewalk', 'INFRASTRUCTURE', 'Sidewalks, curbs, and drainage issues'),
    ('SIDEWALK', 'Sidewalk', 'INFRASTRUCTURE', 'Sidewalks, curbs, and drainage issues'),
    ('Curb', 'Curb', 'INFRASTRUCTURE', 'Sidewalks, curbs, and drainage issues'),
    ('Drainage', 'Drainage', 'INFRASTRUCTURE', 'Sidewalks, curbs, and drainage issues'),
    ('Sewer', 'Sewer', 'INFRASTRUCTURE', 'Sidewalks, curbs, and drainage issues'),
    ('Storm Drain', 'Storm Drain', 'INFRASTRUCTURE', 'Sidewalks, curbs, and drainage issues'),
    ('Water Main', 'Water Main', 'INFRASTRUCTURE', 'Sidewalks, curbs, and drainage issues')
ON CONFLICT DO NOTHING;

-- 4. PUBLIC_SAFETY
INSERT INTO public.dim_request_type (source_type, canonical_type, category_group, category_description)
VALUES
    ('Streetlight', 'Streetlight', 'PUBLIC_SAFETY', 'Street lighting and hazard reporting'),
    ('streetlight', 'Streetlight', 'PUBLIC_SAFETY', 'Street lighting and hazard reporting'),
    ('STREETLIGHT', 'Streetlight', 'PUBLIC_SAFETY', 'Street lighting and hazard reporting'),
    ('Street Light', 'Streetlight', 'PUBLIC_SAFETY', 'Street lighting and hazard reporting'),
    ('Hazard', 'Hazard', 'PUBLIC_SAFETY', 'Street lighting and hazard reporting'),
    ('Traffic Hazard', 'Traffic Hazard', 'PUBLIC_SAFETY', 'Street lighting and hazard reporting'),
    ('Safety Issue', 'Safety Issue', 'PUBLIC_SAFETY', 'Street lighting and hazard reporting')
ON CONFLICT DO NOTHING;

-- 5. CODE_ENFORCEMENT
INSERT INTO public.dim_request_type (source_type, canonical_type, category_group, category_description)
VALUES
    ('Code Violation', 'Code Violation', 'CODE_ENFORCEMENT', 'Building code and property violations'),
    ('code violation', 'Code Violation', 'CODE_ENFORCEMENT', 'Building code and property violations'),
    ('CODE_VIOLATION', 'Code Violation', 'CODE_ENFORCEMENT', 'Building code and property violations'),
    ('Building Violation', 'Building Violation', 'CODE_ENFORCEMENT', 'Building code and property violations'),
    ('Property Condition', 'Property Condition', 'CODE_ENFORCEMENT', 'Building code and property violations'),
    ('Overgrown', 'Overgrown', 'CODE_ENFORCEMENT', 'Building code and property violations'),
    ('Blight', 'Blight', 'CODE_ENFORCEMENT', 'Building code and property violations'),
    ('Condemned Building', 'Condemned Building', 'CODE_ENFORCEMENT', 'Building code and property violations')
ON CONFLICT DO NOTHING;

-- 6. PARKS_RECREATION
INSERT INTO public.dim_request_type (source_type, canonical_type, category_group, category_description)
VALUES
    ('Park', 'Park', 'PARKS_RECREATION', 'Parks, recreation areas, and green space maintenance'),
    ('park', 'Park', 'PARKS_RECREATION', 'Parks, recreation areas, and green space maintenance'),
    ('PARK', 'Park', 'PARKS_RECREATION', 'Parks, recreation areas, and green space maintenance'),
    ('Recreation', 'Recreation', 'PARKS_RECREATION', 'Parks, recreation areas, and green space maintenance'),
    ('Playground', 'Playground', 'PARKS_RECREATION', 'Parks, recreation areas, and green space maintenance'),
    ('Tree', 'Tree', 'PARKS_RECREATION', 'Parks, recreation areas, and green space maintenance'),
    ('Vegetation', 'Vegetation', 'PARKS_RECREATION', 'Parks, recreation areas, and green space maintenance'),
    ('Graffiti', 'Graffiti', 'PARKS_RECREATION', 'Parks, recreation areas, and green space maintenance')
ON CONFLICT DO NOTHING;

-- 7. UTILITIES
INSERT INTO public.dim_request_type (source_type, canonical_type, category_group, category_description)
VALUES
    ('Utility', 'Utility', 'UTILITIES', 'Utility lines, poles, and outages'),
    ('utility', 'Utility', 'UTILITIES', 'Utility lines, poles, and outages'),
    ('UTILITY', 'Utility', 'UTILITIES', 'Utility lines, poles, and outages'),
    ('Power Line', 'Power Line', 'UTILITIES', 'Utility lines, poles, and outages'),
    ('Electric', 'Electric', 'UTILITIES', 'Utility lines, poles, and outages'),
    ('Pole', 'Pole', 'UTILITIES', 'Utility lines, poles, and outages'),
    ('Downed Line', 'Downed Line', 'UTILITIES', 'Utility lines, poles, and outages')
ON CONFLICT DO NOTHING;

-- 8. OTHER (catch-all)
INSERT INTO public.dim_request_type (source_type, canonical_type, category_group, category_description)
VALUES
    ('Other', 'Other', 'OTHER', 'Miscellaneous requests not fitting other categories'),
    ('other', 'Other', 'OTHER', 'Miscellaneous requests not fitting other categories'),
    ('OTHER', 'Other', 'OTHER', 'Miscellaneous requests not fitting other categories'),
    ('General', 'General', 'OTHER', 'Miscellaneous requests not fitting other categories'),
    ('Feedback', 'Feedback', 'OTHER', 'Miscellaneous requests not fitting other categories'),
    ('Comment', 'Comment', 'OTHER', 'Miscellaneous requests not fitting other categories')
ON CONFLICT DO NOTHING;

-- ============================================================================
-- STEP 4: dim_geo_area.sql - Geographic area dimension
-- ============================================================================

-- Geographic area dimension (User Story 3.1)
CREATE TABLE IF NOT EXISTS public.dim_geo_area (
    geo_area_id BIGSERIAL PRIMARY KEY,
    geo_type VARCHAR(50) NOT NULL,  -- 'CENSUS_TRACT', 'ZIP_CODE', 'WARD', 'NEIGHBORHOOD'
    geo_id VARCHAR(100) NOT NULL,   -- Identifier (GEOID, zip code, ward number, etc.)
    geo_name VARCHAR(255) NOT NULL, -- Human-readable name
    geometry GEOMETRY(POLYGON, 4326) NOT NULL,  -- User Story 3.1: Valid geometry in consistent projection (WGS84)
    area_sqmi NUMERIC(10, 2),       -- Area in square miles
    population INTEGER,              -- Population (from Census if available)
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(geo_type, geo_id)
);

-- Spatial index for fast point-in-polygon queries (User Story 3.1)
CREATE INDEX IF NOT EXISTS idx_dim_geo_area_geometry
    ON public.dim_geo_area USING GIST(geometry);

CREATE INDEX IF NOT EXISTS idx_dim_geo_area_type_id
    ON public.dim_geo_area(geo_type, geo_id);

CREATE INDEX IF NOT EXISTS idx_dim_geo_area_type
    ON public.dim_geo_area(geo_type);

-- Documentation: Geometry and projection (User Story 3.1)
CREATE TABLE IF NOT EXISTS public.geo_area_documentation (
    doc_id SERIAL PRIMARY KEY,
    geo_type VARCHAR(50) NOT NULL UNIQUE,
    description TEXT,
    source TEXT,
    projection VARCHAR(100),  -- Projection (e.g., WGS84)
    srid INTEGER,             -- SRID (4326 for WGS84)
    data_refresh_frequency VARCHAR(50),
    notes TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Document each geo type (User Story 3.1)
INSERT INTO public.geo_area_documentation
    (geo_type, description, source, projection, srid, data_refresh_frequency, notes)
VALUES
    ('CENSUS_TRACT',
     '2020 U.S. Census Bureau tract boundaries for Shelby County, TN',
     'TIGER/Line Files from Census Bureau (https://www.census.gov/cgi-bin/geo/shapefiles)',
     'WGS84 (EPSG:4326)',
     4326,
     'Decennial (every 10 years)',
     'Standard geographies used for demographic data joins. Covers all Memphis jurisdictions.'),
    ('ZIP_CODE',
     'ZIP Code boundaries covering Memphis area',
     'USPS/Esri ZIP Code boundaries',
     'WGS84 (EPSG:4326)',
     4326,
     'Annual',
     'Used for mail delivery and general geographic reference. May have overlaps.'),
    ('WARD',
     'Memphis City Council ward boundaries',
     'City of Memphis GIS Department',
     'WGS84 (EPSG:4326)',
     4326,
     'As needed (when wards change)',
     'Political boundaries for representation. Useful for city governance analysis.'),
    ('NEIGHBORHOOD',
     'Neighborhood boundaries defined by City of Memphis',
     'City of Memphis GIS Department',
     'WGS84 (EPSG:4326)',
     4326,
     'As needed',
     'Community-recognized neighborhoods for local analysis.')
ON CONFLICT DO NOTHING;

-- View for geographic area summary
CREATE OR REPLACE VIEW public.v_geo_areas_summary AS
SELECT
    g.geo_type,
    COUNT(*) as area_count,
    SUM(g.area_sqmi) as total_area_sqmi,
    AVG(g.population) as avg_population,
    MIN(g.created_at) as first_loaded,
    MAX(g.updated_at) as last_updated
FROM public.dim_geo_area g
GROUP BY g.geo_type
ORDER BY g.geo_type;

-- Validation view: Check geometry validity (User Story 3.1)
CREATE OR REPLACE VIEW public.v_geo_areas_validation AS
SELECT
    geo_type,
    geo_id,
    geo_name,
    ST_IsValid(geometry) as geometry_valid,
    ST_IsEmpty(geometry) as geometry_empty,
    ST_Area(geography(geometry), TRUE) / 2.59e6 as calculated_area_sqmi,
    ST_AsText(ST_Envelope(geometry)) as bbox
FROM public.dim_geo_area
ORDER BY geo_type, geo_id;

-- ============================================================================
-- STEP 5: geo_joins.sql - Geographic joins and match rate views
-- ============================================================================

-- Table to store fact_events with geo assignments (User Story 3.2)
CREATE TABLE IF NOT EXISTS public.fact_events_geo (
    fact_event_geo_id BIGSERIAL PRIMARY KEY,
    request_id VARCHAR(50) NOT NULL,
    geo_area_id_primary BIGINT,  -- WARD assignment
    geo_area_id_secondary BIGINT, -- ZIP_CODE assignment
    match_status VARCHAR(20),    -- 'MATCHED', 'UNMATCHED', 'ERROR'
    match_error VARCHAR(255),    -- Reason for failure
    matched_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (request_id) REFERENCES public.requests_raw(request_id),
    FOREIGN KEY (geo_area_id_primary) REFERENCES public.dim_geo_area(geo_area_id),
    FOREIGN KEY (geo_area_id_secondary) REFERENCES public.dim_geo_area(geo_area_id)
);

CREATE INDEX IF NOT EXISTS idx_fact_events_geo_request_id
    ON public.fact_events_geo(request_id);

CREATE INDEX IF NOT EXISTS idx_fact_events_geo_primary
    ON public.fact_events_geo(geo_area_id_primary);

CREATE INDEX IF NOT EXISTS idx_fact_events_geo_secondary
    ON public.fact_events_geo(geo_area_id_secondary);

-- Main fact_events table - combines requests with geo and status fields
CREATE TABLE IF NOT EXISTS public.fact_events (
    request_id VARCHAR(50) PRIMARY KEY,
    request_type_normalized VARCHAR(100),
    category_group VARCHAR(50),
    status_normalized VARCHAR(50),
    is_open BOOLEAN,
    is_closed BOOLEAN,
    reported_at TIMESTAMP,
    closed_at TIMESTAMP,
    response_hours NUMERIC(10, 2),
    latitude NUMERIC(10, 8),
    longitude NUMERIC(11, 8),
    address TEXT,
    ward VARCHAR(50),
    zipcode VARCHAR(10),
    source_system VARCHAR(50),
    geocoding_confidence NUMERIC(3, 2),
    geocoding_method VARCHAR(50),
    geo_area_id_primary BIGINT,
    geo_area_id_secondary BIGINT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (geo_area_id_primary) REFERENCES public.dim_geo_area(geo_area_id),
    FOREIGN KEY (geo_area_id_secondary) REFERENCES public.dim_geo_area(geo_area_id)
);

CREATE INDEX IF NOT EXISTS idx_fact_events_category
    ON public.fact_events(category_group);

CREATE INDEX IF NOT EXISTS idx_fact_events_status
    ON public.fact_events(status_normalized);

CREATE INDEX IF NOT EXISTS idx_fact_events_reported_at
    ON public.fact_events(reported_at DESC);

CREATE INDEX IF NOT EXISTS idx_fact_events_geo_primary
    ON public.fact_events(geo_area_id_primary);

-- View: Geographic join statistics (User Story 3.2)
CREATE OR REPLACE VIEW public.v_geo_join_statistics AS
SELECT
    COUNT(*) as total_events,
    SUM(CASE WHEN latitude IS NOT NULL AND longitude IS NOT NULL THEN 1 ELSE 0 END) as events_with_location,
    SUM(CASE WHEN geo_area_id_primary IS NOT NULL THEN 1 ELSE 0 END) as events_matched,
    SUM(CASE WHEN latitude IS NOT NULL AND longitude IS NOT NULL AND geo_area_id_primary IS NULL THEN 1 ELSE 0 END) as events_unmatched,
    ROUND(100.0 * SUM(CASE WHEN geo_area_id_primary IS NOT NULL THEN 1 ELSE 0 END) /
          NULLIF(SUM(CASE WHEN latitude IS NOT NULL AND longitude IS NOT NULL THEN 1 ELSE 0 END), 0), 2) as match_rate_pct
FROM public.fact_events;

-- View: Unmatched events for investigation (User Story 3.2)
CREATE OR REPLACE VIEW public.v_geo_unmatched_events AS
SELECT
    f.request_id,
    f.request_type_normalized,
    f.reported_at,
    f.latitude,
    f.longitude,
    f.address,
    CASE
        WHEN f.latitude IS NULL OR f.longitude IS NULL THEN 'Missing coordinates'
        WHEN f.geo_area_id_primary IS NULL THEN 'Outside all boundaries'
        ELSE 'Other'
    END as geo_join_error
FROM public.fact_events f
WHERE (f.latitude IS NULL OR f.longitude IS NULL OR f.geo_area_id_primary IS NULL)
ORDER BY f.reported_at DESC;

-- View: Match rate by request type
CREATE OR REPLACE VIEW public.v_geo_match_rate_by_type AS
SELECT
    f.request_type_normalized,
    COUNT(*) as total_events,
    SUM(CASE WHEN f.latitude IS NOT NULL AND f.longitude IS NOT NULL THEN 1 ELSE 0 END) as with_location,
    SUM(CASE WHEN f.geo_area_id_primary IS NOT NULL THEN 1 ELSE 0 END) as matched,
    ROUND(100.0 * SUM(CASE WHEN f.geo_area_id_primary IS NOT NULL THEN 1 ELSE 0 END) /
          NULLIF(SUM(CASE WHEN f.latitude IS NOT NULL AND f.longitude IS NOT NULL THEN 1 ELSE 0 END), 0), 2) as match_rate_pct
FROM public.fact_events f
WHERE f.latitude IS NOT NULL AND f.longitude IS NOT NULL
GROUP BY f.request_type_normalized
ORDER BY match_rate_pct DESC;

-- View: Match rate by category
CREATE OR REPLACE VIEW public.v_geo_match_rate_by_category AS
SELECT
    f.category_group,
    COUNT(*) as total_events,
    SUM(CASE WHEN f.latitude IS NOT NULL AND f.longitude IS NOT NULL THEN 1 ELSE 0 END) as with_location,
    SUM(CASE WHEN f.geo_area_id_primary IS NOT NULL THEN 1 ELSE 0 END) as matched,
    ROUND(100.0 * SUM(CASE WHEN f.geo_area_id_primary IS NOT NULL THEN 1 ELSE 0 END) /
          NULLIF(SUM(CASE WHEN f.latitude IS NOT NULL AND f.longitude IS NOT NULL THEN 1 ELSE 0 END), 0), 2) as match_rate_pct
FROM public.fact_events f
WHERE f.latitude IS NOT NULL AND f.longitude IS NOT NULL
GROUP BY f.category_group
ORDER BY match_rate_pct DESC;

-- ============================================================================
-- STEP 6: geo_metrics.sql - Geographic aggregations
-- ============================================================================

-- Materialized table for geo metrics (User Story 3.3)
CREATE TABLE IF NOT EXISTS public.agg_geo_metrics (
    agg_id BIGSERIAL PRIMARY KEY,
    geo_area_id BIGINT NOT NULL,
    geo_type VARCHAR(50),
    time_window VARCHAR(20),  -- 'ALL_TIME', 'LAST_7', 'LAST_30', 'LAST_90', 'YTD'
    total_events INTEGER DEFAULT 0,
    open_events INTEGER DEFAULT 0,
    closed_events INTEGER DEFAULT 0,
    avg_response_hours NUMERIC(10, 2),
    median_response_hours NUMERIC(10, 2),
    pct_events_open NUMERIC(5, 2),
    street_maintenance_count INTEGER DEFAULT 0,
    traffic_control_count INTEGER DEFAULT 0,
    infrastructure_count INTEGER DEFAULT 0,
    public_safety_count INTEGER DEFAULT 0,
    code_enforcement_count INTEGER DEFAULT 0,
    parks_recreation_count INTEGER DEFAULT 0,
    utilities_count INTEGER DEFAULT 0,
    other_count INTEGER DEFAULT 0,
    metric_date TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (geo_area_id) REFERENCES public.dim_geo_area(geo_area_id),
    UNIQUE(geo_area_id, time_window)
);

CREATE INDEX IF NOT EXISTS idx_agg_geo_metrics_geo_area
    ON public.agg_geo_metrics(geo_area_id);

CREATE INDEX IF NOT EXISTS idx_agg_geo_metrics_time_window
    ON public.agg_geo_metrics(time_window);

CREATE INDEX IF NOT EXISTS idx_agg_geo_metrics_metric_date
    ON public.agg_geo_metrics(metric_date);

-- View: Choropleth data ready for Felt (User Story 3.3)
CREATE OR REPLACE VIEW public.v_geo_choropleth_data AS
SELECT
    g.geo_area_id,
    g.geo_type,
    g.geo_id,
    g.geo_name,
    g.geometry,
    g.area_sqmi,
    m.total_events,
    m.open_events,
    m.closed_events,
    ROUND(m.total_events::NUMERIC / NULLIF(g.area_sqmi, 0), 2) as events_per_sqmi,
    m.avg_response_hours,
    m.median_response_hours,
    ROUND(100.0 * m.open_events / NULLIF(m.total_events, 0), 2) as pct_events_open,
    m.street_maintenance_count,
    m.traffic_control_count,
    m.infrastructure_count,
    m.public_safety_count,
    m.code_enforcement_count,
    m.parks_recreation_count,
    m.utilities_count,
    m.other_count,
    m.time_window,
    m.metric_date
FROM public.agg_geo_metrics m
JOIN public.dim_geo_area g ON m.geo_area_id = g.geo_area_id
ORDER BY m.time_window, m.metric_date DESC;

-- ============================================================================
-- STEP 7: views.sql - Monitoring and data freshness views
-- ============================================================================

-- Data freshness view
CREATE OR REPLACE VIEW public.v_data_freshness AS
SELECT
    'raw_events' as table_name,
    COUNT(*) as record_count,
    MAX(ingested_at) as last_update,
    NOW() - MAX(ingested_at) as age
FROM public.raw_events
UNION ALL
SELECT
    'fact_events',
    COUNT(*),
    MAX(created_at),
    NOW() - MAX(created_at)
FROM public.fact_events
UNION ALL
SELECT
    'agg_geo_metrics',
    COUNT(*),
    MAX(metric_date),
    NOW() - MAX(metric_date)
FROM public.agg_geo_metrics;

-- Latest pipeline run view
CREATE OR REPLACE VIEW public.v_latest_pipeline_run AS
SELECT
    pipeline_name,
    started_at,
    completed_at,
    status,
    records_inserted,
    records_skipped,
    records_failed,
    error_message,
    MAX(started_at) as run_timestamp
FROM public.pipeline_runs
GROUP BY pipeline_name, started_at, completed_at, status, records_inserted, records_skipped, records_failed, error_message
ORDER BY started_at DESC
LIMIT 5;

-- ============================================================================
-- STEP 8: agg_tables.sql - Aggregation tables
-- ============================================================================

-- Daily aggregation by category
CREATE TABLE IF NOT EXISTS public.agg_daily_by_category (
    agg_id BIGSERIAL PRIMARY KEY,
    aggregation_date DATE NOT NULL,
    category_group VARCHAR(50) NOT NULL,
    total_count INTEGER DEFAULT 0,
    open_count INTEGER DEFAULT 0,
    closed_count INTEGER DEFAULT 0,
    avg_response_hours NUMERIC(10, 2),
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_agg_daily_category_date
    ON public.agg_daily_by_category(aggregation_date, category_group);

-- Monthly aggregation
CREATE TABLE IF NOT EXISTS public.agg_monthly_summary (
    agg_id BIGSERIAL PRIMARY KEY,
    year_month VARCHAR(7),  -- 'YYYY-MM'
    total_requests INTEGER DEFAULT 0,
    open_requests INTEGER DEFAULT 0,
    closed_requests INTEGER DEFAULT 0,
    avg_response_time_hours NUMERIC(10, 2),
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_agg_monthly_year_month
    ON public.agg_monthly_summary(year_month);

-- Category summary view
CREATE OR REPLACE VIEW public.v_category_summary AS
SELECT
    category_group,
    COUNT(*) as total_count,
    SUM(CASE WHEN is_open THEN 1 ELSE 0 END) as open_count,
    SUM(CASE WHEN is_closed THEN 1 ELSE 0 END) as closed_count,
    AVG(response_hours) as avg_response_hours,
    MAX(reported_at) as most_recent
FROM public.fact_events
GROUP BY category_group
ORDER BY total_count DESC;

-- ============================================================================
-- STEP 9: point_layer.sql - Point layer views for Felt
-- ============================================================================

-- Point layer by time window
CREATE OR REPLACE VIEW public.v_point_layer_by_time_window AS
SELECT
    f.request_id,
    f.request_type_normalized,
    f.category_group,
    f.reported_at,
    f.closed_at,
    f.latitude,
    f.longitude,
    f.address,
    f.status_normalized as status_display,
    f.response_hours as response_time_hours,
    f.ward,
    f.zipcode,
    CASE
        WHEN NOW() - f.reported_at < INTERVAL '7 days' THEN 'LAST_7'
        WHEN NOW() - f.reported_at < INTERVAL '30 days' THEN 'LAST_30'
        WHEN NOW() - f.reported_at < INTERVAL '90 days' THEN 'LAST_90'
        WHEN EXTRACT(YEAR FROM f.reported_at) = EXTRACT(YEAR FROM NOW()) THEN 'YTD'
        ELSE 'ALL_TIME'
    END as time_window
FROM public.fact_events f
WHERE f.latitude IS NOT NULL AND f.longitude IS NOT NULL;

-- Open issues view
CREATE OR REPLACE VIEW public.v_point_layer_open_issues AS
SELECT
    f.request_id,
    f.request_type_normalized,
    f.category_group,
    f.reported_at,
    f.latitude,
    f.longitude,
    f.address,
    EXTRACT(DAY FROM NOW() - f.reported_at) as days_open
FROM public.fact_events f
WHERE f.is_open = TRUE
AND f.latitude IS NOT NULL AND f.longitude IS NOT NULL
ORDER BY f.reported_at ASC;

-- Point layer summary
CREATE OR REPLACE VIEW public.v_point_layer_summary AS
SELECT
    COUNT(*) as total_visible_points,
    SUM(CASE WHEN is_open THEN 1 ELSE 0 END) as open_count,
    SUM(CASE WHEN is_closed THEN 1 ELSE 0 END) as closed_count,
    MIN(reported_at) as oldest_point,
    MAX(reported_at) as newest_point,
    COUNT(DISTINCT category_group) as categories_represented,
    AVG(CASE WHEN is_closed THEN response_hours END) as avg_response_hours_closed
FROM public.fact_events
WHERE latitude IS NOT NULL AND longitude IS NOT NULL;

-- ============================================================================
-- STEP 10: choropleth_layers.sql - Choropleth layer views
-- ============================================================================

-- Volume layer choropleth view
CREATE OR REPLACE VIEW public.v_choropleth_volume_layer AS
SELECT
    g.geo_area_id,
    g.geo_type,
    g.geo_id,
    g.geo_name,
    g.geometry,
    m.total_events as request_count,
    m.events_per_sqmi as request_density,
    m.open_events,
    m.closed_events,
    m.pct_events_open as percent_open,
    CASE
        WHEN m.street_maintenance_count > m.traffic_control_count
             AND m.street_maintenance_count > m.infrastructure_count
             AND m.street_maintenance_count > m.public_safety_count THEN 'STREET_MAINTENANCE'
        WHEN m.traffic_control_count > m.infrastructure_count THEN 'TRAFFIC_CONTROL'
        ELSE 'OTHER'
    END as dominant_category,
    CASE
        WHEN m.events_per_sqmi >= 50 THEN '#8B0000'
        WHEN m.events_per_sqmi >= 25 THEN '#FF0000'
        WHEN m.events_per_sqmi >= 10 THEN '#FFA500'
        WHEN m.events_per_sqmi >= 5 THEN '#FFFF00'
        WHEN m.events_per_sqmi > 0 THEN '#90EE90'
        ELSE '#CCCCCC'
    END as color_by_density,
    m.street_maintenance_count,
    m.traffic_control_count,
    m.infrastructure_count,
    m.public_safety_count,
    m.code_enforcement_count,
    m.parks_recreation_count,
    m.utilities_count,
    m.other_count,
    m.metric_date,
    m.time_window
FROM public.agg_geo_metrics m
JOIN public.dim_geo_area g ON m.geo_area_id = g.geo_area_id
WHERE m.time_window = 'ALL_TIME';

-- Response time equity signal choropleth
CREATE OR REPLACE VIEW public.v_choropleth_equity_response_time AS
SELECT
    g.geo_area_id,
    g.geo_name,
    g.geometry,
    m.avg_response_hours,
    m.median_response_hours,
    m.closed_events as closed_events_in_period,
    CASE
        WHEN m.median_response_hours >= 168 THEN '#8B0000'
        WHEN m.median_response_hours >= 72 THEN '#FF0000'
        WHEN m.median_response_hours >= 48 THEN '#FFA500'
        WHEN m.median_response_hours >= 24 THEN '#FFFF00'
        WHEN m.median_response_hours >= 6 THEN '#90EE90'
        ELSE '#006400'
    END as color_by_response_time,
    CASE
        WHEN m.median_response_hours >= 72 THEN 'EQUITY_CONCERN'
        WHEN m.median_response_hours >= 24 THEN 'MONITOR'
        ELSE 'GOOD'
    END as response_time_signal,
    m.total_events,
    m.open_events,
    m.pct_events_open
FROM public.agg_geo_metrics m
JOIN public.dim_geo_area g ON m.geo_area_id = g.geo_area_id
WHERE m.time_window = 'ALL_TIME';

-- Backlog equity signal choropleth
CREATE OR REPLACE VIEW public.v_choropleth_equity_backlog AS
SELECT
    g.geo_area_id,
    g.geo_name,
    g.geometry,
    m.total_events,
    m.open_events,
    m.pct_events_open as percent_open,
    m.avg_response_hours as avg_days_open,
    m.metric_date as oldest_open_request,
    CASE
        WHEN m.pct_events_open >= 30 THEN '#8B0000'
        WHEN m.pct_events_open >= 20 THEN '#FF0000'
        WHEN m.pct_events_open >= 10 THEN '#FFA500'
        WHEN m.pct_events_open >= 5 THEN '#FFFF00'
        WHEN m.pct_events_open > 1 THEN '#90EE90'
        ELSE '#006400'
    END as color_by_backlog,
    CASE
        WHEN m.pct_events_open >= 20 THEN 'CAPACITY_CONCERN'
        WHEN m.pct_events_open >= 10 THEN 'ELEVATED'
        ELSE 'HEALTHY'
    END as backlog_signal,
    m.median_response_hours as median_days_open
FROM public.agg_geo_metrics m
JOIN public.dim_geo_area g ON m.geo_area_id = g.geo_area_id
WHERE m.time_window = 'ALL_TIME';

-- Choropleth layer reference and interpretation guide
CREATE OR REPLACE VIEW public.v_choropleth_layer_reference AS
SELECT
    1 as layer_id,
    'Request Volume Density' as layer_name,
    'Volume' as short_name,
    'Density of 311 requests by area (requests per square mile)' as description,
    'events_per_sqmi' as metric_field,
    'requests/sq mi' as metric_unit,
    'Number of service requests normalized by geographic area size' as metric_definition,
    'sequential' as color_scale_type,
    'Identify high-volume service areas for resource allocation' as intended_use,
    'Red = high volume; Green = low volume. Combine with response time to identify overburdened areas.' as interpretation_notes,
    'Density normalizes by area size, preventing large geographic areas from appearing to have more requests.' as caveats
UNION ALL
SELECT
    2,
    'Median Response Time (Equity Signal)',
    'Response Time',
    'Median hours to close 311 requests by area',
    'median_response_hours',
    'hours',
    'Time from report to closure, computed over closed requests only',
    'sequential',
    'Monitor service equity - areas with slow response may need additional resources',
    'Red (7+ days) = equity concern; Green (≤6h) = excellent service. Based on closed requests.',
    'Only includes closed requests; open requests with long durations are excluded from calculation.'
UNION ALL
SELECT
    3,
    'Open Request Backlog (Equity Signal)',
    'Backlog',
    'Percentage of requests still open by area',
    'percent_open',
    '% of total',
    'Open requests as percentage of all requests in the area',
    'sequential',
    'Identify areas with service backlog and capacity constraints',
    'Red (>30% open) = capacity crisis; Green (0-1%) = keeping pace. High backlog + high volume = critical.',
    'Percentage computed as (open_count / total_count) * 100. Tracks service throughput, not speed.'
ORDER BY layer_id;

-- Data quality view for choropleth layers
CREATE OR REPLACE VIEW public.v_choropleth_data_quality AS
SELECT
    m.time_window as layer_name,
    COUNT(CASE WHEN m.total_events > 0 THEN 1 END) as areas_with_data,
    COUNT(*) as total_areas,
    ROUND(100.0 * COUNT(CASE WHEN m.total_events > 0 THEN 1 END) / COUNT(*), 1) as data_coverage_pct,
    MAX(m.total_events) as max_events_in_area,
    AVG(m.total_events) as avg_events_per_area,
    MAX(ROUND(m.total_events::NUMERIC / NULLIF(g.area_sqmi, 0), 2)) as max_density
FROM public.agg_geo_metrics m
JOIN public.dim_geo_area g ON m.geo_area_id = g.geo_area_id
GROUP BY m.time_window
ORDER BY m.time_window;

-- ============================================================================
-- Schema Loading Complete
-- ============================================================================

-- Print completion message
\echo '✓ Memphis Civic Pulse Schema Loading Complete!'
\echo '✓ All tables, indexes, and views created successfully.'
\echo ''
\echo 'Next steps:'
\echo '1. Run data ingestion: python -m src.pipeline.ingest'
\echo '2. Process and normalize data: python -m src.pipeline.process'
\echo '3. Run spatial joins: python -m src.pipeline.spatial'
\echo '4. Export visualization layers: python -m src.pipeline.felt'
\echo ''
