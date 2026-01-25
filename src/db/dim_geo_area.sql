-- User Story 3.1: Load polygon boundaries into the database
-- Geographic dimension with tract/ZIP/neighborhood polygons for spatial aggregation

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
    ST_Area(geography(geometry), TRUE) / 2.59e6 as calculated_area_sqmi,  -- Convert m² to sq mi
    ST_AsText(ST_Envelope(geometry)) as bbox
FROM public.dim_geo_area
ORDER BY geo_type, geo_id;

-- Helper function: Point-in-polygon lookup (User Story 3.1)
-- Find which geographic area(s) contain a given point
CREATE OR REPLACE FUNCTION public.find_geo_areas(
    p_latitude NUMERIC,
    p_longitude NUMERIC,
    p_geo_type VARCHAR DEFAULT NULL
)
RETURNS TABLE(
    geo_area_id BIGINT,
    geo_type VARCHAR,
    geo_id VARCHAR,
    geo_name VARCHAR
) AS $$
BEGIN
    RETURN QUERY
    SELECT
        g.geo_area_id,
        g.geo_type,
        g.geo_id,
        g.geo_name
    FROM public.dim_geo_area g
    WHERE ST_Contains(
        g.geometry,
        ST_SetSRID(ST_Point(p_longitude, p_latitude), 4326)
    )
    AND (p_geo_type IS NULL OR g.geo_type = p_geo_type)
    ORDER BY g.geo_type, g.geo_id;
END;
$$ LANGUAGE plpgsql;

-- Helper function: Calculate area statistics
CREATE OR REPLACE FUNCTION public.calculate_geo_stats()
RETURNS TABLE(
    geo_type VARCHAR,
    total_areas BIGINT,
    total_area_sqmi NUMERIC,
    avg_area_sqmi NUMERIC
) AS $$
BEGIN
    RETURN QUERY
    SELECT
        g.geo_type,
        COUNT(*) as total_areas,
        SUM(g.area_sqmi) as total_area_sqmi,
        AVG(g.area_sqmi) as avg_area_sqmi
    FROM public.dim_geo_area g
    GROUP BY g.geo_type
    ORDER BY g.geo_type;
END;
$$ LANGUAGE plpgsql;

-- Notes on loading data (User Story 3.1):
-- To load polygon data, use INSERT with ST_GeomFromText or ST_GeomFromGeoJSON:
--
-- Example: Load Census Tracts from GeoJSON:
-- INSERT INTO public.dim_geo_area
--     (geo_type, geo_id, geo_name, geometry, area_sqmi, population)
-- SELECT
--     'CENSUS_TRACT' as geo_type,
--     properties->>'GEOID' as geo_id,
--     properties->>'NAME' as geo_name,
--     ST_GeomFromGeoJSON(geometry) as geometry,
--     (properties->>'ALAND')::NUMERIC / 2.59e6 as area_sqmi,
--     (properties->>'POPULATION')::INTEGER as population
-- FROM jsonb_to_recordset(geojson_data) AS x(properties jsonb, geometry jsonb);
