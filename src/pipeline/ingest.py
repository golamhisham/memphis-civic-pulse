"""Memphis 311 data ingestion pipeline."""

import json
import logging
from typing import List, Dict, Optional
from datetime import datetime

from sodapy import Socrata
from sqlalchemy import text

from src.db.connection import DatabaseManager
from src.pipeline.config import Config

logger = logging.getLogger(__name__)


class Memphis311Ingester:
    """Ingests Memphis 311 service requests from Socrata API into raw_events table."""

    def __init__(self, config: Config, db_manager: DatabaseManager):
        """Initialize ingester.

        Args:
            config: Configuration object
            db_manager: Database manager instance
        """
        self.config = config
        self.db = db_manager

        # Initialize Socrata client
        self.client = Socrata(
            config.SOCRATA_DOMAIN,
            config.SOCRATA_APP_TOKEN,
        )

        logger.info(f"Memphis311Ingester initialized for dataset {config.SOCRATA_DATASET_ID}")

    def fetch_records(
        self, offset: int = 0, limit: int = 1000
    ) -> List[Dict]:
        """Fetch records from Memphis 311 API.

        Args:
            offset: Starting record offset
            limit: Number of records to fetch

        Returns:
            List of record dictionaries from API
        """
        try:
            logger.debug(f"Fetching {limit} records at offset {offset}")

            results = self.client.get(
                self.config.SOCRATA_DATASET_ID,
                limit=limit,
                offset=offset,
                order=":id",  # Consistent ordering
            )

            logger.debug(f"Fetched {len(results)} records from API")
            return results

        except Exception as e:
            logger.error(f"Error fetching records from API: {e}")
            raise

    def insert_raw_events(self, records: List[Dict]) -> int:
        """Insert records into raw_events table (idempotent).

        Uses ON CONFLICT DO NOTHING to ensure idempotent ingestion.
        Records are identified by (source_system, source_object_id) unique constraint.

        Args:
            records: List of record dictionaries from API

        Returns:
            Number of new records inserted
        """
        if not records:
            logger.warning("No records provided to insert_raw_events")
            return 0

        insert_query = text(
            """
            INSERT INTO public.raw_events (source_system, source_object_id, raw_payload)
            VALUES (:source_system, :source_id, :payload)
            ON CONFLICT (source_system, source_object_id) DO NOTHING
            RETURNING id
            """
        )

        inserted_count = 0
        skipped_count = 0

        with self.db.get_session() as session:
            for record in records:
                # Extract unique ID from record
                source_id = record.get("id") or record.get("service_request_id")

                if not source_id:
                    logger.warning(f"Record missing ID field: {record}")
                    skipped_count += 1
                    continue

                try:
                    result = session.execute(
                        insert_query,
                        {
                            "source_system": "memphis_311",
                            "source_id": str(source_id),
                            "payload": json.dumps(record),
                        },
                    )

                    if result.rowcount and result.rowcount > 0:
                        inserted_count += 1
                    else:
                        # Record already exists (ON CONFLICT DO NOTHING)
                        pass

                except Exception as e:
                    logger.error(f"Error inserting record {source_id}: {e}")
                    skipped_count += 1
                    continue

        logger.info(
            f"Inserted {inserted_count} new records, "
            f"skipped {skipped_count} (already exist or invalid)"
        )

        return inserted_count

    def start_run(self) -> int:
        """Log the start of a pipeline run (User Story 1.3).

        Returns:
            run_id for this execution
        """
        insert_query = text(
            """
            INSERT INTO public.pipeline_runs
            (pipeline_name, started_at, status, config_snapshot)
            VALUES (:pipeline_name, NOW(), 'running', :config)
            RETURNING run_id
            """
        )

        config_snapshot = {
            "batch_size": self.config.BATCH_SIZE,
            "max_records": self.config.MAX_RECORDS,
            "dataset_id": self.config.SOCRATA_DATASET_ID,
        }

        with self.db.get_session() as session:
            result = session.execute(
                insert_query,
                {
                    "pipeline_name": "memphis_311_ingest",
                    "config": json.dumps(config_snapshot),
                },
            )
            run_id = result.scalar()
            logger.info(f"Started pipeline run {run_id}")
            return run_id

    def complete_run(self, run_id: int, metrics: Dict) -> None:
        """Mark pipeline run as complete with metrics (User Story 1.3).

        Args:
            run_id: Run ID from start_run()
            metrics: Dictionary with run results
        """
        # Calculate data freshness
        freshness_query = text(
            """
            SELECT MAX(raw_payload->>'created_date')::TIMESTAMP as max_event_date
            FROM public.raw_events
            WHERE source_system = 'memphis_311'
            """
        )

        with self.db.get_session() as session:
            result = session.execute(freshness_query).fetchone()
            max_event_date = result[0] if result else None

            # Calculate lag in days
            data_lag_days = None
            if max_event_date:
                lag = datetime.now() - max_event_date
                data_lag_days = lag.total_seconds() / 86400  # Convert to days

            # Update run record
            update_query = text(
                """
                UPDATE public.pipeline_runs
                SET
                    completed_at = NOW(),
                    duration_seconds = EXTRACT(EPOCH FROM (NOW() - started_at)),
                    status = :status,
                    records_fetched = :records_fetched,
                    records_inserted = :records_inserted,
                    records_skipped = :records_skipped,
                    records_failed = :records_failed,
                    max_event_date = :max_event_date,
                    data_lag_days = :data_lag_days,
                    error_message = :error_message
                WHERE run_id = :run_id
                """
            )

            session.execute(
                update_query,
                {
                    "run_id": run_id,
                    "status": metrics.get("status", "success"),
                    "records_fetched": metrics.get("records_fetched", 0),
                    "records_inserted": metrics.get("records_inserted", 0),
                    "records_skipped": metrics.get("records_skipped", 0),
                    "records_failed": metrics.get("records_failed", 0),
                    "max_event_date": max_event_date,
                    "data_lag_days": data_lag_days,
                    "error_message": metrics.get("error_message"),
                },
            )

            logger.info(f"Completed pipeline run {run_id} with status: {metrics.get('status')}")
            if data_lag_days is not None:
                logger.info(f"Data freshness: {data_lag_days:.1f} days behind")

    def fail_run(self, run_id: int, error: Exception) -> None:
        """Mark pipeline run as failed (User Story 1.3).

        Args:
            run_id: Run ID from start_run()
            error: Exception that caused the failure
        """
        update_query = text(
            """
            UPDATE public.pipeline_runs
            SET
                completed_at = NOW(),
                duration_seconds = EXTRACT(EPOCH FROM (NOW() - started_at)),
                status = 'failed',
                error_message = :error_message
            WHERE run_id = :run_id
            """
        )

        with self.db.get_session() as session:
            session.execute(
                update_query,
                {"run_id": run_id, "error_message": str(error)},
            )
            logger.error(f"Failed pipeline run {run_id}: {error}")

    def run_full_ingest(self) -> int:
        """Run complete ingestion with pagination and run logging (User Story 1.3).

        Fetches all records from Memphis 311 API using pagination and loads
        into raw_events table. Idempotent - can be run multiple times safely.
        Logs all run metrics to pipeline_runs table for monitoring.

        Returns:
            Total number of new records inserted
        """
        # Start run logging (User Story 1.3)
        run_id = self.start_run()

        offset = 0
        batch_size = self.config.BATCH_SIZE
        total_inserted = 0
        total_fetched = 0
        total_skipped = 0
        max_records = (
            int(self.config.MAX_RECORDS) if self.config.MAX_RECORDS else None
        )

        logger.info("=" * 60)
        logger.info("Starting Memphis 311 data ingestion...")
        logger.info(f"Batch size: {batch_size}")
        if max_records:
            logger.info(f"Max records limit: {max_records}")
        logger.info("=" * 60)

        try:
            while True:
                logger.info(f"\nFetching batch at offset {offset}...")

                # Fetch records from API
                records = self.fetch_records(offset=offset, limit=batch_size)

                if not records:
                    logger.info("No more records to fetch from API")
                    break

                # Insert into database
                batch_inserted = self.insert_raw_events(records)
                total_fetched += len(records)
                total_inserted += batch_inserted
                total_skipped += (len(records) - batch_inserted)

                offset += len(records)

                # Check if we've reached the max_records limit
                if max_records and offset >= max_records:
                    logger.info(f"Reached max_records limit: {max_records}")
                    break

                logger.info(f"Progress: {offset} records processed, {total_inserted} new")

        except KeyboardInterrupt:
            logger.warning("Ingestion interrupted by user")
            # Log failure (User Story 1.3)
            self.fail_run(run_id, Exception("User interrupted ingestion"))
            raise
        except Exception as e:
            logger.error(f"Fatal error during ingestion: {e}")
            # Log failure (User Story 1.3)
            self.fail_run(run_id, e)
            raise

        # Complete run with success metrics (User Story 1.3)
        self.complete_run(
            run_id,
            {
                "status": "success",
                "records_fetched": total_fetched,
                "records_inserted": total_inserted,
                "records_skipped": total_skipped,
                "records_failed": 0,
            },
        )

        logger.info("=" * 60)
        logger.info(f"Ingestion complete!")
        logger.info(f"Total new records inserted: {total_inserted}")
        logger.info(f"Total records skipped: {total_skipped}")
        logger.info(f"Run ID: {run_id}")
        logger.info("=" * 60)

        return total_inserted

    def verify_ingestion(self) -> Dict[str, any]:
        """Verify ingestion results by checking raw_events table.

        Returns:
            Dictionary with verification metrics
        """
        query = text(
            """
            SELECT
                COUNT(*) as total_records,
                COUNT(DISTINCT source_object_id) as unique_records,
                MIN(ingested_at) as earliest_ingest,
                MAX(ingested_at) as latest_ingest
            FROM public.raw_events
            WHERE source_system = 'memphis_311'
            """
        )

        try:
            with self.db.get_session() as session:
                result = session.execute(query).fetchone()

                metrics = {
                    "total_records": result[0],
                    "unique_records": result[1],
                    "earliest_ingest": result[2],
                    "latest_ingest": result[3],
                }

                logger.info("Ingestion verification:")
                logger.info(f"  Total records in raw_events: {metrics['total_records']}")
                logger.info(
                    f"  Unique records (by ID): {metrics['unique_records']}"
                )
                logger.info(
                    f"  Date range: {metrics['earliest_ingest']} to {metrics['latest_ingest']}"
                )

                return metrics

        except Exception as e:
            logger.error(f"Error verifying ingestion: {e}")
            raise


def main():
    """CLI entry point for data ingestion."""
    import sys

    # Setup logging
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    )

    try:
        # Validate configuration
        config = Config()
        config.validate()

        # Initialize database manager
        db = DatabaseManager(config.database_url)

        # Check if raw_events table exists
        if not db.table_exists("raw_events"):
            logger.error(
                "raw_events table not found. Run database setup script first: "
                "scripts/setup_db.sh"
            )
            sys.exit(1)

        # Run ingestion
        ingester = Memphis311Ingester(config, db)
        total_inserted = ingester.run_full_ingest()

        # Verify results
        metrics = ingester.verify_ingestion()

        # Cleanup
        db.close()

        sys.exit(0 if total_inserted > 0 else 1)

    except Exception as e:
        logger.critical(f"Critical error: {e}")
        sys.exit(1)


if __name__ == "__main__":
    main()
