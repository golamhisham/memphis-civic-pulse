"""Data processing pipeline: normalize and create fact events (User Story 2.1)."""

import json
import logging
from sqlalchemy import text
from src.db.connection import DatabaseManager
from src.pipeline.config import Config

logger = logging.getLogger(__name__)


class DataProcessor:
    """Process raw events into canonical fact_events."""

    def __init__(self, db: DatabaseManager):
        self.db = db

    def extract_and_normalize_requests(self) -> int:
        """Extract fields from raw_events and populate requests_raw.

        Returns:
            Number of records processed
        """
        insert_query = text(
            """
            INSERT INTO public.requests_raw (
                request_id,
                request_type,
                description,
                submission_date,
                resolution_date,
                latitude,
                longitude,
                geocoding_method,
                geocoding_confidence,
                source_system,
                address,
                status,
                ward,
                zipcode,
                agency_responsible,
                raw_event_id
            )
            SELECT
                COALESCE(
                    payload->>'id',
                    payload->>'service_request_id'
                ) as request_id,
                payload->>'request_type' as request_type,
                payload->>'description' as description,
                CAST(payload->>'created_date' AS TIMESTAMP) as submission_date,
                CASE
                    WHEN payload->>'closed_date' IS NOT NULL
                    THEN CAST(payload->>'closed_date' AS TIMESTAMP)
                    ELSE NULL
                END as resolution_date,
                CASE
                    WHEN payload->>'latitude' ~ '^-?[0-9]+\\.?[0-9]*$'
                    THEN CAST(payload->>'latitude' AS NUMERIC(10, 8))
                    ELSE NULL
                END as latitude,
                CASE
                    WHEN payload->>'longitude' ~ '^-?[0-9]+\\.?[0-9]*$'
                    THEN CAST(payload->>'longitude' AS NUMERIC(11, 8))
                    ELSE NULL
                END as longitude,
                'api' as geocoding_method,
                0.95 as geocoding_confidence,
                'memphis_311' as source_system,
                payload->>'address' as address,
                payload->>'status' as status,
                payload->>'ward' as ward,
                payload->>'zipcode' as zipcode,
                payload->>'agency_responsible' as agency_responsible,
                id as raw_event_id
            FROM public.raw_events
            WHERE source_system = 'memphis_311'
            AND id NOT IN (SELECT DISTINCT raw_event_id FROM public.requests_raw WHERE raw_event_id IS NOT NULL)
            ON CONFLICT (request_id) DO NOTHING
            """
        )

        with self.db.get_session() as session:
            result = session.execute(insert_query)
            count = result.rowcount if result.rowcount else 0
            logger.info(f"Extracted and normalized {count} requests from raw_events")
            return count

    def refresh_fact_events(self) -> int:
        """Refresh canonical fact_events from v_fact_events view.

        Returns:
            Number of fact events created
        """
        refresh_query = text(
            """
            DELETE FROM public.fact_events;
            INSERT INTO public.fact_events
            SELECT * FROM public.v_fact_events;
            SELECT COUNT(*) FROM public.fact_events;
            """
        )

        with self.db.get_session() as session:
            session.execute(refresh_query.statement)
            result = session.execute(text("SELECT COUNT(*) FROM public.fact_events"))
            count = result.scalar()
            logger.info(f"Created {count} canonical fact events")
            return count

    def run_full_process(self) -> dict:
        """Run complete data processing pipeline.

        Returns:
            Dictionary with processing metrics
        """
        logger.info("=" * 60)
        logger.info("Starting data processing pipeline (User Story 2.1)...")
        logger.info("=" * 60)

        try:
            # Step 1: Extract and normalize from raw_events
            requests_processed = self.extract_and_normalize_requests()

            # Step 2: Create canonical fact_events
            fact_events_created = self.refresh_fact_events()

            logger.info("=" * 60)
            logger.info("Data processing complete!")
            logger.info(f"Requests processed: {requests_processed}")
            logger.info(f"Fact events created: {fact_events_created}")
            logger.info("=" * 60)

            return {
                "status": "success",
                "requests_processed": requests_processed,
                "fact_events_created": fact_events_created,
            }

        except Exception as e:
            logger.error(f"Error during processing: {e}")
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

        processor = DataProcessor(db)
        result = processor.run_full_process()

        db.close()
        sys.exit(0)

    except Exception as e:
        logger.critical(f"Critical error: {e}")
        sys.exit(1)


if __name__ == "__main__":
    main()
