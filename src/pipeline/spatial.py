"""Spatial analysis pipeline: point-in-polygon joins and geo metrics (User Stories 3.2-3.3)."""

import logging
from sqlalchemy import text
from src.db.connection import DatabaseManager

logger = logging.getLogger(__name__)


class SpatialProcessor:
    """Process geographic joins and create choropleth-ready metrics."""

    def __init__(self, db: DatabaseManager):
        self.db = db

    def refresh_geo_joins(self) -> dict:
        """Perform point-in-polygon joins to assign events to geographic areas (User Story 3.2).

        Returns:
            Dictionary with match statistics
        """
        query = text("""
            SELECT * FROM public.refresh_fact_events_geo_joins()
        """)

        with self.db.get_session() as session:
            result = session.execute(query)
            row = result.fetchone()

            if row:
                stats = {
                    "total_events": row[0],
                    "events_with_location": row[1],
                    "events_matched": row[2],
                    "events_unmatched": row[3],
                    "match_rate_pct": float(row[4]) if row[4] else 0.0,
                    "primary_geo_type": row[5],
                }

                logger.info(f"Geo joins complete:")
                logger.info(f"  Total events: {stats['total_events']}")
                logger.info(f"  With location: {stats['events_with_location']}")
                logger.info(f"  Matched: {stats['events_matched']}")
                logger.info(f"  Unmatched: {stats['events_unmatched']}")
                logger.info(f"  Match rate: {stats['match_rate_pct']}%")

                return stats
            else:
                logger.warning("No results from geo joins function")
                return {}

    def refresh_geo_metrics(self, time_window: str = "ALL_TIME") -> dict:
        """Refresh choropleth-ready metrics for all geographic areas (User Story 3.3).

        Args:
            time_window: One of 'ALL_TIME', 'LAST_30', 'LAST_90', 'YTD'

        Returns:
            Dictionary with refresh statistics
        """
        query = text("""
            SELECT * FROM public.refresh_geo_metrics(:time_window)
        """)

        with self.db.get_session() as session:
            result = session.execute(query, {"time_window": time_window})
            row = result.fetchone()

            if row:
                stats = {
                    "areas_updated": row[0],
                    "metrics_inserted": row[1],
                    "metrics_updated": row[2],
                    "time_window": time_window,
                }

                logger.info(f"Geo metrics refresh complete ({time_window}):")
                logger.info(f"  Areas updated: {stats['areas_updated']}")
                logger.info(f"  Metrics inserted/updated: {stats['metrics_inserted']}")

                return stats
            else:
                logger.warning("No results from geo metrics function")
                return {}

    def get_match_statistics(self) -> dict:
        """Retrieve current point-in-polygon match statistics.

        Returns:
            Dictionary with match rate and counts
        """
        query = text("""
            SELECT
                total_events,
                events_with_location,
                events_matched,
                events_unmatched,
                match_rate_pct
            FROM public.v_geo_join_statistics
        """)

        with self.db.get_session() as session:
            result = session.execute(query)
            row = result.fetchone()

            if row:
                return {
                    "total_events": row[0],
                    "events_with_location": row[1],
                    "events_matched": row[2],
                    "events_unmatched": row[3],
                    "match_rate_pct": float(row[4]) if row[4] else 0.0,
                }
            else:
                return {}

    def get_unmatched_events(self, limit: int = 100) -> list:
        """Retrieve events that couldn't be matched to geographic areas.

        Args:
            limit: Maximum number of events to return

        Returns:
            List of dictionaries with event details
        """
        query = text("""
            SELECT
                request_id,
                request_type_normalized,
                reported_at,
                latitude,
                longitude,
                address,
                geo_join_error
            FROM public.v_geo_unmatched_events
            LIMIT :limit
        """)

        with self.db.get_session() as session:
            results = session.execute(query, {"limit": limit})
            events = []
            for row in results:
                events.append({
                    "request_id": row[0],
                    "request_type": row[1],
                    "reported_at": row[2],
                    "latitude": float(row[3]) if row[3] else None,
                    "longitude": float(row[4]) if row[4] else None,
                    "address": row[5],
                    "error": row[6],
                })
            return events

    def get_hotspots(self, limit: int = 25) -> list:
        """Retrieve top problem areas by event density.

        Args:
            limit: Maximum number of areas to return

        Returns:
            List of dictionaries with area metrics
        """
        query = text("""
            SELECT
                rank,
                geo_type,
                geo_name,
                events_per_sqmi,
                total_events,
                avg_response_hours,
                pct_events_open,
                metric_date
            FROM public.v_geo_hotspots
            LIMIT :limit
        """)

        with self.db.get_session() as session:
            results = session.execute(query, {"limit": limit})
            hotspots = []
            for row in results:
                hotspots.append({
                    "rank": row[0],
                    "geo_type": row[1],
                    "geo_name": row[2],
                    "events_per_sqmi": float(row[3]) if row[3] else 0,
                    "total_events": row[4],
                    "avg_response_hours": float(row[5]) if row[5] else None,
                    "pct_events_open": float(row[6]) if row[6] else 0,
                    "metric_date": row[7],
                })
            return hotspots

    def run_full_spatial_pipeline(self) -> dict:
        """Run complete spatial analysis pipeline (User Stories 3.2-3.3).

        Returns:
            Dictionary with pipeline results
        """
        logger.info("=" * 60)
        logger.info("Starting spatial analysis pipeline (User Stories 3.2-3.3)...")
        logger.info("=" * 60)

        try:
            # Step 1: Perform point-in-polygon joins
            join_stats = self.refresh_geo_joins()

            # Step 2: Refresh choropleth metrics for all time windows
            all_time_stats = self.refresh_geo_metrics("ALL_TIME")
            last_30_stats = self.refresh_geo_metrics("LAST_30")
            last_90_stats = self.refresh_geo_metrics("LAST_90")
            ytd_stats = self.refresh_geo_metrics("YTD")

            logger.info("=" * 60)
            logger.info("Spatial analysis pipeline complete!")
            logger.info("=" * 60)

            return {
                "status": "success",
                "geo_joins": join_stats,
                "metrics": {
                    "all_time": all_time_stats,
                    "last_30": last_30_stats,
                    "last_90": last_90_stats,
                    "ytd": ytd_stats,
                },
            }

        except Exception as e:
            logger.error(f"Error during spatial analysis: {e}")
            raise


def main():
    """CLI entry point."""
    import sys
    from src.pipeline.config import Config

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    )

    try:
        config = Config()
        db = DatabaseManager(config.database_url)

        processor = SpatialProcessor(db)
        result = processor.run_full_spatial_pipeline()

        db.close()
        sys.exit(0)

    except Exception as e:
        logger.critical(f"Critical error: {e}")
        sys.exit(1)


if __name__ == "__main__":
    main()
