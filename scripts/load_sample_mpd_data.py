"""Load sample MPD Public Safety Incidents data into database for testing."""

import json
import logging
from datetime import datetime, timedelta
import random
from sqlalchemy import text

from src.db.connection import DatabaseManager
from src.pipeline.config import Config

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Sample Memphis neighborhoods and their coordinates (lat, lon)
MEMPHIS_LOCATIONS = {
    "Downtown": (35.1495, -90.1848),
    "Midtown": (35.1360, -90.2060),
    "Germantown": (35.2020, -89.8020),
    "Collierville": (35.0495, -89.6633),
    "Whitehaven": (35.0667, -90.2167),
    "Bartlett": (35.1833, -89.8333),
    "Cordova": (35.2167, -89.7833),
    "Orange Mound": (35.1200, -90.2800),
    "Cooper-Young": (35.1150, -90.1950),
    "Harbor Town": (35.0850, -90.1500),
}

# Sample incident types for MPD
INCIDENT_TYPES = [
    "Traffic Stop",
    "Assault",
    "Robbery",
    "Theft",
    "Burglary",
    "Vehicle Accident",
    "Disturbance",
    "Welfare Check",
    "Property Damage",
    "Fraud",
    "Homicide",
    "Rape",
    "Drug Related",
    "Weapons",
    "Trespassing",
]

# Categories mapping
CATEGORIES = {
    "Traffic Stop": "TRAFFIC_CONTROL",
    "Assault": "PUBLIC_SAFETY",
    "Robbery": "PUBLIC_SAFETY",
    "Theft": "CODE_ENFORCEMENT",
    "Burglary": "CODE_ENFORCEMENT",
    "Vehicle Accident": "TRAFFIC_CONTROL",
    "Disturbance": "PUBLIC_SAFETY",
    "Welfare Check": "PUBLIC_SAFETY",
    "Property Damage": "CODE_ENFORCEMENT",
    "Fraud": "CODE_ENFORCEMENT",
    "Homicide": "PUBLIC_SAFETY",
    "Rape": "PUBLIC_SAFETY",
    "Drug Related": "PUBLIC_SAFETY",
    "Weapons": "PUBLIC_SAFETY",
    "Trespassing": "CODE_ENFORCEMENT",
}

STATUSES = ["OPEN", "CLOSED", "IN_PROGRESS"]


def generate_sample_incidents(count: int = 1000):
    """Generate sample MPD incidents."""
    incidents = []
    base_date = datetime.now() - timedelta(days=365)

    for i in range(count):
        incident_type = random.choice(INCIDENT_TYPES)
        location_name, (lat, lon) = random.choice(list(MEMPHIS_LOCATIONS.items()))

        # Add some noise to coordinates
        lat += random.uniform(-0.01, 0.01)
        lon += random.uniform(-0.01, 0.01)

        reported_at = base_date + timedelta(days=random.randint(0, 365))
        status = random.choice(STATUSES)

        closed_at = None
        response_hours = None
        if status == "CLOSED":
            closed_at = reported_at + timedelta(hours=random.randint(1, 168))
            response_hours = (closed_at - reported_at).total_seconds() / 3600

        incident = {
            "id": f"MPD-{i:06d}",
            "incident_type": incident_type,
            "category": CATEGORIES.get(incident_type, "OTHER"),
            "reported_at": reported_at.isoformat(),
            "closed_at": closed_at.isoformat() if closed_at else None,
            "response_hours": response_hours,
            "latitude": round(lat, 8),
            "longitude": round(lon, 8),
            "location_name": location_name,
            "status": status,
            "description": f"{incident_type} incident at {location_name}",
        }
        incidents.append(incident)

    return incidents


def load_sample_data():
    """Load sample data into database."""
    config = Config()
    db = DatabaseManager(config.database_url)

    logger.info("Generating sample MPD Public Safety Incidents...")
    incidents = generate_sample_incidents(1000)

    # Insert into raw_events table
    insert_query = text("""
        INSERT INTO public.raw_events (source_system, source_object_id, raw_payload)
        VALUES ('mpd_public_safety', :source_id, :payload)
        ON CONFLICT (source_system, source_object_id) DO NOTHING
        RETURNING id
    """)

    inserted_count = 0
    with db.get_session() as session:
        for incident in incidents:
            try:
                result = session.execute(
                    insert_query,
                    {
                        "source_id": incident["id"],
                        "payload": json.dumps(incident),
                    },
                )
                if result.rowcount > 0:
                    inserted_count += 1
            except Exception as e:
                logger.error(f"Error inserting incident {incident['id']}: {e}")

    logger.info(f"✓ Inserted {inserted_count} sample incidents into raw_events")

    # Now normalize into requests_raw table
    normalize_query = text("""
        INSERT INTO public.requests_raw (
            request_id, request_type, description, submission_date,
            resolution_date, latitude, longitude, geocoding_method,
            geocoding_confidence, source_system, address, status, raw_event_id
        )
        SELECT
            raw_payload->>'id' as request_id,
            raw_payload->>'incident_type' as request_type,
            raw_payload->>'description' as description,
            to_timestamp(raw_payload->>'reported_at', 'YYYY-MM-DDTHH24:MI:SS') as submission_date,
            CASE WHEN raw_payload->>'closed_at' IS NOT NULL
                THEN to_timestamp(raw_payload->>'closed_at', 'YYYY-MM-DDTHH24:MI:SS')
                ELSE NULL
            END as resolution_date,
            (raw_payload->>'latitude')::NUMERIC as latitude,
            (raw_payload->>'longitude')::NUMERIC as longitude,
            'gis' as geocoding_method,
            0.95 as geocoding_confidence,
            'mpd_public_safety' as source_system,
            raw_payload->>'location_name' as address,
            raw_payload->>'status' as status,
            id as raw_event_id
        FROM public.raw_events
        WHERE source_system = 'mpd_public_safety'
        ON CONFLICT (request_id) DO NOTHING
    """)

    with db.get_session() as session:
        result = session.execute(normalize_query)
        normalized_count = result.rowcount

    logger.info(f"✓ Normalized {normalized_count} records into requests_raw")

    # Create fact_events from requests_raw
    fact_query = text("""
        INSERT INTO public.fact_events (
            request_id, request_type_normalized, category_group,
            status_normalized, is_open, is_closed,
            reported_at, closed_at, response_hours,
            latitude, longitude, address,
            source_system, geocoding_confidence
        )
        SELECT
            r.request_id,
            r.request_type,
            'PUBLIC_SAFETY' as category_group,
            CASE
                WHEN r.status = 'CLOSED' THEN 'CLOSED'
                WHEN r.status = 'OPEN' THEN 'OPEN'
                ELSE 'IN_PROGRESS'
            END as status_normalized,
            r.status IN ('OPEN', 'IN_PROGRESS') as is_open,
            r.status = 'CLOSED' as is_closed,
            r.submission_date as reported_at,
            r.resolution_date as closed_at,
            EXTRACT(EPOCH FROM (r.resolution_date - r.submission_date)) / 3600.0 as response_hours,
            r.latitude,
            r.longitude,
            r.address,
            r.source_system,
            r.geocoding_confidence
        FROM public.requests_raw r
        WHERE r.source_system = 'mpd_public_safety'
        ON CONFLICT (request_id) DO NOTHING
    """)

    with db.get_session() as session:
        result = session.execute(fact_query)
        fact_count = result.rowcount

    logger.info(f"✓ Created {fact_count} fact_events records")
    logger.info("✓ Sample data loaded successfully!")

    db.close()


if __name__ == "__main__":
    load_sample_data()
