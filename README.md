# Memphis Civic Pulse

Interactive dashboards and maps for analyzing Memphis civic service requests and traffic citations.

Built with Python, PostgreSQL, Flask, and Plotly. Visualizations live on Tableau Public and Felt.

---

## Live Demos

**See it in action:**
- 🗺️ [Felt Map - Public Safety Hotspots](https://felt.com/map/MPD-Public-Safety-Hotspots-d6atJDtdSqqFEp3n0kqrcD?share=1&loc=35.1459,-89.9611,11.09z)
- 📊 [Tableau - Public Safety Incidents](https://public.tableau.com/app/profile/golam.hisham/viz/mpd_public_safety/mpd_public_safety)
- 📊 [Tableau - Traffic Citations](https://public.tableau.com/app/profile/golam.hisham/viz/mpd_traffic_citations/mpd_traffic_citations)

---

## Interactive Dashboards

All dashboards are built with Flask + Plotly and run locally on ports 8080-8084.

### Dashboard 1: Public Safety Incidents
- **URL:** http://localhost:8080
- **Launch:** `python scripts/dashboard_final.py`
- **Purpose:** Incident analysis with interactive map
- **Data:** 1,001 MPD Public Safety records

### Dashboard 2: Traffic Citations
- **URL:** http://localhost:8081
- **Launch:** `python scripts/dashboard_traffic_citations.py`
- **Purpose:** Traffic violations analysis
- **Data:** 679,663 MPD Traffic Citations

### Dashboard 3: Executive Summary
- **URL:** http://localhost:8082
- **Launch:** `python scripts/dashboard_executive_summary.py`
- **Purpose:** High-level overview and trends
- **Data:** All sources combined

### Dashboard 4: Geography Comparison
- **URL:** http://localhost:8083
- **Launch:** `python scripts/dashboard_geography_comparison.py`
- **Purpose:** Area rankings and hotspot analysis
- **Data:** All sources with address data

### Dashboard 5: Backlog/Operations
- **URL:** http://localhost:8084
- **Launch:** `python scripts/dashboard_backlog_operations.py`
- **Purpose:** Aging analysis and operational metrics
- **Data:** Open/In-Progress requests (689 records)

### Running All Dashboards Simultaneously
```bash
python scripts/dashboard_final.py &
python scripts/dashboard_traffic_citations.py &
python scripts/dashboard_executive_summary.py &
python scripts/dashboard_geography_comparison.py &
python scripts/dashboard_backlog_operations.py &
```

---

## What This Does

The City of Memphis gets thousands of service requests a year (potholes, streetlight outages, code violations, etc.). This project pulls that data, geocodes it, and builds dashboards so you can see where requests are clustering, which areas are underserved, and how long things take to resolve.

The dashboards let you:
- See all public safety incidents on a map
- Break down traffic citations by type and location
- Compare performance across neighborhoods
- Identify aging requests that haven't been resolved

---

## Tech Stack

- **Backend**: Python 3.9+, Flask
- **Data**: PostgreSQL, Pandas
- **Visualization**: Plotly (dashboards), Tableau Public, Felt (maps)
- **Geospatial**: PostGIS for spatial queries
- **Dev**: VS Code, Jupyter notebooks

---

## Running Locally

### Prerequisites

- Python 3.9+
- PostgreSQL database with the Memphis civic data
- Flask, Plotly, Pandas, psycopg2

### Install & Run

```bash
pip install -r requirements.txt
python scripts/dashboard_final.py  # Incident analysis (port 8080)
```

Or run all 5 dashboards at once:

```bash
for script in scripts/dashboard_*.py; do python $script & done
```

Then visit:
- http://localhost:8080 - Public Safety
- http://localhost:8081 - Traffic Citations
- http://localhost:8082 - Executive Summary
- http://localhost:8083 - Geographic Hotspots
- http://localhost:8084 - Backlog & Operations

---

## What's Included

- 5 interactive Flask dashboards (all data sources, 680K+ records)
- Public Safety incident map with interactive filters
- Tableau Public dashboards for Public Safety and Traffic Citations
- Felt interactive map for spatial analysis
- PostgreSQL database schema with all civic request data
- Python ETL scripts for data ingestion and cleaning

---

## Contributing

This is a personal project by Golam Hisham. For questions or suggestions, feel free to open an issue.

---

## License

MIT License © 2026 Golam Hisham. See [LICENSE](LICENSE) for details.
