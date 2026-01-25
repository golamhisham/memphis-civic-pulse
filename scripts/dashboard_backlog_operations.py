"""
Backlog/Operations Dashboard - Aging analysis and operational metrics.

Features:
- Open requests count and aging trends
- Breakdown by category (request_type) and area (address)
- Age bucket distribution (0-7d, 8-30d, 31-90d, 91+d)
- Critical items requiring attention (91+ days old)
"""

from flask import Flask, render_template_string, request
import os
import psycopg2
import pandas as pd
import plotly.graph_objects as go
from datetime import datetime, timedelta

app = Flask(__name__)

# -------- Config --------
DB_NAME = os.getenv("DB_NAME", "memphis_civic_pulse")
DB_USER = os.getenv("DB_USER", "golamhisham")
DB_PASSWORD = os.getenv("DB_PASSWORD", "postgres")
DB_HOST = os.getenv("DB_HOST", "localhost")
DB_PORT = int(os.getenv("DB_PORT", "5432"))

AGE_BUCKET_COLORS = {
    "0-7 days (New)": "#10B981",
    "8-30 days (Recent)": "#F59E0B",
    "31-90 days (Aging)": "#EF4444",
    "91+ days (Critical)": "#7F1D1D",
}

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

def build_where(source_filter: str | None):
    """Build WHERE clause for open/in-progress items"""
    where = "WHERE status IN ('OPEN', 'IN_PROGRESS')"
    params = []

    if source_filter and source_filter != "ALL":
        where += " AND source_system = %s"
        params.append(source_filter)

    return where, params

def style_fig(fig: go.Figure, height: int = 360, margin: dict | None = None):
    """Apply consistent styling to figures"""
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
    """Create empty figure with message"""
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
    """Create all charts and KPIs for the dashboard"""
    conn = get_db_connection()
    try:
        where, params = build_where(source_filter)

        # --- Get source options ---
        sources_df = pd.read_sql(
            "SELECT DISTINCT source_system FROM public.requests_raw ORDER BY source_system;",
            conn
        )
        source_options = sources_df["source_system"].tolist() if not sources_df.empty else []

        # --- KPI: Total open requests ---
        total_query = f"SELECT COUNT(*) as total FROM public.requests_raw {where}"
        total_df = pd.read_sql(total_query, conn, params=params)
        total = total_df["total"].iloc[0] if not total_df.empty else 0

        # --- KPI: Average age ---
        avg_age_query = f"""
            SELECT AVG(CURRENT_DATE - submission_date::DATE) as avg_age
            FROM public.requests_raw
            {where}
        """
        avg_age_df = pd.read_sql(avg_age_query, conn, params=params)
        avg_age = int(avg_age_df["avg_age"].iloc[0]) if not avg_age_df.empty and avg_age_df["avg_age"].iloc[0] else 0

        # --- KPI: Oldest request ---
        oldest_query = f"""
            SELECT MAX(CURRENT_DATE - submission_date::DATE) as max_age
            FROM public.requests_raw
            {where}
        """
        oldest_df = pd.read_sql(oldest_query, conn, params=params)
        oldest = int(oldest_df["max_age"].iloc[0]) if not oldest_df.empty and oldest_df["max_age"].iloc[0] else 0

        # --- KPI: Critical backlog (91+ days) ---
        critical_query = f"""
            SELECT COUNT(*) as critical
            FROM public.requests_raw
            {where}
            AND (CURRENT_DATE - submission_date::DATE) >= 91
        """
        critical_df = pd.read_sql(critical_query, conn, params=params)
        critical = critical_df["critical"].iloc[0] if not critical_df.empty else 0

        # --- Chart 1: Aging trend ---
        trend_query = f"""
            SELECT
                DATE_TRUNC('week', submission_date)::DATE as week,
                COUNT(*) as count
            FROM public.requests_raw
            {where}
            GROUP BY DATE_TRUNC('week', submission_date)
            ORDER BY week
        """
        trend_df = pd.read_sql(trend_query, conn, params=params)

        # --- Chart 2: Age distribution ---
        age_dist_query = f"""
            SELECT
                CASE
                    WHEN CURRENT_DATE - submission_date::DATE <= 7 THEN '0-7 days (New)'
                    WHEN CURRENT_DATE - submission_date::DATE <= 30 THEN '8-30 days (Recent)'
                    WHEN CURRENT_DATE - submission_date::DATE <= 90 THEN '31-90 days (Aging)'
                    ELSE '91+ days (Critical)'
                END as age_bucket,
                COUNT(*) as count,
                CASE
                    WHEN CURRENT_DATE - submission_date::DATE <= 7 THEN 1
                    WHEN CURRENT_DATE - submission_date::DATE <= 30 THEN 2
                    WHEN CURRENT_DATE - submission_date::DATE <= 90 THEN 3
                    ELSE 4
                END as sort_order
            FROM public.requests_raw
            {where}
            GROUP BY age_bucket, sort_order
            ORDER BY sort_order
        """
        age_dist_df = pd.read_sql(age_dist_query, conn, params=params)
        age_dist_df = age_dist_df.drop('sort_order', axis=1)

        # --- Chart 3: Breakdown by request type ---
        types_query = f"""
            SELECT
                request_type,
                COUNT(*) as count,
                ROUND(AVG(CURRENT_DATE - submission_date::DATE)::NUMERIC, 1) as avg_age_days
            FROM public.requests_raw
            {where}
            GROUP BY request_type
            ORDER BY count DESC
            LIMIT 10
        """
        types_df = pd.read_sql(types_query, conn, params=params)

        # --- Chart 4: Breakdown by area ---
        areas_query = f"""
            SELECT
                address,
                COUNT(*) as count,
                ROUND(AVG(CURRENT_DATE - submission_date::DATE)::NUMERIC, 1) as avg_age_days
            FROM public.requests_raw
            {where}
            AND address IS NOT NULL AND address != ''
            GROUP BY address
            ORDER BY count DESC
            LIMIT 10
        """
        areas_df = pd.read_sql(areas_query, conn, params=params)

        # --- Chart 5: Critical items table ---
        critical_items_query = f"""
            SELECT
                request_id,
                request_type,
                address,
                submission_date,
                CURRENT_DATE - submission_date::DATE as age_days,
                status
            FROM public.requests_raw
            {where}
            AND (CURRENT_DATE - submission_date::DATE) >= 91
            ORDER BY age_days DESC
            LIMIT 20
        """
        critical_items_df = pd.read_sql(critical_items_query, conn, params=params)

        # -------- Charts --------
        charts = {}

        # Chart 1: Aging trend
        if not trend_df.empty:
            fig_trend = go.Figure(
                go.Scatter(
                    x=trend_df["week"],
                    y=trend_df["count"],
                    mode="lines+markers",
                    line=dict(color="#FF5A5F", width=3),
                    fill="tozeroy",
                    fillcolor="rgba(255, 90, 95, 0.1)",
                )
            )
            fig_trend.update_xaxes(title_text="Week")
            fig_trend.update_yaxes(title_text="Count")
            fig_trend = style_fig(fig_trend, height=340)
            charts["trend"] = fig_trend.to_json()
        else:
            charts["trend"] = empty_fig("No data").to_json()

        # Chart 2: Age distribution
        if not age_dist_df.empty:
            colors = [AGE_BUCKET_COLORS.get(bucket, "#999") for bucket in age_dist_df["age_bucket"]]
            fig_age = go.Figure(
                go.Bar(
                    y=age_dist_df["age_bucket"],
                    x=age_dist_df["count"],
                    orientation="h",
                    marker=dict(color=colors),
                    text=age_dist_df["count"],
                    textposition="outside",
                )
            )
            fig_age.update_xaxes(title_text="Count")
            fig_age.update_yaxes(autorange="reversed")
            fig_age = style_fig(fig_age, height=340, margin=dict(l=180, r=10, t=10, b=10))
            charts["age_dist"] = fig_age.to_json()
        else:
            charts["age_dist"] = empty_fig("No data").to_json()

        # Chart 3: Breakdown by request type
        if not types_df.empty:
            fig_types = go.Figure()
            fig_types.add_trace(go.Bar(
                y=types_df["request_type"],
                x=types_df["count"],
                orientation="h",
                marker=dict(color="#4F46E5"),
                name="Count",
            ))
            fig_types.update_xaxes(title_text="Count")
            fig_types.update_yaxes(autorange="reversed")
            fig_types = style_fig(fig_types, height=400, margin=dict(l=200, r=10, t=10, b=10))
            charts["types"] = fig_types.to_json()
        else:
            charts["types"] = empty_fig("No data").to_json()

        # Chart 4: Breakdown by area
        if not areas_df.empty:
            fig_areas = go.Figure(
                go.Bar(
                    y=areas_df["address"],
                    x=areas_df["count"],
                    orientation="h",
                    marker=dict(color="#EF4444"),
                    text=areas_df["count"],
                    textposition="outside",
                )
            )
            fig_areas.update_xaxes(title_text="Count")
            fig_areas.update_yaxes(autorange="reversed")
            fig_areas = style_fig(fig_areas, height=400, margin=dict(l=250, r=10, t=10, b=10))
            charts["areas"] = fig_areas.to_json()
        else:
            charts["areas"] = empty_fig("No data").to_json()

        # -------- KPI Cards --------
        kpis = {
            "total": total,
            "avg_age": avg_age,
            "oldest": oldest,
            "critical": critical,
        }

        return {
            "charts": charts,
            "kpis": kpis,
            "critical_items": critical_items_df.to_dict("records") if not critical_items_df.empty else [],
            "source_options": source_options,
            "current_source": source_filter or "ALL",
        }

    finally:
        conn.close()

@app.route("/")
def index():
    source_filter = request.args.get("source", "ALL")
    data = create_all_charts(source_filter)

    html = """
    <!DOCTYPE html>
    <html lang="en">
    <head>
        <meta charset="UTF-8">
        <meta name="viewport" content="width=device-width, initial-scale=1.0">
        <title>Backlog/Operations - Memphis Civic Pulse</title>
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
                grid-template-columns: repeat(auto-fit, minmax(240px, 1fr));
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
                font-size: 36px;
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
                grid-template-columns: repeat(auto-fit, minmax(400px, 1fr));
                gap: 20px;
                margin-bottom: 32px;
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
                min-height: 300px;
            }

            .wide {
                grid-column: 1 / -1;
            }

            .table-card {
                background: white;
                border: 1px solid #e5e7eb;
                border-radius: 8px;
                padding: 20px;
                box-shadow: 0 1px 2px rgba(0,0,0,0.05);
                grid-column: 1 / -1;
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
                color: #101828;
                border-bottom: 1px solid #e5e7eb;
            }

            td {
                padding: 12px;
                border-bottom: 1px solid #e5e7eb;
            }

            tr:hover {
                background: #f9fafb;
            }

            .age-critical {
                background: #fef2f2;
                color: #7f1d1d;
                font-weight: 600;
            }

            .age-aging {
                background: #fef3c7;
                color: #92400e;
            }

            .age-recent {
                background: #fef3c7;
                color: #92400e;
            }
        </style>
    </head>
    <body>
        <div class="container">
            <div class="header">
                <h1>Backlog/Operations</h1>
                <p class="subtitle">Aging analysis and operational metrics for open requests</p>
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
                    <div class="kpi-label">Total Open Requests</div>
                    <div class="kpi-value">{{ "{:,}".format(kpis.total) }}</div>
                    <div class="kpi-subtitle">OPEN + IN_PROGRESS</div>
                </div>

                <div class="kpi-card">
                    <div class="kpi-label">Average Age</div>
                    <div class="kpi-value">{{ kpis.avg_age }}</div>
                    <div class="kpi-subtitle">days</div>
                </div>

                <div class="kpi-card">
                    <div class="kpi-label">Oldest Request</div>
                    <div class="kpi-value">{{ kpis.oldest }}</div>
                    <div class="kpi-subtitle">days old</div>
                </div>

                <div class="kpi-card">
                    <div class="kpi-label">Critical Backlog</div>
                    <div class="kpi-value" style="color: #7f1d1d;">{{ kpis.critical }}</div>
                    <div class="kpi-subtitle">91+ days old</div>
                </div>
            </div>

            <div class="charts-grid">
                <div class="chart-card wide">
                    <div class="chart-title">Aging Trend Over Time</div>
                    <div id="trend-chart" class="chart-container"></div>
                </div>

                <div class="chart-card">
                    <div class="chart-title">Age Distribution</div>
                    <div id="age-dist-chart" class="chart-container"></div>
                </div>

                <div class="chart-card">
                    <div class="chart-title">Top 10 Request Types</div>
                    <div id="types-chart" class="chart-container"></div>
                </div>

                <div class="chart-card">
                    <div class="chart-title">Top 10 Areas</div>
                    <div id="areas-chart" class="chart-container"></div>
                </div>
            </div>

            {% if critical_items %}
            <div class="table-card">
                <div class="table-title">Critical Items (91+ days old)</div>
                <table>
                    <thead>
                        <tr>
                            <th>Request ID</th>
                            <th>Type</th>
                            <th>Area</th>
                            <th>Submitted</th>
                            <th>Age (days)</th>
                            <th>Status</th>
                        </tr>
                    </thead>
                    <tbody>
                        {%- for item in critical_items %}
                        <tr>
                            <td>{{ item.request_id }}</td>
                            <td>{{ item.request_type }}</td>
                            <td>{{ item.address or 'N/A' }}</td>
                            <td>{{ item.submission_date.strftime('%Y-%m-%d') if item.submission_date else 'N/A' }}</td>
                            <td class="age-critical">{{ item.age_days }}</td>
                            <td>{{ item.status }}</td>
                        </tr>
                        {%- endfor %}
                    </tbody>
                </table>
            </div>
            {% endif %}
        </div>

        <script>
            function renderCharts() {
                const charts = {{ charts | tojson }};

                Plotly.newPlot('trend-chart', JSON.parse(charts.trend).data, JSON.parse(charts.trend).layout, {{ plot_config | tojson }});
                Plotly.newPlot('age-dist-chart', JSON.parse(charts.age_dist).data, JSON.parse(charts.age_dist).layout, {{ plot_config | tojson }});
                Plotly.newPlot('types-chart', JSON.parse(charts.types).data, JSON.parse(charts.types).layout, {{ plot_config | tojson }});
                Plotly.newPlot('areas-chart', JSON.parse(charts.areas).data, JSON.parse(charts.areas).layout, {{ plot_config | tojson }});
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
        critical_items=data["critical_items"],
        source_options=data["source_options"],
        current_source=data["current_source"],
        plot_config=PLOT_CONFIG,
    )

if __name__ == "__main__":
    app.run(debug=False, host="0.0.0.0", port=8084)
