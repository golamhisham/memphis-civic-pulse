"""
Geography Comparison Dashboard - Area rankings and hotspot analysis.

Features:
- Rankings table of areas by request volume
- Top problem areas (highest volume)
- Bottom areas (lowest volume)
- Request type distribution by geography
- Source selector for filtering
"""

from flask import Flask, render_template_string, request
import os
import psycopg2
import pandas as pd
import plotly.graph_objects as go
from datetime import datetime

app = Flask(__name__)

# -------- Config --------
DB_NAME = os.getenv("DB_NAME", "memphis_civic_pulse")
DB_USER = os.getenv("DB_USER", "golamhisham")
DB_PASSWORD = os.getenv("DB_PASSWORD", "postgres")
DB_HOST = os.getenv("DB_HOST", "localhost")
DB_PORT = int(os.getenv("DB_PORT", "5432"))

PLOT_CONFIG = {
    "displaylogo": False,
    "displayModeBar": False,
    "responsive": True,
    "scrollZoom": True,
}

# -------- DB --------
def get_db_connection():
    return psycopg2.connect(
        dbname=DB_NAME,
        user=DB_USER,
        password=DB_PASSWORD,
        host=DB_HOST,
        port=DB_PORT,
    )

def pct(part, whole) -> float:
    return (100.0 * float(part) / float(whole)) if whole else 0.0

def build_where(source_filter: str | None):
    where = "WHERE address IS NOT NULL AND address != ''"
    params = []

    if source_filter and source_filter != "ALL":
        where += " AND source_system = %s"
        params.append(source_filter)

    return where, params

def style_fig(fig: go.Figure, height: int = 360, margin: dict | None = None):
    fig.update_layout(
        height=height,
        margin=margin or dict(l=10, r=10, t=10, b=10),
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        font=dict(family="Inter, system-ui, -apple-system, Segoe UI, Roboto, Arial, sans-serif"),
        hoverlabel=dict(
            namelength=-1,
            bgcolor="rgba(16, 24, 40, 0.95)",
            bordercolor="#1a1a1a",
            font=dict(family="Inter, system-ui, -apple-system, Segoe UI, Roboto, Arial, sans-serif", size=13, color="white")
        ),
    )
    return fig

def empty_fig(message: str, height: int = 360):
    fig = go.Figure()
    fig.add_annotation(
        text=message,
        x=0.5, y=0.5,
        xref="paper", yref="paper",
        showarrow=False,
        font=dict(size=14),
    )
    fig.update_xaxes(visible=False)
    fig.update_yaxes(visible=False)
    fig.update_layout(
        height=height,
        margin=dict(l=10, r=10, t=10, b=10),
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
    )
    return fig

def create_all_charts(source_filter: str | None):
    conn = get_db_connection()
    try:
        # --- Get source options ---
        sources_df = pd.read_sql(
            "SELECT DISTINCT source_system FROM public.requests_raw ORDER BY source_system;",
            conn
        )
        source_options = sources_df["source_system"].tolist() if not sources_df.empty else []

        where, params = build_where(source_filter)

        # --- Area rankings (top 20) ---
        # Build params: params for subquery + params for main query
        subquery_params = params.copy() if params else []
        main_query_params = params.copy() if params else []
        all_params = subquery_params + main_query_params

        top_areas_query = f"""
            SELECT
                address,
                COUNT(*) as count,
                ROUND((100.0 * COUNT(*) / (SELECT COUNT(*) FROM public.requests_raw {where}))::NUMERIC, 2) as pct
            FROM public.requests_raw
            {where}
            GROUP BY address
            ORDER BY count DESC
            LIMIT 20
        """
        top_areas_df = pd.read_sql(top_areas_query, conn, params=all_params)

        # --- Bottom areas (least requests, min 5) ---
        bottom_areas_query = f"""
            SELECT
                address,
                COUNT(*) as count
            FROM public.requests_raw
            {where}
            GROUP BY address
            HAVING COUNT(*) >= 5
            ORDER BY count ASC
            LIMIT 20
        """
        bottom_areas_df = pd.read_sql(bottom_areas_query, conn, params=params)

        # --- Total unique areas ---
        areas_count_query = f"""
            SELECT COUNT(DISTINCT address) as count
            FROM public.requests_raw
            {where}
        """
        areas_count_df = pd.read_sql(areas_count_query, conn, params=params)
        unique_areas = areas_count_df["count"].iloc[0] if not areas_count_df.empty else 0

        # --- Request type distribution by top 10 areas ---
        # This query uses {where} twice, so we need params twice
        type_by_area_params = (params or []) + (params or [])
        type_by_area_query = f"""
            SELECT
                address,
                request_type,
                COUNT(*) as count
            FROM public.requests_raw
            {where}
            AND address IN (
                SELECT address FROM public.requests_raw
                {where}
                GROUP BY address
                ORDER BY COUNT(*) DESC
                LIMIT 10
            )
            GROUP BY address, request_type
            ORDER BY address, count DESC
        """
        type_by_area_df = pd.read_sql(type_by_area_query, conn, params=type_by_area_params)

        # --- Total requests ---
        total_query = f"""
            SELECT COUNT(*) as total
            FROM public.requests_raw
            {where}
        """
        total_df = pd.read_sql(total_query, conn, params=params)
        total_requests = total_df["total"].iloc[0] if not total_df.empty else 0

        # -------- Charts --------
        charts = {}

        # Chart 1: Top 20 areas (bar)
        if not top_areas_df.empty:
            fig_top = go.Figure(
                go.Bar(
                    y=top_areas_df["address"],
                    x=top_areas_df["count"],
                    orientation="h",
                    marker=dict(color="#EF4444"),
                    text=top_areas_df["pct"].apply(lambda x: f"{x}%"),
                    textposition="outside",
                )
            )
            fig_top.update_xaxes(title_text="Number of Requests")
            fig_top.update_yaxes(autorange="reversed")
            fig_top = style_fig(fig_top, height=500, margin=dict(l=300, r=50, t=10, b=10))
            charts["top"] = fig_top.to_json()
        else:
            charts["top"] = empty_fig("No geographic data available").to_json()

        # Chart 2: Bottom areas (min 5 requests)
        if not bottom_areas_df.empty:
            fig_bottom = go.Figure(
                go.Bar(
                    y=bottom_areas_df["address"],
                    x=bottom_areas_df["count"],
                    orientation="h",
                    marker=dict(color="#10B981"),
                )
            )
            fig_bottom.update_xaxes(title_text="Number of Requests")
            fig_bottom.update_yaxes(autorange="reversed")
            fig_bottom = style_fig(fig_bottom, height=400, margin=dict(l=300, r=10, t=10, b=10))
            charts["bottom"] = fig_bottom.to_json()
        else:
            charts["bottom"] = empty_fig("No areas with 5+ requests").to_json()

        # Chart 3: Request type distribution in top areas
        if not type_by_area_df.empty:
            fig_types = go.Figure()
            for area in type_by_area_df["address"].unique():
                area_data = type_by_area_df[type_by_area_df["address"] == area]
                fig_types.add_trace(
                    go.Bar(
                        name=area,
                        x=area_data["request_type"].str[:20],  # Truncate long names
                        y=area_data["count"],
                    )
                )

            fig_types.update_layout(barmode="group")
            fig_types.update_xaxes(title_text="Request Type")
            fig_types.update_yaxes(title_text="Count")
            fig_types = style_fig(fig_types, height=380, margin=dict(l=10, r=10, t=10, b=100))
            charts["types"] = fig_types.to_json()
        else:
            charts["types"] = empty_fig("No data").to_json()

        # -------- KPI Cards --------
        kpis = {
            "unique_areas": unique_areas,
            "total_requests": total_requests,
            "avg_per_area": int(total_requests / unique_areas) if unique_areas > 0 else 0,
            "top_area": top_areas_df["address"].iloc[0] if not top_areas_df.empty else "N/A",
            "top_area_count": top_areas_df["count"].iloc[0] if not top_areas_df.empty else 0,
        }

        return {
            "charts": charts,
            "kpis": kpis,
            "source_options": source_options,
            "current_source": source_filter or "ALL",
            "top_areas": top_areas_df.to_dict("records") if not top_areas_df.empty else [],
        }

    finally:
        conn.close()

@app.route("/")
def index():
    source_filter = request.args.get("source", "ALL")
    data = create_all_charts(source_filter)

    # Prepare top_areas with rank
    top_areas_with_rank = [
        {**area, "rank": idx + 1}
        for idx, area in enumerate(data["top_areas"])
    ]

    html = """
    <!DOCTYPE html>
    <html lang="en">
    <head>
        <meta charset="UTF-8">
        <meta name="viewport" content="width=device-width, initial-scale=1.0">
        <title>Geography Comparison - Memphis Civic Pulse</title>
        <script src="https://cdn.plot.ly/plotly-2.26.0.min.js"></script>
        <style>
            * {
                margin: 0;
                padding: 0;
                box-sizing: border-box;
            }

            body {
                font-family: Inter, system-ui, -apple-system, Segoe UI, Roboto, Arial, sans-serif;
                background: #f9fafb;
                color: #101828;
            }

            .container {
                max-width: 1400px;
                margin: 0 auto;
                padding: 24px;
            }

            .header {
                margin-bottom: 32px;
            }

            h1 {
                font-size: 32px;
                font-weight: 700;
                margin-bottom: 8px;
            }

            .subtitle {
                color: #667085;
                font-size: 16px;
            }

            .controls {
                display: flex;
                gap: 16px;
                margin-bottom: 24px;
                align-items: center;
            }

            .source-selector {
                padding: 8px 12px;
                border: 1px solid #d0d5dd;
                border-radius: 6px;
                font-size: 14px;
                background: white;
                cursor: pointer;
            }

            .kpi-grid {
                display: grid;
                grid-template-columns: repeat(auto-fit, minmax(220px, 1fr));
                gap: 16px;
                margin-bottom: 32px;
            }

            .kpi-card {
                background: white;
                border: 1px solid #e5e7eb;
                border-radius: 8px;
                padding: 20px;
                box-shadow: 0 1px 2px rgba(0,0,0,0.05);
            }

            .kpi-label {
                font-size: 12px;
                color: #667085;
                text-transform: uppercase;
                letter-spacing: 0.5px;
                margin-bottom: 8px;
            }

            .kpi-value {
                font-size: 32px;
                font-weight: 700;
                color: #101828;
                margin-bottom: 4px;
            }

            .kpi-subtitle {
                font-size: 13px;
                color: #667085;
            }

            .charts-grid {
                display: grid;
                grid-template-columns: repeat(auto-fit, minmax(500px, 1fr));
                gap: 20px;
                margin-bottom: 24px;
            }

            .chart-card {
                background: white;
                border: 1px solid #e5e7eb;
                border-radius: 8px;
                padding: 20px;
                box-shadow: 0 1px 2px rgba(0,0,0,0.05);
            }

            .chart-title {
                font-size: 14px;
                font-weight: 600;
                margin-bottom: 16px;
                color: #101828;
            }

            .chart-container {
                width: 100%;
                min-height: 350px;
            }

            .wide {
                grid-column: 1 / -1;
            }

            .table-section {
                background: white;
                border: 1px solid #e5e7eb;
                border-radius: 8px;
                padding: 20px;
                box-shadow: 0 1px 2px rgba(0,0,0,0.05);
                margin-bottom: 24px;
            }

            .table-title {
                font-size: 14px;
                font-weight: 600;
                margin-bottom: 16px;
                color: #101828;
            }

            table {
                width: 100%;
                border-collapse: collapse;
                font-size: 13px;
            }

            th {
                background: #f3f4f6;
                padding: 12px;
                text-align: left;
                font-weight: 600;
                color: #374151;
                border-bottom: 1px solid #e5e7eb;
            }

            td {
                padding: 12px;
                border-bottom: 1px solid #e5e7eb;
            }

            tr:hover {
                background: #f9fafb;
            }

            .rank {
                font-weight: 600;
                color: #EF4444;
            }

            .pct-badge {
                display: inline-block;
                background: #FEE2E2;
                color: #991B1B;
                padding: 4px 8px;
                border-radius: 4px;
                font-weight: 500;
                font-size: 12px;
            }
        </style>
    </head>
    <body>
        <div class="container">
            <div class="header">
                <h1>Geography Comparison</h1>
                <p class="subtitle">Analyze service request patterns across locations</p>
            </div>

            <div class="controls">
                <label for="source-filter">Data Source:</label>
                <select id="source-filter" class="source-selector" onchange="changeSource()">
                    <option value="ALL">All Sources</option>
                    {%- for source in source_options %}
                    <option value="{{ source }}"{% if source == current_source and source != 'ALL' %} selected{% endif %}>{{ source }}</option>
                    {%- endfor %}
                </select>
            </div>

            <div class="kpi-grid">
                <div class="kpi-card">
                    <div class="kpi-label">Unique Locations</div>
                    <div class="kpi-value">{{ "{:,}".format(kpis.unique_areas) }}</div>
                </div>

                <div class="kpi-card">
                    <div class="kpi-label">Total Requests</div>
                    <div class="kpi-value">{{ "{:,}".format(kpis.total_requests) }}</div>
                </div>

                <div class="kpi-card">
                    <div class="kpi-label">Avg per Location</div>
                    <div class="kpi-value">{{ kpis.avg_per_area }}</div>
                </div>

                <div class="kpi-card">
                    <div class="kpi-label">Top Location</div>
                    <div class="kpi-value" style="font-size: 18px; word-wrap: break-word;">{{ kpis.top_area }}</div>
                    <div class="kpi-subtitle">{{ "{:,}".format(kpis.top_area_count) }} requests</div>
                </div>
            </div>

            <div class="charts-grid">
                <div class="chart-card wide">
                    <div class="chart-title">Top 20 Problem Areas</div>
                    <div id="top-chart" class="chart-container"></div>
                </div>

                <div class="chart-card">
                    <div class="chart-title">Request Types in Top Areas</div>
                    <div id="types-chart" class="chart-container"></div>
                </div>

                <div class="chart-card">
                    <div class="chart-title">Bottom Areas (≥5 requests)</div>
                    <div id="bottom-chart" class="chart-container"></div>
                </div>
            </div>

            <div class="table-section">
                <div class="table-title">Top 20 Areas by Request Volume</div>
                <table>
                    <thead>
                        <tr>
                            <th>Rank</th>
                            <th>Location</th>
                            <th>Request Count</th>
                            <th>% of Total</th>
                        </tr>
                    </thead>
                    <tbody>
                        {%- for area in top_areas_with_rank %}
                        <tr>
                            <td><span class="rank">#{{ area.rank }}</span></td>
                            <td>{{ area.address }}</td>
                            <td>{{ "{:,}".format(area.count) }}</td>
                            <td><span class="pct-badge">{{ "{:.1f}".format(area.pct) }}%</span></td>
                        </tr>
                        {%- endfor %}
                    </tbody>
                </table>
            </div>
        </div>

        <script>
            function renderCharts() {
                const charts = {{ charts | tojson }};

                Plotly.newPlot('top-chart', JSON.parse(charts.top).data, JSON.parse(charts.top).layout, {{ plot_config | tojson }});
                Plotly.newPlot('types-chart', JSON.parse(charts.types).data, JSON.parse(charts.types).layout, {{ plot_config | tojson }});
                Plotly.newPlot('bottom-chart', JSON.parse(charts.bottom).data, JSON.parse(charts.bottom).layout, {{ plot_config | tojson }});
            }

            function changeSource() {
                const source = document.getElementById('source-filter').value;
                const url = source === 'ALL' ? '/' : `/?source=${source}`;
                window.location.href = url;
            }

            renderCharts();
        </script>
    </body>
    </html>
    """

    return render_template_string(
        html,
        charts=data["charts"],
        kpis=data["kpis"],
        source_options=data["source_options"],
        current_source=data["current_source"],
        top_areas_with_rank=top_areas_with_rank,
        plot_config=PLOT_CONFIG,
    )

if __name__ == "__main__":
    app.run(debug=False, host="0.0.0.0", port=8083)
