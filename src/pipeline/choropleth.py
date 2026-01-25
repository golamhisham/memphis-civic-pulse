"""Choropleth layer publication for Felt maps (User Stories 4.2 & 4.3)."""

import json
import logging
from datetime import datetime
from sqlalchemy import text
from src.db.connection import DatabaseManager

logger = logging.getLogger(__name__)


class ChoropleakPublisher:
    """Manage choropleth layer publication to Felt."""

    def __init__(self, db: DatabaseManager):
        self.db = db

    def export_volume_layer_geojson(self, time_window: str = "ALL_TIME") -> dict:
        """Export request volume choropleth as GeoJSON (User Story 4.2).

        Args:
            time_window: 'ALL_TIME', 'LAST_30', 'LAST_90', 'YTD'

        Returns:
            GeoJSON FeatureCollection
        """
        query = text("""
            SELECT
                geo_area_id,
                geo_type,
                geo_id,
                geo_name,
                ST_AsGeoJSON(geometry) as geometry,
                request_count,
                request_density,
                open_requests,
                closed_requests,
                percent_open,
                dominant_category,
                color_by_density,
                street_maintenance_count,
                traffic_control_count,
                infrastructure_count,
                public_safety_count,
                code_enforcement_count,
                parks_recreation_count,
                utilities_count,
                other_count,
                metric_date,
                time_window
            FROM public.v_choropleth_volume_layer
        """)

        with self.db.get_session() as session:
            results = session.execute(query)
            features = []

            for row in results:
                if row[4]:  # geometry exists
                    geom = json.loads(row[4])
                    feature = {
                        "type": "Feature",
                        "geometry": geom,
                        "properties": {
                            "geo_id": row[2],
                            "geo_name": row[3],
                            "request_count": row[5],
                            "request_density": float(row[6]) if row[6] else 0,
                            "open_requests": row[7],
                            "closed_requests": row[8],
                            "percent_open": float(row[9]) if row[9] else 0,
                            "dominant_category": row[10],
                            "color_by_density": row[11],
                            "categories": {
                                "street_maintenance": row[12],
                                "traffic_control": row[13],
                                "infrastructure": row[14],
                                "public_safety": row[15],
                                "code_enforcement": row[16],
                                "parks_recreation": row[17],
                                "utilities": row[18],
                                "other": row[19],
                            },
                            "metric_date": row[20].isoformat() if row[20] else None,
                        },
                    }
                    features.append(feature)

            geojson = {
                "type": "FeatureCollection",
                "name": "Request Volume Density",
                "features": features,
                "metadata": {
                    "layer_name": "Request Volume Density",
                    "metric": "requests_per_square_mile",
                    "time_window": time_window,
                    "feature_count": len(features),
                    "export_time": datetime.now().isoformat(),
                },
            }

            logger.info(f"Exported volume layer: {len(features)} features")
            return geojson

    def export_response_time_layer_geojson(self) -> dict:
        """Export response time equity signal choropleth (User Story 4.3).

        Returns:
            GeoJSON FeatureCollection with response time metrics
        """
        query = text("""
            SELECT
                geo_area_id,
                geo_name,
                ST_AsGeoJSON(geometry) as geometry,
                avg_response_hours,
                median_response_hours,
                closed_events_in_period,
                color_by_response_time,
                response_time_signal,
                total_events,
                open_events,
                pct_open
            FROM public.v_choropleth_equity_response_time
        """)

        with self.db.get_session() as session:
            results = session.execute(query)
            features = []

            for row in results:
                if row[2]:  # geometry exists
                    geom = json.loads(row[2])
                    feature = {
                        "type": "Feature",
                        "geometry": geom,
                        "properties": {
                            "area_name": row[1],
                            "avg_response_hours": float(row[3]) if row[3] else None,
                            "median_response_hours": float(row[4]) if row[4] else None,
                            "closed_events_sample": row[5],
                            "response_time_signal": row[7],
                            "color": row[6],
                            "total_requests": row[8],
                            "open_requests": row[9],
                            "pct_open": float(row[10]) if row[10] else 0,
                        },
                    }
                    features.append(feature)

            geojson = {
                "type": "FeatureCollection",
                "name": "Median Response Time (Equity Signal)",
                "features": features,
                "metadata": {
                    "layer_name": "Equity Signal: Response Time",
                    "metric": "median_response_hours",
                    "interpretation": "Red areas (≥3 days) suggest equity concerns; green areas respond quickly",
                    "note": "Based on closed requests only; sample size varies by area",
                    "feature_count": len(features),
                    "export_time": datetime.now().isoformat(),
                },
            }

            logger.info(f"Exported response time layer: {len(features)} features")
            return geojson

    def export_backlog_layer_geojson(self) -> dict:
        """Export backlog equity signal choropleth (User Story 4.3).

        Returns:
            GeoJSON FeatureCollection with backlog metrics
        """
        query = text("""
            SELECT
                geo_area_id,
                geo_name,
                ST_AsGeoJSON(geometry) as geometry,
                total_requests,
                open_requests,
                percent_open,
                avg_days_open,
                oldest_open_request,
                color_by_backlog,
                backlog_signal,
                median_days_open
            FROM public.v_choropleth_equity_backlog
        """)

        with self.db.get_session() as session:
            results = session.execute(query)
            features = []

            for row in results:
                if row[2]:  # geometry exists
                    geom = json.loads(row[2])
                    feature = {
                        "type": "Feature",
                        "geometry": geom,
                        "properties": {
                            "area_name": row[1],
                            "total_requests": row[3],
                            "open_requests": row[4],
                            "percent_open": float(row[5]) if row[5] else 0,
                            "avg_days_open": float(row[6]) if row[6] else None,
                            "median_days_open": float(row[10]) if row[10] else None,
                            "oldest_request_age_days": (
                                (datetime.now() - row[7]).days if row[7] else None
                            ),
                            "backlog_signal": row[9],
                            "color": row[8],
                        },
                    }
                    features.append(feature)

            geojson = {
                "type": "FeatureCollection",
                "name": "Open Request Backlog (Equity Signal)",
                "features": features,
                "metadata": {
                    "layer_name": "Equity Signal: Backlog",
                    "metric": "percent_open",
                    "interpretation": "Red areas (>10% open) have capacity concerns; green areas keep pace",
                    "note": "High backlog + high volume = critical priority",
                    "feature_count": len(features),
                    "export_time": datetime.now().isoformat(),
                },
            }

            logger.info(f"Exported backlog layer: {len(features)} features")
            return geojson

    def get_layer_definitions(self) -> list:
        """Get layer metadata and interpretation guides for Felt (User Story 4.2 & 4.3).

        Returns:
            List of layer definitions with legend and interpretation
        """
        query = text("""
            SELECT
                layer_id,
                layer_name,
                short_name,
                description,
                metric_field,
                metric_unit,
                metric_definition,
                color_scale_type,
                intended_use,
                interpretation_notes,
                caveats
            FROM public.v_choropleth_layer_reference
        """)

        with self.db.get_session() as session:
            results = session.execute(query)
            definitions = []

            for row in results:
                definitions.append({
                    "id": row[0],
                    "name": row[1],
                    "short_name": row[2],
                    "description": row[3],
                    "metric_field": row[4],
                    "metric_unit": row[5],
                    "metric_definition": row[6],
                    "color_scale": row[7],
                    "intended_use": row[8],
                    "interpretation": row[9],
                    "caveats": row[10],
                })

            return definitions

    def get_color_legend(self, layer_name: str) -> dict:
        """Get color legend for choropleth layer (User Story 4.2 & 4.3).

        Args:
            layer_name: 'volume', 'response_time', or 'backlog'

        Returns:
            Dictionary with color stops and interpretation
        """
        legends = {
            "volume": {
                "title": "Request Density (requests/sq mi)",
                "scale_type": "sequential",
                "stops": [
                    {"value": 0, "color": "#CCCCCC", "label": "No data"},
                    {"value": 5, "color": "#90EE90", "label": "Low (5)"},
                    {"value": 10, "color": "#FFFF00", "label": "Medium (10)"},
                    {"value": 25, "color": "#FFA500", "label": "High (25)"},
                    {"value": 50, "color": "#FF0000", "label": "Very High (50)"},
                    {"value": 100, "color": "#8B0000", "label": "Critical (100+)"},
                ],
                "interpretation": "Darker colors = higher request volume. Combine with response time layer to identify overburdened areas.",
            },
            "response_time": {
                "title": "Median Response Time (hours)",
                "scale_type": "sequential",
                "stops": [
                    {"value": 0, "color": "#006400", "label": "Excellent (≤6h)"},
                    {"value": 6, "color": "#90EE90", "label": "Good (<24h)"},
                    {"value": 24, "color": "#FFFF00", "label": "Fair (24-48h)"},
                    {"value": 48, "color": "#FFA500", "label": "Slow (48-72h)"},
                    {"value": 72, "color": "#FF0000", "label": "Very Slow (72-168h)"},
                    {"value": 168, "color": "#8B0000", "label": "Critical (≥7 days)"},
                ],
                "interpretation": "Red areas indicate equity concerns. Long response times may reflect capacity constraints or service prioritization. Compare to volume and backlog layers.",
            },
            "backlog": {
                "title": "Open Request Rate (% of total)",
                "scale_type": "sequential",
                "stops": [
                    {"value": 0, "color": "#006400", "label": "Excellent (0%)"},
                    {"value": 1, "color": "#90EE90", "label": "Good (<5%)"},
                    {"value": 5, "color": "#FFFF00", "label": "Fair (5-10%)"},
                    {"value": 10, "color": "#FFA500", "label": "Elevated (10-20%)"},
                    {"value": 20, "color": "#FF0000", "label": "High (20-30%)"},
                    {"value": 30, "color": "#8B0000", "label": "Critical (>30%)"},
                ],
                "interpretation": "Red areas have capacity issues. High backlog + high volume = critical bottleneck. Investigate causes and resource allocation.",
            },
        }

        return legends.get(layer_name, {})

    def get_data_quality_report(self) -> dict:
        """Get data quality metrics for all choropleth layers (User Story 4.2 & 4.3).

        Returns:
            Dictionary with coverage and completeness metrics
        """
        query = text("""
            SELECT
                layer_name,
                areas_with_data,
                total_areas,
                data_coverage_pct,
                max_events_in_area,
                avg_events_per_area,
                max_density
            FROM public.v_choropleth_data_quality
        """)

        with self.db.get_session() as session:
            results = session.execute(query)
            report = {
                "timestamp": datetime.now().isoformat(),
                "layers": [],
            }

            for row in results:
                report["layers"].append({
                    "name": row[0],
                    "areas_with_data": row[1],
                    "total_areas": row[2],
                    "coverage_pct": float(row[3]) if row[3] else 0,
                    "max_value": float(row[6]) if row[6] else None,
                    "avg_value": float(row[5]) if row[5] else None,
                    "data_quality": "GOOD" if (row[3] and row[3] >= 80) else "FAIR" if (row[3] and row[3] >= 50) else "POOR",
                })

            return report

    def run_choropleth_export(self) -> dict:
        """Run complete choropleth layer export for Felt (User Stories 4.2 & 4.3).

        Returns:
            Dictionary with export results
        """
        logger.info("=" * 60)
        logger.info("Exporting choropleth layers for Felt (User Stories 4.2-4.3)...")
        logger.info("=" * 60)

        try:
            # Export all three layers
            volume_layer = self.export_volume_layer_geojson()
            response_time_layer = self.export_response_time_layer_geojson()
            backlog_layer = self.export_backlog_layer_geojson()

            # Get layer definitions
            definitions = self.get_layer_definitions()

            # Get color legends
            volume_legend = self.get_color_legend("volume")
            response_time_legend = self.get_color_legend("response_time")
            backlog_legend = self.get_color_legend("backlog")

            # Get data quality report
            quality_report = self.get_data_quality_report()

            logger.info("=" * 60)
            logger.info("Choropleth export complete!")
            logger.info("=" * 60)

            return {
                "status": "success",
                "export_time": datetime.now().isoformat(),
                "layers": {
                    "volume": {
                        "geojson": volume_layer,
                        "legend": volume_legend,
                        "feature_count": volume_layer["metadata"]["feature_count"],
                    },
                    "response_time": {
                        "geojson": response_time_layer,
                        "legend": response_time_legend,
                        "feature_count": response_time_layer["metadata"]["feature_count"],
                    },
                    "backlog": {
                        "geojson": backlog_layer,
                        "legend": backlog_legend,
                        "feature_count": backlog_layer["metadata"]["feature_count"],
                    },
                },
                "layer_definitions": definitions,
                "data_quality": quality_report,
            }

        except Exception as e:
            logger.error(f"Error during choropleth export: {e}")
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

        publisher = ChoropleakPublisher(db)
        result = publisher.run_choropleth_export()

        # Print summary
        logger.info("Export Summary:")
        for layer_name, layer_data in result.get("layers", {}).items():
            logger.info(f"  {layer_name}: {layer_data['feature_count']} features")

        db.close()
        sys.exit(0)

    except Exception as e:
        logger.critical(f"Critical error: {e}")
        sys.exit(1)


if __name__ == "__main__":
    main()
