"""
Executive Summary Dashboard - High-level KPIs and trends across all data sources.

Features:
- Combined view of all data sources (MPD Public Safety + Traffic Citations)
- Key metrics: Total requests, % closed, top categories
- Trend line showing volume over time
- Source selector to focus on one dataset
"""

from flask import Flask, render_template_string, request
import os
import psycopg2
import pandas as pd
import plotly.graph_objects as go
from datetime import datetime, timedelta
from collections import defaultdict

app = Flask(__name__)

# -------- Config --------
DB_NAME = os.getenv("DB_NAME", "memphis_civic_pulse")
DB_USER = os.getenv("DB_USER", "golamhisham")
DB_PASSWORD = os.getenv("DB_PASSWORD", "postgres")
DB_HOST = os.getenv("DB_HOST", "localhost")
DB_PORT = int(os.getenv("DB_PORT", "5432"))

STATUS_ORDER = ["OPEN", "IN_PROGRESS", "CLOSED"]
STATUS_COLORS = {
    "OPEN": "#FF5A5F",
    "IN_PROGRESS": "#FFB020",
    "CLOSED": "#2ECC71",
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

def pct(part, whole) -> float:
    return (100.0 * float(part) / float(whole)) if whole else 0.0

def build_where(source_filter: str | None):
    where = "WHERE source_system IS NOT NULL"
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
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1),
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

def bullet_percent_gauge(value, total, color, title):
    """Create a horizontal bullet gauge showing percentage"""
    percent = (100 * value / total) if total else 0

    fig = go.Figure(
        go.Indicator(
            mode="number+gauge",
            value=percent,
            number=dict(
                suffix="%",
                font=dict(size=44, color="#101828"),
                valueformat=".1f",
            ),
            title=dict(
                text=f"{title}<br><span style='font-size:12px;color:#667085'>{value:,} of {total:,}</span>",
                align="left",
                font=dict(size=14, color="#101828"),
            ),
            gauge=dict(
                shape="bullet",
                axis=dict(range=[0, 100], ticks="", showticklabels=False),
                bar=dict(color=color, thickness=0.35),
                bgcolor="rgba(16,24,40,0.07)",
                borderwidth=0,
            ),
            domain=dict(x=[0.05, 0.95], y=[0.25, 0.85]),
        )
    )

    fig.update_layout(
        height=220,
        margin=dict(l=18, r=18, t=20, b=10),
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        font=dict(family="Inter, system-ui, -apple-system, Segoe UI, Roboto, Arial, sans-serif"),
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

        # --- Overall Stats ---
        total_query = f"SELECT COUNT(*) as total FROM public.requests_raw {where}"
        total_df = pd.read_sql(total_query, conn, params=params)
        total = total_df["total"].iloc[0] if not total_df.empty else 0

        closed_query = f"SELECT COUNT(*) as closed FROM public.requests_raw {where} AND status = 'CLOSED'"
        closed_df = pd.read_sql(closed_query, conn, params=params)
        closed = closed_df["closed"].iloc[0] if not closed_df.empty else 0

        # --- Status breakdown ---
        status_query = f"""
            SELECT status, COUNT(*) as count
            FROM public.requests_raw
            {where}
            GROUP BY status
            ORDER BY status
        """
        status_df = pd.read_sql(status_query, conn, params=params)

        # --- Top request types ---
        types_query = f"""
            SELECT request_type, COUNT(*) as count
            FROM public.requests_raw
            {where}
            GROUP BY request_type
            ORDER BY count DESC
            LIMIT 10
        """
        types_df = pd.read_sql(types_query, conn, params=params)

        # --- Trend: Last 90 days by week ---
        trend_query = f"""
            SELECT
                DATE_TRUNC('week', submission_date)::DATE as week,
                COUNT(*) as count
            FROM public.requests_raw
            {where}
            AND submission_date >= NOW() - INTERVAL '90 days'
            GROUP BY DATE_TRUNC('week', submission_date)
            ORDER BY week
        """
        trend_df = pd.read_sql(trend_query, conn, params=params)

        # --- Category by source (if not filtered) ---

        # -------- Charts --------
        charts = {}

        # Chart 1: Status distribution (donut)
        if not status_df.empty:
            colors = [STATUS_COLORS.get(s, "#999") for s in status_df["status"]]
            fig_status = go.Figure(
                go.Pie(
                    labels=status_df["status"],
                    values=status_df["count"],
                    hole=0.4,
                    marker=dict(colors=colors),
                    textposition="inside",
                    textinfo="label+percent",
                )
            )
            fig_status = style_fig(fig_status, height=340)
            charts["status"] = fig_status.to_json()
        else:
            charts["status"] = empty_fig("No data").to_json()

        # Chart 2: Top 10 request types (bar)
        if not types_df.empty:
            fig_types = go.Figure(
                go.Bar(
                    y=types_df["request_type"],
                    x=types_df["count"],
                    orientation="h",
                    marker=dict(color="#4F46E5"),
                )
            )
            fig_types.update_xaxes(title_text="Count")
            fig_types.update_yaxes(autorange="reversed")
            fig_types = style_fig(fig_types, height=400, margin=dict(l=200, r=10, t=10, b=10))
            charts["types"] = fig_types.to_json()
        else:
            charts["types"] = empty_fig("No data").to_json()

        # Chart 3: Trend (last 90 days)
        if not trend_df.empty:
            fig_trend = go.Figure(
                go.Scatter(
                    x=trend_df["week"],
                    y=trend_df["count"],
                    mode="lines+markers",
                    line=dict(color="#4F46E5", width=3),
                    fill="tozeroy",
                    fillcolor="rgba(79, 70, 229, 0.1)",
                )
            )
            fig_trend.update_xaxes(title_text="Week")
            fig_trend.update_yaxes(title_text="Count")
            fig_trend = style_fig(fig_trend, height=340)
            charts["trend"] = fig_trend.to_json()
        else:
            charts["trend"] = empty_fig("No data").to_json()


        # -------- KPI Cards --------
        kpis = {
            "total": total,
            "closed_pct": pct(closed, total),
            "closed_count": closed,
            "top_type": types_df["request_type"].iloc[0] if not types_df.empty else "N/A",
            "top_type_count": types_df["count"].iloc[0] if not types_df.empty else 0,
            "avg_resolution_days": 0,  # Placeholder - would need resolution_date analysis
        }

        return {
            "charts": charts,
            "kpis": kpis,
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
        <title>Executive Summary - Memphis Civic Pulse</title>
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
                min-height: 300px;
            }

            .wide {
                grid-column: 1 / -1;
            }
        </style>
    </head>
    <body>
        <div class="container">
            <div class="header">
                <h1>Executive Summary</h1>
                <p class="subtitle">Overview of all civic service requests</p>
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
                    <div class="kpi-label">Total Requests</div>
                    <div class="kpi-value">{{ "{:,}".format(kpis.total) }}</div>
                    <div class="kpi-subtitle">All time</div>
                </div>

                <div class="kpi-card">
                    <div class="kpi-label">Closed Rate</div>
                    <div class="kpi-value">{{ "{:.1f}".format(kpis.closed_pct) }}%</div>
                    <div class="kpi-subtitle">{{ "{:,}".format(kpis.closed_count) }} closed</div>
                </div>

                <div class="kpi-card">
                    <div class="kpi-label">Top Category</div>
                    <div class="kpi-value" style="font-size: 20px;">{{ kpis.top_type }}</div>
                    <div class="kpi-subtitle">{{ "{:,}".format(kpis.top_type_count) }} requests</div>
                </div>
            </div>

            <div class="charts-grid">
                <div class="chart-card">
                    <div class="chart-title">Request Status Distribution</div>
                    <div id="status-chart" class="chart-container"></div>
                </div>

                <div class="chart-card">
                    <div class="chart-title">Top 10 Request Types</div>
                    <div id="types-chart" class="chart-container"></div>
                </div>

                <div class="chart-card wide">
                    <div class="chart-title">Trend - Last 90 Days</div>
                    <div id="trend-chart" class="chart-container"></div>
                </div>

            </div>
        </div>

        <script>
            function renderCharts() {
                const charts = {{ charts | tojson }};

                Plotly.newPlot('status-chart', JSON.parse(charts.status).data, JSON.parse(charts.status).layout, {{ plot_config | tojson }});
                Plotly.newPlot('types-chart', JSON.parse(charts.types).data, JSON.parse(charts.types).layout, {{ plot_config | tojson }});
                Plotly.newPlot('trend-chart', JSON.parse(charts.trend).data, JSON.parse(charts.trend).layout, {{ plot_config | tojson }});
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
        plot_config=PLOT_CONFIG,
    )

if __name__ == "__main__":
    app.run(debug=False, host="0.0.0.0", port=8082)
