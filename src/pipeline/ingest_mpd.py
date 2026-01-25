"""MPD Public Safety Incidents data ingestion from ArcGIS REST API."""

import json
import logging
from typing import List, Dict
from datetime import datetime

import requests
from sqlalchemy import text

from src.db.connection import DatabaseManager
from src.pipeline.config import Config

logger = logging.getLogger(__name__)

# ArcGIS REST API endpoint for MPD Public Safety Incidents
ARCGIS_API_URL = "https://services2.arcgis.com/saWmpKJIUAjyyNVc/arcgis/rest/services/MPD_Public_Safety_Incidents/FeatureServer/0/query"


class MPDIncidentsIngester:
    """Ingests MPD Public Safety Incidents from ArcGIS REST API."""

    def __init__(self, db_manager: DatabaseManager):
        """Initialize ingester.

        Args:
            db_manager: Database manager instance
        """
        self.db = db_manager
        logger.info("MPDIncidentsIngester initialized")

    def fetch_records(self, offset: int = 0, limit: int = 1000) -> Dict:
        """Fetch records from ArcGIS REST API.

        Args:
            offset: Starting record offset
            limit: Number of records to fetch

        Returns:
            GeoJSON FeatureCollection with records
        """
        try:
            params = {
                "where": "1=1",
                "outFields": "*",
                "f": "geojson",
                "resultRecordCount": limit,
                "resultOffset": offset,
            }

            logger.info(f"Fetching records at offset {offset}...")
            response = requests.get(ARCGIS_API_URL, params=params, timeout=30)
            response.raise_for_status()

            data = response.json()
            logger.info(f"Fetched {len(data.get('features', []))} records")
            return data

        except Exception as e:
            logger.error(f"Error fetching records from API: {e}")
            raise

    def transform_feature_to_record(self, feature: Dict) -> Dict:
        """Transform GeoJSON feature to record format.

        Args:
            feature: GeoJSON feature from ArcGIS API

        Returns:
            Normalized record dictionary
        """
        props = feature.get("properties", {})
        geom = feature.get("geometry", {})

        # Extract coordinates (GeoJSON format is [lon, lat])
        coordinates = geom.get("coordinates", [None, None])
        longitude = coordinates[0] if len(coordinates) > 0 else None
        latitude = coordinates[1] if len(coordinates) > 1 else None

        # Get OBJECTID as unique identifier
        object_id = props.get("OBJECTID", props.get("FID"))

        record = {
            "id": f"MPD-{object_id}",
            "object_id": object_id,
            "incident_type": props.get("INC_DESC", "Unknown"),
            "reported_at": props.get("INC_DATE", datetime.now().isoformat()),
            "closed_at": props.get("RESOLVED_DATE"),
            "latitude": latitude,
            "longitude": longitude,
            "address": props.get("STREET_ADD", ""),
            "status": props.get("STATUS", "OPEN"),
            "raw_properties": props,  # Store all properties
        }

        return record

    def insert_raw_events(self, features: List[Dict]) -> int:
        """Insert records into raw_events table (idempotent).

        Args:
            features: List of GeoJSON features

        Returns:
            Number of new records inserted
        """
        if not features:
            return 0

        insert_query = text("""
            INSERT INTO public.raw_events (source_system, source_object_id, raw_payload)
            VALUES ('mpd_public_safety', :source_id, :payload)
            ON CONFLICT (source_system, source_object_id) DO NOTHING
            RETURNING id
        """)

        inserted_count = 0
        with self.db.get_session() as session:
            for feature in features:
                try:
                    record = self.transform_feature_to_record(feature)
                    result = session.execute(
                        insert_query,
                        {
                            "source_id": str(record["id"]),
                            "payload": json.dumps(record),
                        },
                    )

                    if result.rowcount > 0:
                        inserted_count += 1

                except Exception as e:
                    logger.warning(f"Error inserting feature: {e}")
                    continue

        return inserted_count

    def normalize_to_requests_raw(self) -> int:
        """Normalize raw_events to requests_raw table.

        Returns:
            Number of records normalized
        """
        normalize_query = text("""
            INSERT INTO public.requests_raw (
                request_id, request_type, description, submission_date,
                resolution_date, latitude, longitude, geocoding_method,
                geocoding_confidence, source_system, address, status, raw_event_id
            )
            SELECT
                raw_payload->>'id' as request_id,
                raw_payload->>'incident_type' as request_type,
                raw_payload->>'incident_type' as description,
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
                raw_payload->>'address' as address,
                raw_payload->>'status' as status,
                id as raw_event_id
            FROM public.raw_events
            WHERE source_system = 'mpd_public_safety'
            ON CONFLICT (request_id) DO NOTHING
        """)

        with self.db.get_session() as session:
            result = session.execute(normalize_query)
            normalized_count = result.rowcount

        return normalized_count

    def run_full_ingest(self, max_records: int = None):
        """Run complete ingestion with pagination.

        Args:
            max_records: Maximum records to ingest (None for all)
        """
        offset = 0
        batch_size = 1000
        total_inserted = 0
        total_normalized = 0

        logger.info("=" * 60)
        logger.info("Starting MPD Public Safety Incidents ingestion...")
        logger.info("=" * 60)

        try:
            while True:
                logger.info(f"Fetching batch at offset {offset}...")
                data = self.fetch_records(offset=offset, limit=batch_size)

                features = data.get("features", [])
                if not features:
                    logger.info("No more records to fetch")
                    break

                inserted = self.insert_raw_events(features)
                total_inserted += inserted
                logger.info(
                    f"✓ Inserted {inserted} new records (batch of {len(features)})"
                )

                offset += len(features)

                # Stop if max_records limit reached
                if max_records and offset >= max_records:
                    logger.info(f"Reached max_records limit: {max_records}")
                    break

            # Normalize all raw events to requests_raw
            logger.info("Normalizing raw events to requests_raw...")
            normalized = self.normalize_to_requests_raw()
            total_normalized = normalized
            logger.info(f"✓ Normalized {normalized} records")

            logger.info("=" * 60)
            logger.info(f"Ingestion complete!")
            logger.info(f"Total inserted: {total_inserted}")
            logger.info(f"Total normalized: {total_normalized}")
            logger.info("=" * 60)

        except Exception as e:
            logger.error(f"Fatal error during ingestion: {e}")
            raise


def main():
    """CLI entry point."""
    import sys

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    )

    try:
        config = Config()
        db = DatabaseManager(config.database_url)

        ingester = MPDIncidentsIngester(db)
        ingester.run_full_ingest(max_records=10000)

        db.close()
        sys.exit(0)

    except Exception as e:
        logger.critical(f"Critical error: {e}")
        sys.exit(1)


if __name__ == "__main__":
    main()
