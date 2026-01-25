# Memphis Civic Pulse Dashboards

## Overview

The project now has **five interactive dashboards** serving different analytical needs:

1. **MPD Public Safety Incidents** - General public safety incidents reported to Memphis Police
2. **MPD Traffic Citations** - Traffic citations issued by Memphis Police
3. **Executive Summary** - High-level overview and trends across all data sources
4. **Geography Comparison** - Area rankings and hotspot analysis
5. **Backlog/Operations** - Aging analysis and operational metrics for open requests

All dashboards share the same database and follow the same data pipeline architecture.

---

## Dashboard 1: MPD Public Safety Incidents

**Port:** http://localhost:8080
**File:** `scripts/dashboard_final.py`
**Data Source:** `mpd_public_safety`
**Records:** 1,001

### Features
- Status overview (Open, In Progress, Closed)
- Top incident types (bar chart)
- Top neighborhoods/locations (bar chart)
- Type by status breakdown (stacked bar)
- Status comparison (bar chart)
- Top 5 incident types (donut)
- Geographic distribution map (interactive Scattergeo)
- Open cases gauge
- Closed cases gauge
- Filters: Status and Incident Type

### Data Characteristics
- **Geographic**: Has coordinates (latitude/longitude)
- **Statuses**: OPEN, IN_PROGRESS, CLOSED
- **Time Range**: Varies by incident
- **Example Types**: Assault, Robbery, Burglary, Theft, etc.

### Sample Query
```sql
SELECT source_system, COUNT(*) FROM public.requests_raw
WHERE source_system = 'mpd_public_safety' GROUP BY source_system;
-- Result: 1,001 records
```

---

## Dashboard 2: MPD Traffic Citations

**Port:** http://localhost:8081
**File:** `scripts/dashboard_traffic_citations.py`
**Data Source:** `mpd_traffic_citations`
**Records:** 679,663

### Features
- Status overview (Open, In Progress, Closed)
- Top citation types (bar chart)
- Top violation locations (bar chart)
- Type by status breakdown (stacked bar)
- Status comparison (bar chart)
- Top 5 citation types (donut)
- Information placeholder (no geographic data available)
- Closed citations gauge
- Total citations gauge
- Filters: Status and Citation Type

### Data Characteristics
- **Geographic**: No coordinates (location stored as text in address field)
- **Statuses**: All CLOSED (traffic citations are completed transactions)
- **Time Range**: Varies by citation date
- **Example Types**:
  - Moving violations (Speed Limit, Disregard Red Light, etc.)
  - Non-moving violations (No Driver's License, Registration issues, etc.)

### Citation Statistics
```
MOVING - SPEED LIMIT:            146,774 citations
NON-MOVING - NO DRIVERS LICENSE: 117,874 citations
NON-MOVING - STATE REGISTRATION: 108,486 citations
NON-MOVING - FINANCIAL RESP:      91,733 citations
(and 200+ more violation types)
```

### Sample Query
```sql
SELECT source_system, COUNT(*) FROM public.requests_raw
WHERE source_system = 'mpd_traffic_citations' GROUP BY source_system;
-- Result: 679,663 records
```

---

## Data Pipeline Architecture

### Layer 1: Raw Ingestion
- **Source**: ArcGIS REST APIs
- **Table**: `raw_events`
- **Storage**: Full API response in JSONB format
- **Idempotency**: `(source_system, source_object_id)` unique constraint

#### MPD Public Safety
```
API: https://services2.arcgis.com/saWmpKJIUAjyyNVc/arcgis/rest/services/MPD_Public_Safety_Incidents/FeatureServer/0/query
Ingester: src/pipeline/ingest_mpd.py
```

#### MPD Traffic Citations
```
API: https://services2.arcgis.com/saWmpKJIUAjyyNVc/arcgis/rest/services/MPD_Traffic_Citations/FeatureServer/0/query
Ingester: src/pipeline/ingest_mpd_traffic.py
```

### Layer 2: Normalized Data
- **Source**: Transforms from `raw_events`
- **Table**: `requests_raw`
- **Fields**: request_id, request_type, description, submission_date, resolution_date, latitude, longitude, geocoding_method, geocoding_confidence, source_system, address, status
- **Usage**: All dashboards query this table

### Layer 3: Dashboards
- Query `requests_raw` filtered by `source_system`
- Apply status and type filters
- Generate interactive Plotly charts

---

## Dashboard 3: Executive Summary

**Port:** http://localhost:8082
**File:** `scripts/dashboard_executive_summary.py`
**Data Source:** All sources (mpd_public_safety + mpd_traffic_citations)

### Features
- Overall KPIs (Total requests, % closed, top category)
- Status distribution (donut chart)
- Top 10 request types (horizontal bar)
- Trend line (last 90 days by week)
- Category breakdown by source (grouped bar)
- Source selector to filter by data source

### Key Metrics
- Total Requests: Combined count across all sources
- Closed Rate: Percentage of closed requests
- Top Category: Most common request type
- Data spans both public safety incidents and traffic citations

---

## Dashboard 4: Geography Comparison

**Port:** http://localhost:8083
**File:** `scripts/dashboard_geography_comparison.py`
**Data Source:** All sources with address data

### Features
- Area rankings table (top 20 locations by volume)
- Top 20 problem areas (bar chart with % labels)
- Bottom areas with ≥5 requests (least served)
- Request type distribution in top areas (grouped bar)
- KPI cards: Unique locations, Total requests, Avg per location, Top location
- Source selector for filtering by data source
- Sortable table with rank, location, count, and % of total

### Data Characteristics
- **Geographic**: Aggregated by address field (text-based locations)
- **Coverage**: Includes both geolocated (incidents) and text address (citations)
- **Analysis**: Identifies request hotspots and underserved areas

---

## Dashboard 5: Backlog/Operations

**Port:** http://localhost:8084
**File:** `scripts/dashboard_backlog_operations.py`
**Data Source:** All sources (OPEN and IN_PROGRESS requests only)
**Records:** 689 (352 OPEN + 337 IN_PROGRESS)

### Features
- Total open requests count (KPI)
- Average age in days (KPI)
- Oldest request age (KPI)
- Critical backlog count 91+ days (KPI)
- Aging trend over time (line chart with weekly aggregation)
- Age distribution by bucket (horizontal bar: 0-7d, 8-30d, 31-90d, 91+d)
- Top 10 request types with average age (bar chart)
- Top 10 areas/locations with backlog count (bar chart)
- Critical items table (91+ days old with sortable columns)
- Source selector to filter by data source

### Key Metrics
- **Total Open**: Combined count of OPEN and IN_PROGRESS requests
- **Average Age**: Mean days since submission_date for open items
- **Oldest Item**: Maximum age of any open request
- **Critical**: Count of requests exceeding 91-day threshold

### Age Bucket Color Coding
- 0-7 days (New): Green (#10B981)
- 8-30 days (Recent): Yellow (#F59E0B)
- 31-90 days (Aging): Orange (#EF4444)
- 91+ days (Critical): Dark Red (#7F1D1D)

### Sample Queries

**Age Distribution:**
```sql
SELECT
    CASE
        WHEN CURRENT_DATE - submission_date::DATE <= 7 THEN '0-7 days'
        WHEN CURRENT_DATE - submission_date::DATE <= 30 THEN '8-30 days'
        WHEN CURRENT_DATE - submission_date::DATE <= 90 THEN '31-90 days'
        ELSE '91+ days'
    END as age_bucket,
    COUNT(*) as count
FROM requests_raw
WHERE status IN ('OPEN', 'IN_PROGRESS')
GROUP BY age_bucket;
```

**Top Categories by Aging:**
```sql
SELECT
    request_type,
    COUNT(*) as count,
    AVG(CURRENT_DATE - submission_date::DATE) as avg_age_days
FROM requests_raw
WHERE status IN ('OPEN', 'IN_PROGRESS')
GROUP BY request_type
ORDER BY count DESC
LIMIT 10;
```

---

## Running the Dashboards

### Start MPD Public Safety Dashboard
```bash
python scripts/dashboard_final.py
# Runs on http://localhost:8080
```

### Start MPD Traffic Citations Dashboard
```bash
python scripts/dashboard_traffic_citations.py
# Runs on http://localhost:8081
```

### Start Executive Summary Dashboard
```bash
python scripts/dashboard_executive_summary.py
# Runs on http://localhost:8082
```

### Start Geography Comparison Dashboard
```bash
python scripts/dashboard_geography_comparison.py
# Runs on http://localhost:8083
```

### Start Backlog/Operations Dashboard
```bash
python scripts/dashboard_backlog_operations.py
# Runs on http://localhost:8084
```

### Run All Five Dashboards Simultaneously
```bash
# Terminal 1
python scripts/dashboard_final.py

# Terminal 2
python scripts/dashboard_traffic_citations.py

# Terminal 3
python scripts/dashboard_executive_summary.py

# Terminal 4
python scripts/dashboard_geography_comparison.py

# Terminal 5
python scripts/dashboard_backlog_operations.py
```

**Summary:**
- Port 8080: Public Safety Incidents
- Port 8081: Traffic Citations
- Port 8082: Executive Summary (all data sources)
- Port 8083: Geography Comparison (area rankings)
- Port 8084: Backlog/Operations (aging analysis)

---

## Re-ingesting Data

To refresh the data with the latest records from the APIs:

### Refresh MPD Public Safety
```bash
python -m src.pipeline.ingest_mpd
```

### Refresh MPD Traffic Citations
```bash
python -m src.pipeline.ingest_mpd_traffic
```

**Note**: Both are idempotent - running multiple times won't create duplicates.

---

## Database Schema

### raw_events Table
```sql
CREATE TABLE public.raw_events (
    id BIGSERIAL PRIMARY KEY,
    source_system VARCHAR(50) NOT NULL DEFAULT 'memphis_311',
    source_object_id VARCHAR(100) NOT NULL,
    raw_payload JSONB NOT NULL,
    ingested_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT unique_source_record UNIQUE (source_system, source_object_id)
);
```

### requests_raw Table
```sql
CREATE TABLE public.requests_raw (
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
    raw_event_id BIGINT REFERENCES public.raw_events(id)
);
```

---

## Filtering Data in Dashboards

Both dashboards support filtering by:
- **Status**: Filter by OPEN, IN_PROGRESS, CLOSED
- **Type**: Filter by request_type (incident type or citation type)

Example URLs:
```
http://localhost:8080/?status=OPEN&type=Robbery
http://localhost:8081/?status=CLOSED&type=MOVING%20-%20SPEED%20LIMIT
```

---

## Key Differences Between Dashboards

| Feature | Public Safety | Traffic Citations | Executive Summary | Geography | Backlog/Ops |
|---------|---------------|-------------------|-------------------|-----------|-------------|
| Records | 1,001 | 679,663 | Combined | Combined | 689 |
| Has Coordinates | ✅ Yes | ❌ No | Mixed | Text-based | Mixed |
| Geographic Map | ✅ Yes | ❌ No | ❌ No | ❌ No | ❌ No |
| Status Variety | 3 types | All CLOSED | 3 types | All statuses | OPEN/IN_PROGRESS |
| Source Filter | Single | Single | ✅ Yes | ✅ Yes | ✅ Yes |
| Trend Analysis | ❌ No | ❌ No | ✅ Yes | ❌ No | ✅ Yes (Aging) |
| Aging Analysis | ❌ No | ❌ No | ❌ No | ❌ No | ✅ Yes |
| Purpose | Incidents | Citations | Overview | Hotspots | Operations |

---

## Future Enhancements

1. **Combined Dashboard**: Create a third dashboard showing both data sources with source filter
2. **Geocoding**: Geocode traffic citation locations to add coordinates
3. **Time Series**: Add trend charts showing citations/incidents over time
4. **Heatmaps**: Create density heatmaps showing hotspots
5. **Comparison**: Side-by-side comparison of public safety vs traffic patterns
6. **Export**: Add CSV/PDF export functionality for filtered data

---

## Troubleshooting

### Dashboard shows "No data available"
- Verify data is in the database: `SELECT COUNT(*) FROM requests_raw WHERE source_system = '...'`
- Check database connection credentials in dashboard file
- Ensure filters are set to "ALL" to reset

### Slow charts on traffic citations dashboard
- 679K records is large; consider adding pagination or limiting chart queries
- Current implementation queries top 800 geo points (for public safety map)

### Port already in use
- Change port in dashboard file: modify `app.run(... port=8082)` to different port
- Or kill existing process: `lsof -i :8081` then `kill <PID>`

---

## System Requirements

- Python 3.9+
- PostgreSQL 12+
- PostGIS extension
- Libraries: Flask, pandas, plotly, psycopg2, requests

Install dependencies:
```bash
pip install -r requirements.txt
```
