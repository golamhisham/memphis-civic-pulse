"""Query utilities for pipeline run status and data freshness (User Story 1.3)."""

import logging
from sqlalchemy import text

from src.db.connection import DatabaseManager
from src.pipeline.config import Config

logger = logging.getLogger(__name__)


def get_latest_run_status(db: DatabaseManager) -> dict:
    """Get the status of the latest pipeline run (User Story 1.3).

    Returns:
        Dictionary with latest run metrics
    """
    query = text(
        """
        SELECT
            pipeline_name,
            run_id,
            started_at,
            completed_at,
            duration_seconds,
            status,
            records_fetched,
            records_inserted,
            data_lag_days,
            health_status
        FROM public.v_latest_pipeline_run
        WHERE pipeline_name = 'memphis_311_ingest'
        """
    )

    try:
        with db.get_session() as session:
            result = session.execute(query).fetchone()
            if not result:
                return {"error": "No pipeline runs found"}

            return {
                "pipeline_name": result[0],
                "run_id": result[1],
                "started_at": result[2],
                "completed_at": result[3],
                "duration_seconds": float(result[4]) if result[4] else None,
                "status": result[5],
                "records_fetched": result[6],
                "records_inserted": result[7],
                "data_lag_days": float(result[8]) if result[8] else None,
                "health_status": result[9],
            }
    except Exception as e:
        logger.error(f"Error getting run status: {e}")
        return {"error": str(e)}


def get_data_freshness(db: DatabaseManager) -> dict:
    """Get data freshness metrics (User Story 1.3).

    Returns:
        Dictionary with freshness metrics
    """
    query = text(
        """
        SELECT
            source_system,
            total_records,
            last_ingest_time,
            max_event_date,
            days_behind,
            freshness_status
        FROM public.v_data_freshness
        WHERE source_system = 'memphis_311'
        """
    )

    try:
        with db.get_session() as session:
            result = session.execute(query).fetchone()
            if not result:
                return {"error": "No data found"}

            return {
                "source_system": result[0],
                "total_records": result[1],
                "last_ingest_time": result[2],
                "max_event_date": result[3],
                "days_behind": int(result[4]) if result[4] else None,
                "freshness_status": result[5],
            }
    except Exception as e:
        logger.error(f"Error getting data freshness: {e}")
        return {"error": str(e)}


def main():
    """CLI to check pipeline status and data freshness (User Story 1.3)."""
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    )

    config = Config()
    db = DatabaseManager(config.database_url)

    try:
        print("\n" + "=" * 70)
        print("PIPELINE STATUS (User Story 1.3: Run Logging)")
        print("=" * 70)

        status = get_latest_run_status(db)
        if "error" in status:
            print(f"Error: {status['error']}")
        else:
            for key, value in status.items():
                print(f"  {key:.<30} {value}")

        print("\n" + "=" * 70)
        print("DATA FRESHNESS (User Story 1.3: Data Freshness Metric)")
        print("=" * 70)

        freshness = get_data_freshness(db)
        if "error" in freshness:
            print(f"Error: {freshness['error']}")
        else:
            for key, value in freshness.items():
                print(f"  {key:.<30} {value}")

        print("\n" + "=" * 70 + "\n")

    finally:
        db.close()


if __name__ == "__main__":
    main()
