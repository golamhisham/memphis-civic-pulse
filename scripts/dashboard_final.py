"""
Professional interactive dashboard - Modern + interactive + production-ish.

Upgrades:
- Modern UI (cards, spacing, typography)
- Filters (Status + Type)
- Click-to-filter interactions (from charts)
- Fullscreen chart modal
- Export filtered CSV
- Proper DB connection closing + safer edge-case handling
"""

from flask import Flask, render_template_string, request, Response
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

SOURCE_SYSTEM = "mpd_public_safety"

STATUS_ORDER = ["OPEN", "IN_PROGRESS", "CLOSED"]
STATUS_COLORS = {
    "OPEN": "#FF5A5F",
    "IN_PROGRESS": "#FFB020",
    "CLOSED": "#2ECC71",
}
DEFAULT_COLOR = "#9AA0A6"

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

def build_where(status_filter: str | None, type_filter: str | None):
    where = "WHERE source_system = %s"
    params = [SOURCE_SYSTEM]

    if status_filter and status_filter != "ALL":
        where += " AND status = %s"
        params.append(status_filter)

    if type_filter and type_filter != "ALL":
        where += " AND request_type = %s"
        params.append(type_filter)

    return where, params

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

def create_all_charts(status_filter: str | None, type_filter: str | None):
    conn = get_db_connection()
    try:
        # --- Filter option lists (unfiltered) ---
        df_status_opts = pd.read_sql(
            """
            SELECT DISTINCT status
            FROM public.requests_raw
            WHERE source_system = %s AND status IS NOT NULL
            ORDER BY status
            """,
            conn,
            params=[SOURCE_SYSTEM],
        )
        status_options = df_status_opts["status"].tolist()

        df_type_opts = pd.read_sql(
            """
            SELECT request_type, COUNT(*) AS count
            FROM public.requests_raw
            WHERE source_system = %s AND request_type IS NOT NULL
            GROUP BY request_type
            ORDER BY count DESC
            LIMIT 50
            """,
            conn,
            params=[SOURCE_SYSTEM],
        )
        type_options = df_type_opts["request_type"].tolist()

        # --- Stats (unfiltered baseline) ---
        stats_all = pd.read_sql(
            """
            SELECT
                COUNT(*) as total,
                SUM(CASE WHEN status = 'OPEN' THEN 1 ELSE 0 END) as open,
                SUM(CASE WHEN status = 'CLOSED' THEN 1 ELSE 0 END) as closed,
                SUM(CASE WHEN status = 'IN_PROGRESS' THEN 1 ELSE 0 END) as in_progress
            FROM public.requests_raw
            WHERE source_system = %s
            """,
            conn,
            params=[SOURCE_SYSTEM],
        ).iloc[0]

        # --- Stats (filtered) ---
        where, params = build_where(status_filter, type_filter)
        stats_filtered = pd.read_sql(
            f"""
            SELECT
                COUNT(*) as total,
                SUM(CASE WHEN status = 'OPEN' THEN 1 ELSE 0 END) as open,
                SUM(CASE WHEN status = 'CLOSED' THEN 1 ELSE 0 END) as closed,
                SUM(CASE WHEN status = 'IN_PROGRESS' THEN 1 ELSE 0 END) as in_progress
            FROM public.requests_raw
            {where}
            """,
            conn,
            params=params,
        ).iloc[0]

        # --- DataFrames (filtered) ---
        df_status = pd.read_sql(
            f"""
            SELECT status, COUNT(*) as count
            FROM public.requests_raw
            {where}
            GROUP BY status
            """,
            conn,
            params=params,
        )

        df_types = pd.read_sql(
            f"""
            SELECT request_type, COUNT(*) as count
            FROM public.requests_raw
            {where}
            GROUP BY request_type
            ORDER BY count DESC
            LIMIT 10
            """,
            conn,
            params=params,
        )

        df_locations = pd.read_sql(
            f"""
            SELECT address, COUNT(*) as count
            FROM public.requests_raw
            {where} AND address IS NOT NULL
            GROUP BY address
            ORDER BY count DESC
            LIMIT 8
            """,
            conn,
            params=params,
        )

        df_geo = pd.read_sql(
            f"""
            SELECT latitude, longitude, request_type, status, address
            FROM public.requests_raw
            {where}
            AND latitude IS NOT NULL AND longitude IS NOT NULL
            LIMIT 800
            """,
            conn,
            params=params,
        )

        df_type_status = pd.read_sql(
            f"""
            SELECT request_type, status, COUNT(*) as count
            FROM public.requests_raw
            {where}
            GROUP BY request_type, status
            ORDER BY count DESC
            """,
            conn,
            params=params,
        )

        # Normalize status ordering if statuses exist
        if not df_status.empty:
            df_status["status"] = df_status["status"].astype(str)
            df_status["count"] = df_status["count"].fillna(0).astype(int)

        # -------- Chart 1: Status Donut --------
        if df_status.empty:
            fig1 = empty_fig("No incidents match the current filters.", height=360)
        else:
            # Order statuses nicely
            df_status["order"] = df_status["status"].apply(
                lambda s: STATUS_ORDER.index(s) if s in STATUS_ORDER else 999
            )
            df_status = df_status.sort_values(["order", "status"])

            fig1 = go.Figure(
                data=[
                    go.Pie(
                        labels=df_status["status"],
                        values=df_status["count"],
                        hole=0.55,
                        marker=dict(colors=[STATUS_COLORS.get(s, DEFAULT_COLOR) for s in df_status["status"]]),
                        textinfo="percent",
                        textposition="inside",
                        hovertemplate="<b>%{label}</b><br>Count: %{value}<extra></extra>",
                    )
                ]
            )
            fig1 = style_fig(fig1, height=360)
            fig1.update_layout(showlegend=True)

        # -------- Chart 2: Top Types (Bar) --------
        if df_types.empty:
            fig2 = empty_fig("No incident types available for these filters.", height=360)
        else:
            fig2 = go.Figure(
                data=[
                    go.Bar(
                        y=df_types["request_type"],
                        x=df_types["count"],
                        orientation="h",
                        marker=dict(color=df_types["count"], colorscale="Blues"),
                        hovertemplate="<b>%{y}</b><br>%{x}<extra></extra>",
                    )
                ]
            )
            fig2 = style_fig(fig2, height=360, margin=dict(l=170, r=10, t=10, b=10))
            fig2.update_layout(
                xaxis_title="Count",
                yaxis=dict(autorange="reversed"),
            )

        # -------- Chart 3: Top Neighborhoods (Bar) --------
        if df_locations.empty:
            fig3 = empty_fig("No locations available (missing addresses for this filter).", height=360)
        else:
            fig3 = go.Figure(
                data=[
                    go.Bar(
                        y=df_locations["address"],
                        x=df_locations["count"],
                        orientation="h",
                        marker=dict(color=df_locations["count"], colorscale="Reds"),
                        hovertemplate="<b>%{y}</b><br>%{x}<extra></extra>",
                    )
                ]
            )
            fig3 = style_fig(fig3, height=360, margin=dict(l=170, r=10, t=10, b=10))
            fig3.update_layout(
                xaxis_title="Count",
                yaxis=dict(autorange="reversed"),
            )

        # -------- Chart 4: Type by Status (Stacked) --------
        if df_type_status.empty:
            fig4 = empty_fig("No type-by-status breakdown available for these filters.", height=360)
        else:
            pivot_df = (
                df_type_status.pivot_table(
                    values="count",
                    index="request_type",
                    columns="status",
                    fill_value=0,
                )
                .head(6)
            )

            fig4 = go.Figure()
            for st in STATUS_ORDER:
                if st in pivot_df.columns:
                    fig4.add_trace(
                        go.Bar(
                            y=pivot_df.index,
                            x=pivot_df[st],
                            name=st,
                            marker=dict(color=STATUS_COLORS.get(st, DEFAULT_COLOR)),
                            hovertemplate=f"<b>%{{y}}</b><br>{st}: %{{x}}<extra></extra>",
                        )
                    )
            fig4 = style_fig(fig4, height=360, margin=dict(l=170, r=10, t=10, b=10))
            fig4.update_layout(
                barmode="stack",
                xaxis_title="Count",
                yaxis=dict(autorange="reversed"),
            )

        # -------- Chart 5: Status Bars --------
        if df_status.empty:
            fig5 = empty_fig("No status comparison available for these filters.", height=360)
        else:
            fig5 = go.Figure(
                data=[
                    go.Bar(
                        x=df_status["status"],
                        y=df_status["count"],
                        marker=dict(color=[STATUS_COLORS.get(s, DEFAULT_COLOR) for s in df_status["status"]]),
                        hovertemplate="<b>%{x}</b><br>%{y}<extra></extra>",
                    )
                ]
            )
            fig5 = style_fig(fig5, height=360)
            fig5.update_layout(yaxis_title="Count")

        # -------- Chart 6: Top 5 Types Donut --------
        if df_types.empty:
            fig6 = empty_fig("No distribution available for these filters.", height=360)
        else:
            top5 = df_types.head(5)
            fig6 = go.Figure(
                data=[
                    go.Pie(
                        labels=top5["request_type"],
                        values=top5["count"],
                        hole=0.5,
                        textinfo="label+percent",
                        textposition="inside",
                        hovertemplate="<b>%{label}</b><br>%{value}<extra></extra>",
                    )
                ]
            )
            fig6 = style_fig(fig6, height=360)
            fig6.update_layout(showlegend=False)

        # -------- Chart 7: Geographic Map --------
        if df_geo.empty:
            fig7 = empty_fig("No geo points available (missing latitude/longitude for this filter).", height=460)
        else:
            fig7 = go.Figure()
            for st in STATUS_ORDER:
                st_df = df_geo[df_geo["status"] == st]
                if st_df.empty:
                    continue
                fig7.add_trace(
                    go.Scattergeo(
                        lon=st_df["longitude"],
                        lat=st_df["latitude"],
                        mode="markers",
                        name=st,
                        marker=dict(
                            size=7,
                            color=STATUS_COLORS.get(st, DEFAULT_COLOR),
                            opacity=0.6,
                            line=dict(width=0.5, color="white"),
                        ),
                        text=st_df.apply(
                            lambda x: f"<b>{x['request_type']}</b><br>{x['status']}<br>{x['address']}",
                            axis=1,
                        ),
                        hovertemplate="%{text}<extra></extra>",
                    )
                )
            fig7 = style_fig(fig7, height=460)
            fig7.update_layout(
                geo=dict(
                    scope="usa",
                    center=dict(lat=35.15, lon=-90.20),
                    lataxis=dict(range=[34.5, 35.8]),
                    lonaxis=dict(range=[-91.0, -89.4]),
                    showland=True,
                    landcolor="#F2F3F5",
                    showocean=True,
                    oceancolor="#EFF6FF",
                ),
                showlegend=True,
            )

        # -------- Chart 8: Open Gauge --------
        total_f = int(stats_filtered["total"] or 0)
        open_f = int(stats_filtered["open"] or 0)
        closed_f = int(stats_filtered["closed"] or 0)

        fig8 = bullet_percent_gauge(open_f, total_f, STATUS_COLORS["OPEN"], "OPEN CASES")

        # -------- Chart 9: Closed Gauge --------
        fig9 = bullet_percent_gauge(closed_f, total_f, STATUS_COLORS["CLOSED"], "CLOSED CASES")

        charts = {
            "fig1": fig1.to_html(div_id="fig1", include_plotlyjs=False, full_html=False, config=PLOT_CONFIG),
            "fig2": fig2.to_html(div_id="fig2", include_plotlyjs=False, full_html=False, config=PLOT_CONFIG),
            "fig3": fig3.to_html(div_id="fig3", include_plotlyjs=False, full_html=False, config=PLOT_CONFIG),
            "fig4": fig4.to_html(div_id="fig4", include_plotlyjs=False, full_html=False, config=PLOT_CONFIG),
            "fig5": fig5.to_html(div_id="fig5", include_plotlyjs=False, full_html=False, config=PLOT_CONFIG),
            "fig6": fig6.to_html(div_id="fig6", include_plotlyjs=False, full_html=False, config=PLOT_CONFIG),
            "fig7": fig7.to_html(div_id="fig7", include_plotlyjs=False, full_html=False, config=PLOT_CONFIG),
            "fig8": fig8.to_html(div_id="fig8", include_plotlyjs=False, full_html=False, config=PLOT_CONFIG),
            "fig9": fig9.to_html(div_id="fig9", include_plotlyjs=False, full_html=False, config=PLOT_CONFIG),
        }

        # Precompute percents for template (avoids divide-by-zero inside Jinja)
        filtered_metrics = {
            "total": int(stats_filtered["total"] or 0),
            "open": open_f,
            "closed": closed_f,
            "in_progress": int(stats_filtered["in_progress"] or 0),
            "open_pct": pct(open_f, total_f),
            "closed_pct": pct(closed_f, total_f),
            "in_progress_pct": pct(int(stats_filtered["in_progress"] or 0), total_f),
        }

        all_metrics = {
            "total": int(stats_all["total"] or 0),
            "open": int(stats_all["open"] or 0),
            "closed": int(stats_all["closed"] or 0),
            "in_progress": int(stats_all["in_progress"] or 0),
        }

        return charts, filtered_metrics, all_metrics, status_options, type_options

    finally:
        conn.close()


# -------- Routes --------
@app.route("/")
def index():
    status_filter = request.args.get("status", "ALL")
    type_filter = request.args.get("type", "ALL")

    charts, stats, stats_all, status_options, type_options = create_all_charts(status_filter, type_filter)

    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    html = """
    <!DOCTYPE html>
    <html lang="en">
    <head>
        <meta charset="UTF-8" />
        <meta name="viewport" content="width=device-width, initial-scale=1.0" />
        <title>MPD Incidents Dashboard</title>

        <link rel="preconnect" href="https://fonts.googleapis.com">
        <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
        <link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&display=swap" rel="stylesheet">

        <script src="https://cdn.plot.ly/plotly-latest.min.js"></script>

        <style>
            :root {
                --bg: #F6F7FB;
                --surface: #FFFFFF;
                --surface-2: #FAFBFD;
                --text: #101828;
                --muted: #667085;
                --border: rgba(16,24,40,0.10);
                --shadow: 0 10px 30px rgba(16,24,40,0.08);
                --shadow-soft: 0 6px 18px rgba(16,24,40,0.06);

                --open: #FF5A5F;
                --closed: #2ECC71;
                --progress: #FFB020;

                --radius: 16px;
            }

            * { box-sizing: border-box; }
            body {
                margin: 0;
                font-family: Inter, system-ui, -apple-system, Segoe UI, Roboto, Arial, sans-serif;
                background: var(--bg);
                color: var(--text);
            }

            .wrap {
                max-width: 1600px;
                margin: 0 auto;
                padding: 20px;
            }

            .topbar {
                position: sticky;
                top: 0;
                z-index: 50;
                background: rgba(246,247,251,0.75);
                backdrop-filter: blur(12px);
                border-bottom: 1px solid var(--border);
            }

            .topbar-inner {
                max-width: 1600px;
                margin: 0 auto;
                padding: 14px 20px;
                display: flex;
                gap: 14px;
                align-items: center;
                justify-content: space-between;
            }

            .brand {
                display: flex;
                flex-direction: column;
                gap: 4px;
                min-width: 240px;
            }
            .brand h1 {
                font-size: 18px;
                margin: 0;
                letter-spacing: -0.02em;
            }
            .brand p {
                margin: 0;
                font-size: 12px;
                color: var(--muted);
            }

            .controls {
                display: flex;
                gap: 10px;
                align-items: center;
                flex-wrap: wrap;
                justify-content: flex-end;
            }

            .pill {
                background: var(--surface);
                border: 1px solid var(--border);
                padding: 8px 10px;
                border-radius: 999px;
                box-shadow: var(--shadow-soft);
                font-size: 12px;
                color: var(--muted);
            }

            form.filters {
                display: flex;
                gap: 10px;
                align-items: center;
                flex-wrap: wrap;
            }

            select {
                appearance: none;
                background: var(--surface);
                border: 1px solid var(--border);
                padding: 10px 12px;
                border-radius: 12px;
                box-shadow: var(--shadow-soft);
                font-size: 13px;
                color: var(--text);
                min-width: 170px;
                outline: none;
            }
            select:focus { border-color: rgba(16,24,40,0.25); }

            .btn {
                border: 1px solid var(--border);
                background: var(--surface);
                color: var(--text);
                padding: 10px 12px;
                border-radius: 12px;
                font-size: 13px;
                font-weight: 600;
                box-shadow: var(--shadow-soft);
                cursor: pointer;
                text-decoration: none;
                display: inline-flex;
                gap: 8px;
                align-items: center;
            }
            .btn:hover { transform: translateY(-1px); }

            .metrics {
                margin-top: 18px;
                display: grid;
                grid-template-columns: repeat(12, 1fr);
                gap: 14px;
            }

            .metric-card {
                grid-column: span 3;
                background: var(--surface);
                border: 1px solid var(--border);
                border-radius: var(--radius);
                box-shadow: var(--shadow);
                padding: 16px 16px 14px 16px;
                position: relative;
                overflow: hidden;
            }

            .metric-card .label {
                font-size: 12px;
                color: var(--muted);
                font-weight: 600;
                display: flex;
                justify-content: space-between;
                align-items: center;
                gap: 10px;
            }

            .metric-card .value {
                margin-top: 10px;
                font-size: 32px;
                font-weight: 700;
                letter-spacing: -0.03em;
            }

            .metric-card .sub {
                margin-top: 6px;
                font-size: 12px;
                color: var(--muted);
            }

            .accent {
                position: absolute;
                inset: 0;
                opacity: 0.09;
                pointer-events: none;
            }
            .accent.open { background: radial-gradient(circle at 20% 10%, var(--open), transparent 55%); }
            .accent.closed { background: radial-gradient(circle at 20% 10%, var(--closed), transparent 55%); }
            .accent.progress { background: radial-gradient(circle at 20% 10%, var(--progress), transparent 55%); }

            .grid {
                margin-top: 14px;
                display: grid;
                grid-template-columns: repeat(12, 1fr);
                gap: 14px;
            }

            .card {
                background: var(--surface);
                border: 1px solid var(--border);
                border-radius: var(--radius);
                box-shadow: var(--shadow);
                overflow: hidden;
                display: flex;
                flex-direction: column;
                min-height: 380px;
            }

            .card-header {
                padding: 14px 14px 10px 14px;
                display: flex;
                align-items: center;
                justify-content: space-between;
                gap: 10px;
                border-bottom: 1px solid var(--border);
                background: linear-gradient(180deg, #fff, var(--surface-2));
            }
            .card-title {
                display: flex;
                flex-direction: column;
                gap: 4px;
            }
            .card-title h3 {
                margin: 0;
                font-size: 14px;
                font-weight: 700;
                letter-spacing: -0.01em;
            }
            .card-title p {
                margin: 0;
                font-size: 12px;
                color: var(--muted);
            }

            .card-actions {
                display: flex;
                align-items: center;
                gap: 8px;
            }

            .icon-btn {
                border: 1px solid var(--border);
                background: var(--surface);
                width: 34px;
                height: 34px;
                border-radius: 10px;
                cursor: pointer;
                box-shadow: var(--shadow-soft);
                font-weight: 700;
                display: grid;
                place-items: center;
            }

            .card-body {
                padding: 10px 10px 14px 10px;
                flex: 1;
            }

            .span-4 { grid-column: span 4; }
            .span-6 { grid-column: span 6; }
            .span-12 { grid-column: span 12; }

            .footer {
                margin: 16px 0 26px 0;
                color: var(--muted);
                font-size: 12px;
                text-align: center;
            }

            /* Plotly tweaks so modebar doesn't feel like it's floating randomly */
            .js-plotly-plot .plotly .modebar {
                top: 6px !important;
                right: 8px !important;
            }

            /* Fullscreen modal */
            .modal {
                position: fixed;
                inset: 0;
                background: rgba(16,24,40,0.55);
                display: none;
                align-items: center;
                justify-content: center;
                z-index: 999;
                padding: 18px;
            }
            .modal.open { display: flex; }
            .modal-panel {
                width: min(1200px, 95vw);
                height: min(760px, 92vh);
                background: var(--surface);
                border-radius: 18px;
                border: 1px solid var(--border);
                box-shadow: 0 30px 80px rgba(0,0,0,0.25);
                overflow: hidden;
                display: flex;
                flex-direction: column;
            }
            .modal-head {
                padding: 12px 14px;
                border-bottom: 1px solid var(--border);
                display: flex;
                justify-content: space-between;
                align-items: center;
                gap: 10px;
                background: linear-gradient(180deg, #fff, var(--surface-2));
            }
            .modal-head strong { font-size: 13px; }
            .modal-body {
                padding: 10px;
                flex: 1;
                overflow: hidden;
            }
            #modalChart {
                width: 100%;
                height: 100%;
            }

            @media (max-width: 1100px) {
                .metric-card { grid-column: span 6; }
                .span-4 { grid-column: span 6; }
                .span-6 { grid-column: span 12; }
            }
            @media (max-width: 640px) {
                .wrap { padding: 14px; }
                .topbar-inner { padding: 12px 14px; }
                select { min-width: 150px; }
                .metric-card { grid-column: span 12; }
                .span-4, .span-6, .span-12 { grid-column: span 12; }
            }
        </style>
    </head>

    <body>
        <div class="topbar">
            <div class="topbar-inner">
                <div class="brand">
                    <h1>🚨 Memphis Police Department — Incident Analytics</h1>
                    <p>Interactive dashboard • click charts to filter • export data</p>
                </div>

                <div class="controls">
                    <div class="pill">Last updated: <strong>{{ timestamp }}</strong></div>

                    <form class="filters" method="GET" id="filtersForm">
                        <select name="status" id="statusSelect" title="Filter by status">
                            <option value="ALL" {% if current_status == "ALL" %}selected{% endif %}>Status: All</option>
                            {% for s in status_options %}
                                <option value="{{ s }}" {% if current_status == s %}selected{% endif %}>Status: {{ s }}</option>
                            {% endfor %}
                        </select>

                        <select name="type" id="typeSelect" title="Filter by type">
                            <option value="ALL" {% if current_type == "ALL" %}selected{% endif %}>Type: All</option>
                            {% for t in type_options %}
                                <option value="{{ t }}" {% if current_type == t %}selected{% endif %}>Type: {{ t }}</option>
                            {% endfor %}
                        </select>

                        <button class="btn" type="submit">Apply</button>
                        <a class="btn" href="/" title="Reset filters">Reset</a>
                        <a class="btn" href="/export.csv?status={{ current_status }}&type={{ current_type }}" title="Export filtered data">
                            Export CSV
                        </a>
                    </form>
                </div>
            </div>
        </div>

        <div class="wrap">
            <div class="metrics">
                <div class="metric-card">
                    <div class="label">
                        <span>Total Incidents (filtered)</span>
                        <span class="pill">All: {{ stats_all.total }}</span>
                    </div>
                    <div class="value">{{ stats.total }}</div>
                    <div class="sub">
                        {% if filtered %}
                            Showing a filtered view of the dataset.
                        {% else %}
                            Showing the full dataset.
                        {% endif %}
                    </div>
                </div>

                <div class="metric-card">
                    <div class="accent open"></div>
                    <div class="label">
                        <span>Open</span>
                        <span class="pill">{{ "%.1f"|format(stats.open_pct) }}%</span>
                    </div>
                    <div class="value">{{ stats.open }}</div>
                    <div class="sub">Click “OPEN” in charts to filter.</div>
                </div>

                <div class="metric-card">
                    <div class="accent progress"></div>
                    <div class="label">
                        <span>In Progress</span>
                        <span class="pill">{{ "%.1f"|format(stats.in_progress_pct) }}%</span>
                    </div>
                    <div class="value">{{ stats.in_progress }}</div>
                    <div class="sub">Click “IN_PROGRESS” in charts to filter.</div>
                </div>

                <div class="metric-card">
                    <div class="accent closed"></div>
                    <div class="label">
                        <span>Closed</span>
                        <span class="pill">{{ "%.1f"|format(stats.closed_pct) }}%</span>
                    </div>
                    <div class="value">{{ stats.closed }}</div>
                    <div class="sub">Click “CLOSED” in charts to filter.</div>
                </div>
            </div>

            <div class="grid">
                <div class="card span-4">
                    <div class="card-header">
                        <div class="card-title">
                            <h3>Status Distribution</h3>
                            <p>Click a slice to filter dashboard</p>
                        </div>
                        <div class="card-actions">
                            <button class="icon-btn" onclick="openFullscreen('fig1', 'Status Distribution')" title="Fullscreen">⤢</button>
                        </div>
                    </div>
                    <div class="card-body">{{ charts.fig1|safe }}</div>
                </div>

                <div class="card span-4">
                    <div class="card-header">
                        <div class="card-title">
                            <h3>Top Incident Types</h3>
                            <p>Click a bar to filter by type</p>
                        </div>
                        <div class="card-actions">
                            <button class="icon-btn" onclick="openFullscreen('fig2', 'Top Incident Types')" title="Fullscreen">⤢</button>
                        </div>
                    </div>
                    <div class="card-body">{{ charts.fig2|safe }}</div>
                </div>

                <div class="card span-4">
                    <div class="card-header">
                        <div class="card-title">
                            <h3>Top Neighborhoods</h3>
                            <p>Highest incident locations (by address)</p>
                        </div>
                        <div class="card-actions">
                            <button class="icon-btn" onclick="openFullscreen('fig3', 'Top Neighborhoods')" title="Fullscreen">⤢</button>
                        </div>
                    </div>
                    <div class="card-body">{{ charts.fig3|safe }}</div>
                </div>

                <div class="card span-4">
                    <div class="card-header">
                        <div class="card-title">
                            <h3>Incident Types by Status</h3>
                            <p>Stacked counts for the top categories</p>
                        </div>
                        <div class="card-actions">
                            <button class="icon-btn" onclick="openFullscreen('fig4', 'Incident Types by Status')" title="Fullscreen">⤢</button>
                        </div>
                    </div>
                    <div class="card-body">{{ charts.fig4|safe }}</div>
                </div>

                <div class="card span-4">
                    <div class="card-header">
                        <div class="card-title">
                            <h3>Status Count Comparison</h3>
                            <p>Click a bar to filter by status</p>
                        </div>
                        <div class="card-actions">
                            <button class="icon-btn" onclick="openFullscreen('fig5', 'Status Count Comparison')" title="Fullscreen">⤢</button>
                        </div>
                    </div>
                    <div class="card-body">{{ charts.fig5|safe }}</div>
                </div>

                <div class="card span-4">
                    <div class="card-header">
                        <div class="card-title">
                            <h3>Top 5 Distribution</h3>
                            <p>Quick shareable summary</p>
                        </div>
                        <div class="card-actions">
                            <button class="icon-btn" onclick="openFullscreen('fig6', 'Top 5 Distribution')" title="Fullscreen">⤢</button>
                        </div>
                    </div>
                    <div class="card-body">{{ charts.fig6|safe }}</div>
                </div>

                <div class="card span-12" style="min-height: 520px;">
                    <div class="card-header">
                        <div class="card-title">
                            <h3>Geographic Distribution</h3>
                            <p>Scroll to zoom • drag to pan</p>
                        </div>
                        <div class="card-actions">
                            <button class="icon-btn" onclick="openFullscreen('fig7', 'Geographic Distribution')" title="Fullscreen">⤢</button>
                        </div>
                    </div>
                    <div class="card-body">{{ charts.fig7|safe }}</div>
                </div>

                <div class="card span-6" style="min-height: 360px;">
                    <div class="card-header">
                        <div class="card-title">
                            <h3>Open Cases Gauge</h3>
                            <p>Shareable “how bad is it” indicator</p>
                        </div>
                        <div class="card-actions">
                            <button class="icon-btn" onclick="openFullscreen('fig8', 'Open Cases Gauge')" title="Fullscreen">⤢</button>
                        </div>
                    </div>
                    <div class="card-body">{{ charts.fig8|safe }}</div>
                </div>

                <div class="card span-6" style="min-height: 360px;">
                    <div class="card-header">
                        <div class="card-title">
                            <h3>Closed Cases Gauge</h3>
                            <p>Good news, quantified</p>
                        </div>
                        <div class="card-actions">
                            <button class="icon-btn" onclick="openFullscreen('fig9', 'Closed Cases Gauge')" title="Fullscreen">⤢</button>
                        </div>
                    </div>
                    <div class="card-body">{{ charts.fig9|safe }}</div>
                </div>
            </div>

            <div class="footer">
                <div><strong>Data Source:</strong> MPD Public Safety | <strong>System:</strong> {{ source_system }}</div>
                <div>Flask + Plotly + PostgreSQL • built to be clicked, not stared at</div>
            </div>
        </div>

        <!-- Fullscreen Modal -->
        <div class="modal" id="modal">
            <div class="modal-panel">
                <div class="modal-head">
                    <strong id="modalTitle">Chart</strong>
                    <button class="btn" onclick="closeFullscreen()">Close</button>
                </div>
                <div class="modal-body">
                    <div id="modalChart"></div>
                </div>
            </div>
        </div>

        <script>
            // Auto-submit filters on change (feels like a dashboard, not a tax form)
            const statusSelect = document.getElementById('statusSelect');
            const typeSelect = document.getElementById('typeSelect');
            const filtersForm = document.getElementById('filtersForm');

            function submitFilters() {
                filtersForm.submit();
            }
            statusSelect.addEventListener('change', submitFilters);
            typeSelect.addEventListener('change', submitFilters);

            // Helper: update URL params and reload
            function setParamAndReload(key, value) {
                const url = new URL(window.location.href);
                url.searchParams.set(key, value);
                window.location.href = url.toString();
            }

            // Click-to-filter behavior from charts
            document.addEventListener('DOMContentLoaded', () => {
                const fig1 = document.getElementById('fig1');
                const fig2 = document.getElementById('fig2');
                const fig5 = document.getElementById('fig5');

                if (fig1 && fig1.on) {
                    fig1.on('plotly_click', (data) => {
                        const status = data?.points?.[0]?.label;
                        if (status) setParamAndReload('status', status);
                    });
                }

                if (fig2 && fig2.on) {
                    fig2.on('plotly_click', (data) => {
                        const type = data?.points?.[0]?.y;
                        if (type) setParamAndReload('type', type);
                    });
                }

                if (fig5 && fig5.on) {
                    fig5.on('plotly_click', (data) => {
                        const status = data?.points?.[0]?.x;
                        if (status) setParamAndReload('status', status);
                    });
                }
            });

            // Fullscreen chart modal
            function openFullscreen(chartId, title) {
                const src = document.getElementById(chartId);
                if (!src || !window.Plotly) return;

                document.getElementById('modalTitle').textContent = title || 'Chart';
                const modal = document.getElementById('modal');
                const target = document.getElementById('modalChart');
                target.innerHTML = '';

                const clone = document.createElement('div');
                clone.style.width = '100%';
                clone.style.height = '100%';
                target.appendChild(clone);

                // Copy plotly figure into modal
                const data = src.data || [];
                const layout = Object.assign({}, src.layout || {});
                layout.autosize = true;
                layout.height = null;

                Plotly.newPlot(clone, data, layout, src._context || {displaylogo:false, responsive:true})
                    .then(() => Plotly.Plots.resize(clone));

                modal.classList.add('open');
            }

            function closeFullscreen() {
                const modal = document.getElementById('modal');
                const target = document.getElementById('modalChart');
                target.innerHTML = '';
                modal.classList.remove('open');
            }

            // Close modal if user clicks outside panel
            document.getElementById('modal').addEventListener('click', (e) => {
                if (e.target.id === 'modal') closeFullscreen();
            });
        </script>
    </body>
    </html>
    """

    filtered = (status_filter != "ALL") or (type_filter != "ALL")

    return render_template_string(
        html,
        charts=charts,
        stats=stats,
        stats_all=stats_all,
        timestamp=timestamp,
        status_options=status_options,
        type_options=type_options,
        current_status=status_filter,
        current_type=type_filter,
        filtered=filtered,
        source_system=SOURCE_SYSTEM,
    )

@app.route("/export.csv")
def export_csv():
    status_filter = request.args.get("status", "ALL")
    type_filter = request.args.get("type", "ALL")
    where, params = build_where(status_filter, type_filter)

    conn = get_db_connection()
    try:
        df = pd.read_sql(
            f"""
            SELECT
                request_type,
                status,
                address,
                latitude,
                longitude
            FROM public.requests_raw
            {where}
            LIMIT 5000
            """,
            conn,
            params=params,
        )
    finally:
        conn.close()

    filename = f"mpd_export_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv"
    csv_data = df.to_csv(index=False)

    return Response(
        csv_data,
        mimetype="text/csv",
        headers={"Content-Disposition": f"attachment; filename={filename}"},
    )

if __name__ == "__main__":
    print("\n" + "=" * 72)
    print("🚀 MPD Dashboard (Modern + Interactive)")
    print("=" * 72)
    print("📊 URL: http://localhost:8080")
    print("✨ Features: filters • click-to-filter • fullscreen • export CSV")
    print("⏹️  Ctrl+C to stop\n")
    app.run(debug=False, host="0.0.0.0", port=8080)
