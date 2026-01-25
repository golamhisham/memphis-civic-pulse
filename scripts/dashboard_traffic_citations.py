"""
Modern interactive dashboard for MPD Traffic Citations.

Upgrades in this version:
- Modern layout using a 12-column grid (clean, predictable spacing)
- KPI tiles at the top (no empty whitespace)
- Click-to-filter interactions (status + type charts)
- Reset + Export CSV buttons
- Removes giant empty geo placeholder; replaces with a compact info card
- Plotly styling consistent with the UI (no default plotly "debug" vibes)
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

SOURCE_SYSTEM = "mpd_traffic_citations"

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

def style_fig(fig: go.Figure, height: int = 360, margin: dict | None = None):
    fig.update_layout(
        height=height,
        margin=margin or dict(l=12, r=12, t=12, b=12),
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        font=dict(
            family="Inter, system-ui, -apple-system, Segoe UI, Roboto, Arial, sans-serif",
            color="#101828",
        ),
        hoverlabel=dict(
            namelength=-1,
            bgcolor="rgba(16,24,40,0.95)",
            bordercolor="rgba(255,255,255,0.08)",
            font=dict(
                family="Inter, system-ui, -apple-system, Segoe UI, Roboto, Arial, sans-serif",
                size=12,
                color="white",
            ),
        ),
        legend=dict(
            orientation="h",
            yanchor="bottom",
            y=1.02,
            xanchor="left",
            x=0,
            font=dict(size=12, color="#667085"),
        ),
    )

    fig.update_xaxes(
        showgrid=True,
        gridcolor="rgba(16,24,40,0.06)",
        zeroline=False,
        linecolor="rgba(16,24,40,0.10)",
        tickfont=dict(color="#667085"),
        titlefont=dict(color="#667085"),
    )
    fig.update_yaxes(
        showgrid=False,
        zeroline=False,
        linecolor="rgba(16,24,40,0.10)",
        tickfont=dict(color="#667085"),
        titlefont=dict(color="#667085"),
    )
    return fig

def empty_fig(message: str, height: int = 320):
    fig = go.Figure()
    fig.add_annotation(
        text=message,
        x=0.5, y=0.5,
        xref="paper", yref="paper",
        showarrow=False,
        font=dict(size=13, color="#667085"),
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
    """Compact bullet gauge that won't clip in a card."""
    percent = (100 * value / total) if total else 0

    fig = go.Figure(
        go.Indicator(
            mode="number+gauge",
            value=percent,
            number=dict(
                suffix="%",
                font=dict(size=34, color="#101828"),
                valueformat=".1f",
            ),
            title=dict(
                text=f"{title}<br><span style='font-size:12px;color:#667085'>{value:,} of {total:,}</span>",
                align="left",
                font=dict(size=13, color="#101828"),
            ),
            gauge=dict(
                shape="bullet",
                axis=dict(range=[0, 100], ticks="", showticklabels=False),
                bar=dict(color=color, thickness=0.30),
                bgcolor="rgba(16,24,40,0.08)",
                borderwidth=0,
            ),
            domain=dict(x=[0.06, 0.94], y=[0.25, 0.82]),
        )
    )

    fig.update_layout(
        height=210,
        margin=dict(l=14, r=14, t=14, b=8),
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        font=dict(family="Inter, system-ui, -apple-system, Segoe UI, Roboto, Arial, sans-serif"),
    )
    return fig

def sort_statuses(statuses: list[str]) -> list[str]:
    def key(s: str):
        if s in STATUS_ORDER:
            return (0, STATUS_ORDER.index(s))
        return (1, s)
    return sorted(statuses, key=key)

def create_all_charts(status_filter: str | None, type_filter: str | None):
    conn = get_db_connection()
    try:
        # --- Options (unfiltered) ---
        df_status_opts = pd.read_sql(
            """
            SELECT DISTINCT status
            FROM public.requests_raw
            WHERE source_system = %s AND status IS NOT NULL
            """,
            conn,
            params=[SOURCE_SYSTEM],
        )
        status_options = sort_statuses(df_status_opts["status"].astype(str).tolist())

        df_type_opts = pd.read_sql(
            """
            SELECT request_type, COUNT(*) AS count
            FROM public.requests_raw
            WHERE source_system = %s AND request_type IS NOT NULL
            GROUP BY request_type
            ORDER BY count DESC
            LIMIT 60
            """,
            conn,
            params=[SOURCE_SYSTEM],
        )
        type_options = df_type_opts["request_type"].astype(str).tolist()

        # --- Stats (all) ---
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

        total_f = int(stats_filtered["total"] or 0)
        open_f = int(stats_filtered["open"] or 0)
        closed_f = int(stats_filtered["closed"] or 0)
        prog_f = int(stats_filtered["in_progress"] or 0)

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
            LIMIT 12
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
            LIMIT 10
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
            """,
            conn,
            params=params,
        )

        # KPI helpers
        top_type = None
        top_type_count = None
        if not df_types.empty:
            top_type = str(df_types.iloc[0]["request_type"])
            top_type_count = int(df_types.iloc[0]["count"])

        top_loc = None
        top_loc_count = None
        if not df_locations.empty:
            top_loc = str(df_locations.iloc[0]["address"])
            top_loc_count = int(df_locations.iloc[0]["count"])

        kpis = {
            "total_filtered": total_f,
            "closed_rate": pct(closed_f, total_f),
            "open_count": open_f,
            "progress_count": prog_f,
            "top_type": top_type,
            "top_type_count": top_type_count,
            "top_location": top_loc,
            "top_location_count": top_loc_count,
        }

        # -------- Chart 1: Status (Donut) --------
        if df_status.empty:
            fig1 = empty_fig("No citations match the current filters.", height=320)
        else:
            df_status["status"] = df_status["status"].astype(str)
            df_status["count"] = df_status["count"].fillna(0).astype(int)
            df_status["order"] = df_status["status"].apply(
                lambda s: STATUS_ORDER.index(s) if s in STATUS_ORDER else 999
            )
            df_status = df_status.sort_values(["order", "status"])

            fig1 = go.Figure(
                data=[
                    go.Pie(
                        labels=df_status["status"],
                        values=df_status["count"],
                        hole=0.62,
                        marker=dict(colors=[STATUS_COLORS.get(s, DEFAULT_COLOR) for s in df_status["status"]]),
                        textinfo="percent" if len(df_status) <= 3 else "none",
                        hovertemplate="<b>%{label}</b><br>Count: %{value:,}<extra></extra>",
                    )
                ]
            )
            fig1 = style_fig(fig1, height=320)
            fig1.update_layout(showlegend=True)

            # If it's basically a single-status dataset, make it look intentional
            if len(df_status) == 1:
                only = df_status.iloc[0]["status"]
                fig1.add_annotation(
                    text=f"<b>{only}</b>",
                    x=0.5, y=0.5,
                    xref="paper", yref="paper",
                    showarrow=False,
                    font=dict(size=16, color="#101828"),
                )
                fig1.update_layout(showlegend=False)

        # -------- Chart 2: Top Citation Types (Bar) --------
        if df_types.empty:
            fig2 = empty_fig("No citation types available for these filters.", height=360)
        else:
            fig2 = go.Figure(
                data=[
                    go.Bar(
                        y=df_types["request_type"].astype(str),
                        x=df_types["count"].astype(int),
                        orientation="h",
                        marker=dict(color=df_types["count"], colorscale="Blues"),
                        hovertemplate="<b>%{y}</b><br>%{x:,}<extra></extra>",
                    )
                ]
            )
            fig2 = style_fig(fig2, height=360, margin=dict(l=220, r=12, t=12, b=12))
            fig2.update_layout(
                xaxis_title="Count",
                yaxis=dict(autorange="reversed"),
                showlegend=False,
            )

        # -------- Chart 3: Top Locations (Bar) --------
        if df_locations.empty:
            fig3 = empty_fig("No locations available (missing addresses for this filter).", height=360)
        else:
            fig3 = go.Figure(
                data=[
                    go.Bar(
                        y=df_locations["address"].astype(str),
                        x=df_locations["count"].astype(int),
                        orientation="h",
                        marker=dict(color=df_locations["count"], colorscale="Reds"),
                        hovertemplate="<b>%{y}</b><br>%{x:,}<extra></extra>",
                    )
                ]
            )
            fig3 = style_fig(fig3, height=360, margin=dict(l=220, r=12, t=12, b=12))
            fig3.update_layout(
                xaxis_title="Count",
                yaxis=dict(autorange="reversed"),
                showlegend=False,
            )

        # -------- Chart 4: Type by Status (Stacked) --------
        if df_type_status.empty:
            fig4 = empty_fig("No type-by-status breakdown available for these filters.", height=360)
        else:
            df_type_status["request_type"] = df_type_status["request_type"].astype(str)
            df_type_status["status"] = df_type_status["status"].astype(str)
            df_type_status["count"] = df_type_status["count"].fillna(0).astype(int)

            # Pick top 8 types by total count for a meaningful stacked chart
            top_types = (
                df_type_status.groupby("request_type")["count"]
                .sum()
                .sort_values(ascending=False)
                .head(8)
                .index
                .tolist()
            )
            subset = df_type_status[df_type_status["request_type"].isin(top_types)]

            pivot_df = subset.pivot_table(
                values="count",
                index="request_type",
                columns="status",
                fill_value=0,
            )

            # Keep the order of request types by total
            pivot_df = pivot_df.loc[top_types]

            fig4 = go.Figure()
            for st in STATUS_ORDER:
                if st in pivot_df.columns:
                    fig4.add_trace(
                        go.Bar(
                            y=pivot_df.index,
                            x=pivot_df[st],
                            name=st,
                            marker=dict(color=STATUS_COLORS.get(st, DEFAULT_COLOR)),
                            hovertemplate=f"<b>%{{y}}</b><br>{st}: %{{x:,}}<extra></extra>",
                        )
                    )

            fig4 = style_fig(fig4, height=360, margin=dict(l=220, r=12, t=12, b=12))
            fig4.update_layout(
                barmode="stack",
                xaxis_title="Count",
                yaxis=dict(autorange="reversed"),
            )

        # -------- Chart 5: Status Bars --------
        if df_status.empty:
            fig5 = empty_fig("No status comparison available for these filters.", height=300)
        else:
            df_status_small = df_status.copy()
            df_status_small["status"] = df_status_small["status"].astype(str)
            df_status_small["count"] = df_status_small["count"].fillna(0).astype(int)
            df_status_small["order"] = df_status_small["status"].apply(
                lambda s: STATUS_ORDER.index(s) if s in STATUS_ORDER else 999
            )
            df_status_small = df_status_small.sort_values(["order", "status"])

            fig5 = go.Figure(
                data=[
                    go.Bar(
                        x=df_status_small["status"],
                        y=df_status_small["count"],
                        marker=dict(color=[STATUS_COLORS.get(s, DEFAULT_COLOR) for s in df_status_small["status"]]),
                        hovertemplate="<b>%{x}</b><br>%{y:,}<extra></extra>",
                    )
                ]
            )
            fig5 = style_fig(fig5, height=300)
            fig5.update_layout(
                yaxis_title="Count",
                showlegend=False,
            )

        # -------- Chart 6: Top Types (Donut) --------
        if df_types.empty:
            fig6 = empty_fig("No distribution available for these filters.", height=320)
        else:
            top6 = df_types.head(6).copy()
            fig6 = go.Figure(
                data=[
                    go.Pie(
                        labels=top6["request_type"].astype(str),
                        values=top6["count"].astype(int),
                        hole=0.62,
                        textinfo="none",
                        hovertemplate="<b>%{label}</b><br>%{value:,} (%{percent})<extra></extra>",
                    )
                ]
            )
            fig6 = style_fig(fig6, height=320)
            fig6.update_layout(showlegend=True)

        # -------- Chart 7: REMOVE giant empty geo chart (handled in HTML as info card) --------

        # -------- Chart 8: Closed Gauge --------
        fig8 = bullet_percent_gauge(closed_f, total_f, STATUS_COLORS["CLOSED"], "Closed (Filtered)")

        # -------- Chart 9: Filtered Share of All --------
        total_all = int(stats_all["total"] or 0)
        fig9 = bullet_percent_gauge(total_f, total_all if total_all else 1, "#4F46E5", "Filtered Share of All Data")

        charts = {
            "fig1": fig1.to_html(div_id="fig1", include_plotlyjs=False, full_html=False, config=PLOT_CONFIG),
            "fig2": fig2.to_html(div_id="fig2", include_plotlyjs=False, full_html=False, config=PLOT_CONFIG),
            "fig3": fig3.to_html(div_id="fig3", include_plotlyjs=False, full_html=False, config=PLOT_CONFIG),
            "fig4": fig4.to_html(div_id="fig4", include_plotlyjs=False, full_html=False, config=PLOT_CONFIG),
            "fig5": fig5.to_html(div_id="fig5", include_plotlyjs=False, full_html=False, config=PLOT_CONFIG),
            "fig6": fig6.to_html(div_id="fig6", include_plotlyjs=False, full_html=False, config=PLOT_CONFIG),
            "fig8": fig8.to_html(div_id="fig8", include_plotlyjs=False, full_html=False, config=PLOT_CONFIG),
            "fig9": fig9.to_html(div_id="fig9", include_plotlyjs=False, full_html=False, config=PLOT_CONFIG),
        }

        stats_out = {
            "total": total_f,
            "open": open_f,
            "closed": closed_f,
            "in_progress": prog_f,
        }

        all_out = {
            "total": int(stats_all["total"] or 0),
            "open": int(stats_all["open"] or 0),
            "closed": int(stats_all["closed"] or 0),
            "in_progress": int(stats_all["in_progress"] or 0),
        }

        return charts, stats_out, all_out, kpis, status_options, type_options

    finally:
        conn.close()


# -------- Routes --------
@app.route("/")
def index():
    status_filter = request.args.get("status", "ALL")
    type_filter = request.args.get("type", "ALL")

    charts, stats, stats_all, kpis, status_options, type_options = create_all_charts(status_filter, type_filter)
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    html = """
    <!DOCTYPE html>
    <html lang="en">
    <head>
        <meta charset="UTF-8" />
        <meta name="viewport" content="width=device-width, initial-scale=1.0" />
        <title>MPD Traffic Citations Dashboard</title>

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

            .topbar {
                position: sticky;
                top: 0;
                z-index: 50;
                background: rgba(246,247,251,0.78);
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
                gap: 2px;
                min-width: 240px;
            }
            .brand h1 {
                font-size: 16px;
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

            select {
                padding: 8px 12px;
                border: 1px solid var(--border);
                border-radius: 10px;
                font-size: 13px;
                background: var(--surface);
                cursor: pointer;
                font-family: inherit;
                color: var(--text);
                outline: none;
            }

            .btn {
                border: 1px solid var(--border);
                background: var(--surface);
                color: var(--text);
                padding: 8px 12px;
                border-radius: 10px;
                font-size: 13px;
                cursor: pointer;
                font-family: inherit;
                text-decoration: none;
                display: inline-flex;
                align-items: center;
                gap: 8px;
            }
            .btn:hover {
                background: var(--surface-2);
            }

            .refresh-time {
                font-size: 11px;
                color: var(--muted);
                white-space: nowrap;
            }

            .wrap {
                max-width: 1600px;
                margin: 0 auto;
                padding: 18px 20px 30px;
            }

            /* 12-col grid */
            .grid {
                display: grid;
                grid-template-columns: repeat(12, 1fr);
                gap: 16px;
            }

            .span-12 { grid-column: span 12; }
            .span-8  { grid-column: span 8; }
            .span-6  { grid-column: span 6; }
            .span-4  { grid-column: span 4; }
            .span-3  { grid-column: span 3; }

            @media (max-width: 1200px) {
                .span-3 { grid-column: span 6; }
                .span-4 { grid-column: span 6; }
                .span-6 { grid-column: span 12; }
                .span-8 { grid-column: span 12; }
            }
            @media (max-width: 720px) {
                .span-3, .span-4 { grid-column: span 12; }
                .topbar-inner { flex-direction: column; align-items: stretch; gap: 10px; }
                .controls { justify-content: flex-start; }
            }

            .card {
                background: var(--surface);
                border-radius: var(--radius);
                border: 1px solid var(--border);
                box-shadow: var(--shadow-soft);
                overflow: hidden;
            }

            .card-head {
                padding: 12px 14px;
                border-bottom: 1px solid var(--border);
                background: var(--surface-2);
                display: flex;
                align-items: center;
                justify-content: space-between;
                gap: 12px;
            }
            .card-head .title {
                display: flex;
                flex-direction: column;
                gap: 2px;
                min-width: 0;
            }
            .card-head .title .h {
                font-size: 12px;
                font-weight: 700;
                color: var(--muted);
                text-transform: uppercase;
                letter-spacing: 0.06em;
                margin: 0;
            }
            .card-head .title .s {
                font-size: 12px;
                color: var(--muted);
                margin: 0;
            }
            .card-body {
                padding: 12px;
            }

            .kpi {
                padding: 14px;
                display: flex;
                flex-direction: column;
                gap: 8px;
            }
            .kpi .label {
                font-size: 12px;
                color: var(--muted);
                font-weight: 600;
            }
            .kpi .value {
                font-size: 26px;
                font-weight: 800;
                letter-spacing: -0.03em;
            }
            .kpi .hint {
                font-size: 12px;
                color: var(--muted);
                white-space: nowrap;
                overflow: hidden;
                text-overflow: ellipsis;
            }

            .pillrow {
                display: flex;
                gap: 8px;
                flex-wrap: wrap;
            }
            .pill {
                font-size: 12px;
                color: var(--muted);
                border: 1px solid var(--border);
                background: var(--surface);
                padding: 6px 10px;
                border-radius: 999px;
                white-space: nowrap;
            }

            .info {
                padding: 16px;
                display: flex;
                gap: 12px;
                align-items: flex-start;
            }
            .info .icon {
                width: 36px;
                height: 36px;
                border-radius: 10px;
                display: grid;
                place-items: center;
                background: rgba(79,70,229,0.10);
                color: #4F46E5;
                font-weight: 900;
            }
            .info .text {
                display: flex;
                flex-direction: column;
                gap: 4px;
            }
            .info .text .t {
                font-weight: 700;
                font-size: 14px;
                margin: 0;
            }
            .info .text .d {
                margin: 0;
                color: var(--muted);
                font-size: 12px;
                line-height: 1.35;
            }
        </style>
    </head>

    <body>
        <div class="topbar">
            <div class="topbar-inner">
                <div class="brand">
                    <h1>Traffic Citations</h1>
                    <p>Memphis Police Department • Click charts to filter</p>
                </div>

                <div class="controls">
                    <select name="status" onchange="updateUrl()">
                        <option value="ALL">All Statuses</option>
                        {% for opt in status_options %}
                        <option value="{{ opt }}" {% if opt == current_status %}selected{% endif %}>{{ opt }}</option>
                        {% endfor %}
                    </select>

                    <select name="type" onchange="updateUrl()">
                        <option value="ALL">All Types</option>
                        {% for opt in type_options %}
                        <option value="{{ opt }}" {% if opt == current_type %}selected{% endif %} title="{{ opt }}">{{ opt[:52] }}</option>
                        {% endfor %}
                    </select>

                    <a class="btn" href="/" title="Reset filters">↺ Reset</a>

                    <a class="btn" href="/export?status={{ current_status }}&type={{ current_type }}" title="Export filtered CSV">
                        ⬇ Export CSV
                    </a>

                    <span class="refresh-time">Updated: {{ timestamp }}</span>
                </div>
            </div>
        </div>

        <div class="wrap">
            <div class="pillrow" style="margin-bottom: 12px;">
                {% if current_status != "ALL" %}
                  <span class="pill">Status: <b>{{ current_status }}</b></span>
                {% else %}
                  <span class="pill">Status: All</span>
                {% endif %}

                {% if current_type != "ALL" %}
                  <span class="pill">Type: <b title="{{ current_type }}">{{ current_type[:60] }}</b></span>
                {% else %}
                  <span class="pill">Type: All</span>
                {% endif %}

                <span class="pill">Filtered: <b>{{ stats.total }}</b> / {{ stats_all.total }}</span>
            </div>

            <div class="grid">
                <!-- KPI tiles -->
                <div class="card span-3">
                    <div class="kpi">
                        <div class="label">Total (Filtered)</div>
                        <div class="value">{{ kpis.total_filtered }}</div>
                        <div class="hint">Across selected filters</div>
                    </div>
                </div>

                <div class="card span-3">
                    <div class="kpi">
                        <div class="label">Closed Rate</div>
                        <div class="value">{{ "%.1f"|format(kpis.closed_rate) }}%</div>
                        <div class="hint">Closed / Total (filtered)</div>
                    </div>
                </div>

                <div class="card span-3">
                    <div class="kpi">
                        <div class="label">Top Type</div>
                        <div class="value">{% if kpis.top_type %}{{ kpis.top_type_count }}{% else %}—{% endif %}</div>
                        <div class="hint" title="{{ kpis.top_type or '' }}">
                            {% if kpis.top_type %}{{ kpis.top_type }}{% else %}No data for current filters{% endif %}
                        </div>
                    </div>
                </div>

                <div class="card span-3">
                    <div class="kpi">
                        <div class="label">Top Location</div>
                        <div class="value">{% if kpis.top_location %}{{ kpis.top_location_count }}{% else %}—{% endif %}</div>
                        <div class="hint" title="{{ kpis.top_location or '' }}">
                            {% if kpis.top_location %}{{ kpis.top_location }}{% else %}No address data for current filters{% endif %}
                        </div>
                    </div>
                </div>

                <!-- Charts -->
                <div class="card span-4">
                    <div class="card-head">
                        <div class="title">
                            <p class="h">Status Distribution</p>
                            <p class="s">Click a slice to filter status</p>
                        </div>
                    </div>
                    <div class="card-body">{{ fig1 | safe }}</div>
                </div>

                <div class="card span-8">
                    <div class="card-head">
                        <div class="title">
                            <p class="h">Top Citation Types</p>
                            <p class="s">Click a bar to filter type</p>
                        </div>
                    </div>
                    <div class="card-body">{{ fig2 | safe }}</div>
                </div>

                <div class="card span-6">
                    <div class="card-head">
                        <div class="title">
                            <p class="h">Top Locations</p>
                            <p class="s">Based on address frequency</p>
                        </div>
                    </div>
                    <div class="card-body">{{ fig3 | safe }}</div>
                </div>

                <div class="card span-6">
                    <div class="card-head">
                        <div class="title">
                            <p class="h">Type by Status</p>
                            <p class="s">Top types stacked by status</p>
                        </div>
                    </div>
                    <div class="card-body">{{ fig4 | safe }}</div>
                </div>

                <div class="card span-4">
                    <div class="card-head">
                        <div class="title">
                            <p class="h">Status Comparison</p>
                            <p class="s">Click a bar to filter status</p>
                        </div>
                    </div>
                    <div class="card-body">{{ fig5 | safe }}</div>
                </div>

                <div class="card span-4">
                    <div class="card-head">
                        <div class="title">
                            <p class="h">Top Types Share</p>
                            <p class="s">Click a slice to filter type</p>
                        </div>
                    </div>
                    <div class="card-body">{{ fig6 | safe }}</div>
                </div>

                <div class="card span-4">
                    <div class="card-head">
                        <div class="title">
                            <p class="h">Closed (Filtered)</p>
                            <p class="s">Percent of filtered citations</p>
                        </div>
                    </div>
                    <div class="card-body">{{ fig8 | safe }}</div>
                </div>

                <!-- Compact "no geo" info card -->
                <div class="card span-12">
                    <div class="info">
                        <div class="icon">i</div>
                        <div class="text">
                            <p class="t">No geographic coordinates in this dataset</p>
                            <p class="d">
                                Traffic citations in <b>{{ SOURCE_SYSTEM }}</b> don’t include latitude/longitude.
                                If you later join against an address → geocoder pipeline (or add precinct/beat/zip),
                                we can add a real map without making stuff up.
                            </p>
                        </div>
                    </div>
                </div>

                <div class="card span-12">
                    <div class="card-head">
                        <div class="title">
                            <p class="h">Filtered Share of All Data</p>
                            <p class="s">How much of the total you're viewing</p>
                        </div>
                    </div>
                    <div class="card-body">{{ fig9 | safe }}</div>
                </div>

            </div>
        </div>

        <script>
            function updateUrl() {
                const status = document.querySelector('select[name="status"]').value;
                const type = document.querySelector('select[name="type"]').value;
                const params = new URLSearchParams();

                if (status !== "ALL") params.set("status", status);
                if (type !== "ALL") params.set("type", type);

                window.location.href = "/?" + params.toString();
            }

            function applyFilter({status=null, type=null}) {
                const params = new URLSearchParams(window.location.search);
                const curStatus = params.get("status") || "ALL";
                const curType = params.get("type") || "ALL";

                if (status) {
                    if (curStatus === status) params.delete("status"); // toggle off
                    else params.set("status", status);
                }

                if (type) {
                    if (curType === type) params.delete("type"); // toggle off
                    else params.set("type", type);
                }

                const qs = params.toString();
                window.location.href = "/?" + qs;
            }

            // Bind plotly click events (retry a few times in case graphs load slightly later)
            function bindPlotly(divId, handler, tries=0) {
                const el = document.getElementById(divId);
                if (!el || typeof el.on !== "function") {
                    if (tries < 20) setTimeout(() => bindPlotly(divId, handler, tries+1), 60);
                    return;
                }
                el.on("plotly_click", handler);
            }

            // Status donut
            bindPlotly("fig1", (e) => {
                const label = e?.points?.[0]?.label;
                if (label) applyFilter({status: label});
            });

            // Status bars
            bindPlotly("fig5", (e) => {
                const x = e?.points?.[0]?.x;
                if (x) applyFilter({status: x});
            });

            // Types bar
            bindPlotly("fig2", (e) => {
                const y = e?.points?.[0]?.y;
                if (y) applyFilter({type: y});
            });

            // Types donut
            bindPlotly("fig6", (e) => {
                const label = e?.points?.[0]?.label;
                if (label) applyFilter({type: label});
            });
        </script>
    </body>
    </html>
    """

    return render_template_string(
        html,
        fig1=charts["fig1"],
        fig2=charts["fig2"],
        fig3=charts["fig3"],
        fig4=charts["fig4"],
        fig5=charts["fig5"],
        fig6=charts["fig6"],
        fig8=charts["fig8"],
        fig9=charts["fig9"],
        stats=stats,
        stats_all=stats_all,
        kpis=kpis,
        status_options=status_options,
        type_options=type_options,
        current_status=status_filter,
        current_type=type_filter,
        timestamp=timestamp,
        SOURCE_SYSTEM=SOURCE_SYSTEM,
    )


@app.route("/export")
def export_csv():
    status_filter = request.args.get("status", "ALL")
    type_filter = request.args.get("type", "ALL")
    where, params = build_where(status_filter, type_filter)

    conn = get_db_connection()
    try:
        df = pd.read_sql(
            f"SELECT * FROM public.requests_raw {where}",
            conn,
            params=params,
        )
        csv_data = df.to_csv(index=False)

        filename = f"mpd_traffic_citations_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv"
        return Response(
            csv_data,
            mimetype="text/csv",
            headers={"Content-Disposition": f"attachment; filename={filename}"},
        )
    finally:
        conn.close()


if __name__ == "__main__":
    print("\n" + "=" * 70)
    print("🚗 MPD Traffic Citations Dashboard (Modern)")
    print("=" * 70)
    print("\n📊 Dashboard URL: http://localhost:8081")
    print("✅ Click charts to filter • Reset • Export CSV")
    print("\n⏹️  Press Ctrl+C to stop\n")
    app.run(debug=False, host="0.0.0.0", port=8081)
