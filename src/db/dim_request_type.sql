-- User Story 2.2: Create request type mapping (rollups)
-- Maps raw request types to 6-10 human-friendly category buckets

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

-- 1. STREET_MAINTENANCE - Potholes, cracks, pavement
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

-- 2. TRAFFIC_CONTROL - Signals, markings, signs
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

-- 3. INFRASTRUCTURE - Sidewalks, curbs, drainage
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

-- 4. PUBLIC_SAFETY - Streetlights, hazards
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

-- 5. CODE_ENFORCEMENT - Building violations, property issues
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

-- 6. PARKS_RECREATION - Parks, recreation areas, green space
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

-- 7. UTILITIES - Water, gas, electric issues
INSERT INTO public.dim_request_type (source_type, canonical_type, category_group, category_description)
VALUES
    ('Water Main Break', 'Water Main Break', 'UTILITIES', 'Water, gas, electric, and utility infrastructure'),
    ('Gas Leak', 'Gas Leak', 'UTILITIES', 'Water, gas, electric, and utility infrastructure'),
    ('Electric', 'Electric', 'UTILITIES', 'Water, gas, electric, and utility infrastructure'),
    ('Utility', 'Utility', 'UTILITIES', 'Water, gas, electric, and utility infrastructure'),
    ('Service Line', 'Service Line', 'UTILITIES', 'Water, gas, electric, and utility infrastructure'),
    ('Meter', 'Meter', 'UTILITIES', 'Water, gas, electric, and utility infrastructure')
ON CONFLICT DO NOTHING;

-- 8. OTHER - Catch-all for unmapped types (User Story 2.2 requirement)
INSERT INTO public.dim_request_type (source_type, canonical_type, category_group, category_description)
VALUES
    ('Complaint', 'Complaint', 'OTHER', 'General complaints and unclassified requests'),
    ('General', 'General', 'OTHER', 'General complaints and unclassified requests'),
    ('Inquiry', 'Inquiry', 'OTHER', 'General complaints and unclassified requests'),
    ('Information Request', 'Information Request', 'OTHER', 'General complaints and unclassified requests'),
    ('Comment', 'Comment', 'OTHER', 'General complaints and unclassified requests'),
    ('Suggestion', 'Suggestion', 'OTHER', 'General complaints and unclassified requests')
ON CONFLICT DO NOTHING;

-- View for category summary (User Story 2.2)
CREATE OR REPLACE VIEW public.v_category_groups AS
SELECT
    category_group,
    category_description,
    COUNT(DISTINCT source_type) as type_count,
    STRING_AGG(DISTINCT source_type, ', ' ORDER BY source_type) as source_types
FROM public.dim_request_type
WHERE is_active = TRUE
GROUP BY category_group, category_description
ORDER BY category_group;

-- Updated fact_events view with category lookup (User Story 2.2)
CREATE OR REPLACE VIEW public.v_fact_events_with_categories AS
SELECT
    f.*,
    COALESCE(d.category_group, 'OTHER') as category_group,
    COALESCE(d.category_description, 'Unclassified request') as category_description
FROM public.v_fact_events f
LEFT JOIN public.dim_request_type d ON f.request_type_normalized = d.canonical_type;

-- Summary by category (for dashboard charts - User Story 2.2)
CREATE OR REPLACE VIEW public.v_facts_by_category AS
SELECT
    category_group,
    category_description,
    COUNT(*) as total_count,
    COUNT(CASE WHEN is_open THEN 1 END) as open_count,
    COUNT(CASE WHEN is_closed THEN 1 END) as closed_count,
    ROUND(100.0 * COUNT(CASE WHEN is_open THEN 1 END) / COUNT(*), 1) as pct_open,
    AVG(response_hours) as avg_response_hours,
    MIN(reported_at) as earliest_report,
    MAX(reported_at) as latest_report
FROM public.v_fact_events_with_categories
GROUP BY category_group, category_description
ORDER BY total_count DESC;

-- Documentation: Category groups defined (User Story 2.2)
CREATE TABLE IF NOT EXISTS public.category_documentation (
    category_group VARCHAR(50) PRIMARY KEY,
    description TEXT NOT NULL,
    example_types TEXT,
    dashboard_color VARCHAR(7),
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

INSERT INTO public.category_documentation
    (category_group, description, example_types, dashboard_color)
VALUES
    ('STREET_MAINTENANCE',
     'Paved road surface damage including potholes, cracks, and deterioration requiring repair',
     'Pothole, Road Damage, Pavement, Street Repair, Asphalt',
     '#FF6B6B'),
    ('TRAFFIC_CONTROL',
     'Traffic signals, street signs, lane markings, and other traffic control devices',
     'Traffic Signal, Street Sign, Parking Sign, Lane Marking, Striping',
     '#4ECDC4'),
    ('INFRASTRUCTURE',
     'Sidewalks, curbs, drainage systems, and water/sewer infrastructure',
     'Sidewalk, Curb, Drainage, Sewer, Storm Drain, Water Main',
     '#45B7D1'),
    ('PUBLIC_SAFETY',
     'Street lighting and hazard reporting for public safety concerns',
     'Streetlight, Hazard, Traffic Hazard, Safety Issue',
     '#FFA07A'),
    ('CODE_ENFORCEMENT',
     'Building code violations and property condition issues',
     'Code Violation, Building Violation, Property Condition, Overgrown, Blight',
     '#98D8C8'),
    ('PARKS_RECREATION',
     'Parks, recreation areas, green space, and public facility maintenance',
     'Park, Recreation, Playground, Tree, Vegetation, Graffiti',
     '#F7DC6F'),
    ('UTILITIES',
     'Water, gas, electric, and other utility infrastructure issues',
     'Water Main Break, Gas Leak, Electric, Service Line, Meter',
     '#BB8FCE'),
    ('OTHER',
     'General complaints, inquiries, suggestions, and unclassified requests. Use this for new types not yet categorized.',
     'Complaint, General, Inquiry, Information Request, Comment, Suggestion',
     '#95A5A6');

-- Index for fast lookups
CREATE INDEX IF NOT EXISTS idx_category_documentation_group
    ON public.category_documentation(category_group);
