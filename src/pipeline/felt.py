"""Felt map publication: point layer export and management (User Story 4.1)."""

import json
import logging
from datetime import datetime
from sqlalchemy import text
from src.db.connection import DatabaseManager

logger = logging.getLogger(__name__)


class FeltPublisher:
    """Manage point layer publication to Felt and GIS tools."""

    def __init__(self, db: DatabaseManager):
        self.db = db

    def get_recent_points(self, days: int = 30, category: str = None) -> list:
        """Retrieve recent events as points with all attributes for popups.

        Args:
            days: Number of days in past to include
            category: Optional category group filter (e.g., 'STREET_MAINTENANCE')

        Returns:
            List of dictionaries with point attributes
        """
        query = text("""
            SELECT
                request_id,
                request_type_normalized,
                category_group,
                reported_at,
                closed_at,
                latitude,
                longitude,
                address,
                status_display,
                response_time_hours,
                ward,
                zipcode
            FROM public.v_point_layer_by_time_window
            WHERE time_window IN ('LAST_7', 'LAST_30', 'LAST_90')
            AND (:category IS NULL OR category_group = :category)
            ORDER BY reported_at DESC
            LIMIT 10000
        """)

        with self.db.get_session() as session:
            results = session.execute(query, {"category": category})
            points = []
            for row in results:
                points.append({
                    "request_id": row[0],
                    "request_type": row[1],
                    "category": row[2],
                    "reported_at": row[3],
                    "closed_at": row[4],
                    "latitude": float(row[5]) if row[5] else None,
                    "longitude": float(row[6]) if row[6] else None,
                    "address": row[7],
                    "status": row[8],
                    "response_hours": float(row[9]) if row[9] else None,
                    "ward": row[10],
                    "zipcode": row[11],
                })
            return points

    def get_open_issues(self, limit: int = 5000) -> list:
        """Get all currently open (unresolved) issues as points.

        Args:
            limit: Maximum points to return

        Returns:
            List of dictionaries with open issue details
        """
        query = text("""
            SELECT
                request_id,
                request_type_normalized,
                category_group,
                reported_at,
                latitude,
                longitude,
                address,
                days_open
            FROM public.v_point_layer_open_issues
            LIMIT :limit
        """)

        with self.db.get_session() as session:
            results = session.execute(query, {"limit": limit})
            points = []
            for row in results:
                points.append({
                    "request_id": row[0],
                    "request_type": row[1],
                    "category": row[2],
                    "reported_at": row[3],
                    "latitude": float(row[4]) if row[4] else None,
                    "longitude": float(row[5]) if row[5] else None,
                    "address": row[6],
                    "days_open": row[7],
                    "priority": "HIGH" if row[7] and row[7] >= 30 else "NORMAL",
                })
            return points

    def get_hotspot_points(self, limit: int = 1000) -> list:
        """Get points from high-density areas (hotspots).

        Args:
            limit: Maximum points to return

        Returns:
            List of dictionaries with hotspot points
        """
        query = text("""
            SELECT
                f.request_id,
                f.request_type_normalized,
                fc.category_group,
                f.reported_at,
                f.latitude,
                f.longitude,
                f.address,
                f.status_normalized
            FROM public.fact_events f
            LEFT JOIN public.v_fact_events_with_categories fc ON f.request_id = fc.request_id
            WHERE f.latitude IS NOT NULL AND f.longitude IS NOT NULL
            AND f.geo_area_id_primary IS NOT NULL
            ORDER BY f.reported_at DESC
            LIMIT :limit
        """)

        with self.db.get_session() as session:
            results = session.execute(query, {"limit": limit})
            points = []
            for row in results:
                points.append({
                    "request_id": row[0],
                    "request_type": row[1],
                    "category": row[2],
                    "reported_at": row[3],
                    "latitude": float(row[4]) if row[4] else None,
                    "longitude": float(row[5]) if row[5] else None,
                    "address": row[6],
                    "status": row[7],
                })
            return points

    def export_geojson(self, time_window: str = "LAST_30",
                      category: str = None, status: str = "ALL") -> dict:
        """Export points as GeoJSON FeatureCollection.

        Args:
            time_window: 'LAST_7', 'LAST_30', 'LAST_90', 'YTD', 'ALL_TIME'
            category: Optional category group filter
            status: 'ALL', 'OPEN', 'CLOSED'

        Returns:
            GeoJSON FeatureCollection
        """
        query = text("""
            SELECT * FROM public.generate_point_layer_geojson(
                :time_window, :category, :status
            )
        """)

        with self.db.get_session() as session:
            result = session.execute(query, {
                "time_window": time_window,
                "category": category,
                "status": status,
            })
            geojson = result.scalar()

            if geojson:
                logger.info(f"Exported GeoJSON: {time_window}, {category}, {status}")
                return geojson
            else:
                logger.warning("No GeoJSON result")
                return {"type": "FeatureCollection", "features": []}

    def get_layer_summary(self) -> dict:
        """Get summary statistics for point layer display.

        Returns:
            Dictionary with summary metrics
        """
        query = text("""
            SELECT
                total_visible_points,
                open_count,
                closed_count,
                oldest_point,
                newest_point,
                categories_represented,
                avg_response_hours_closed
            FROM public.v_point_layer_summary
        """)

        with self.db.get_session() as session:
            result = session.execute(query)
            row = result.fetchone()

            if row:
                return {
                    "total_visible_points": row[0],
                    "open_count": row[1],
                    "closed_count": row[2],
                    "oldest_point": row[3],
                    "newest_point": row[4],
                    "categories_represented": row[5],
                    "avg_response_hours_closed": float(row[6]) if row[6] else 0,
                }
            else:
                return {}

    def save_snapshot(self, time_window: str, category: str = None,
                     status: str = "ALL", geojson_url: str = None) -> int:
        """Save a point layer snapshot for historical tracking.

        Args:
            time_window: Time window name
            category: Optional category filter
            status: Status filter
            geojson_url: URL where GeoJSON was exported

        Returns:
            Snapshot ID
        """
        insert_query = text("""
            INSERT INTO public.point_layer_snapshot
                (snapshot_date, time_window, category_filter, status_filter,
                 point_count, geojson_url, metadata_json)
            SELECT
                CURRENT_TIMESTAMP,
                :time_window,
                :category,
                :status,
                COUNT(*) as point_count,
                :url,
                json_build_object(
                    'export_time', NOW(),
                    'time_window', :time_window,
                    'category', :category,
                    'status', :status
                )
            FROM public.v_point_layer_by_time_window
            WHERE (1=1)
            AND (:category IS NULL OR category_group = :category)
            RETURNING snapshot_id
        """)

        with self.db.get_session() as session:
            result = session.execute(insert_query, {
                "time_window": time_window,
                "category": category,
                "status": status,
                "url": geojson_url,
            })
            snapshot_id = result.scalar()
            logger.info(f"Saved snapshot {snapshot_id}: {time_window}")
            return snapshot_id

    def get_popup_template(self) -> dict:
        """Get HTML template for point popups on Felt map.

        Returns:
            Dictionary with popup field mapping
        """
        return {
            "title": "request_id",
            "fields": [
                {
                    "name": "request_type",
                    "label": "Request Type",
                    "type": "text",
                },
                {
                    "name": "category",
                    "label": "Category",
                    "type": "text",
                    "style": "bold",
                },
                {
                    "name": "reported_at",
                    "label": "Reported",
                    "type": "date",
                },
                {
                    "name": "status",
                    "label": "Status",
                    "type": "text",
                    "conditional_color": {
                        "OPEN": "#FF6B6B",
                        "CLOSED": "#51CF66",
                        "UNKNOWN": "#95A5A6",
                    },
                },
                {
                    "name": "address",
                    "label": "Address",
                    "type": "text",
                },
                {
                    "name": "response_hours",
                    "label": "Response Time (hours)",
                    "type": "number",
                    "visible_if": "status === 'CLOSED'",
                },
                {
                    "name": "days_open",
                    "label": "Days Open",
                    "type": "number",
                    "visible_if": "status === 'OPEN'",
                },
            ],
        }

    def run_point_layer_export(self, time_windows: list = None) -> dict:
        """Run complete point layer export for all time windows (User Story 4.1).

        Args:
            time_windows: List of time windows to export (default: all)

        Returns:
            Dictionary with export results
        """
        if time_windows is None:
            time_windows = ["LAST_7", "LAST_30", "LAST_90", "YTD", "ALL_TIME"]

        logger.info("=" * 60)
        logger.info("Exporting point layers for Felt (User Story 4.1)...")
        logger.info("=" * 60)

        exports = {}
        for tw in time_windows:
            try:
                geojson = self.export_geojson(time_window=tw, status="ALL")
                feature_count = len(geojson.get("features", []))
                exports[tw] = {
                    "status": "success",
                    "feature_count": feature_count,
                    "export_time": datetime.now().isoformat(),
                }
                logger.info(f"✓ {tw}: {feature_count} features")
            except Exception as e:
                logger.error(f"✗ {tw}: {e}")
                exports[tw] = {"status": "error", "error": str(e)}

        # Get summary statistics
        summary = self.get_layer_summary()

        logger.info("=" * 60)
        logger.info("Point layer export complete!")
        logger.info("=" * 60)

        return {
            "status": "success",
            "exports": exports,
            "summary": summary,
            "popup_template": self.get_popup_template(),
        }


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

        publisher = FeltPublisher(db)
        result = publisher.run_point_layer_export()

        db.close()
        sys.exit(0)

    except Exception as e:
        logger.critical(f"Critical error: {e}")
        sys.exit(1)


if __name__ == "__main__":
    main()
