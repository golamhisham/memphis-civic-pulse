"""Create interactive dashboard for MPD incident data using Plotly and Streamlit."""

import streamlit as st
import psycopg2
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
from datetime import datetime

# Page config
st.set_page_config(
    page_title="Memphis Civic Pulse - MPD Incidents Dashboard",
    page_icon="🚨",
    layout="wide",
    initial_sidebar_state="expanded"
)

# Custom CSS
st.markdown("""
    <style>
    .main {
        padding: 0rem 1rem;
    }
    .metric-card {
        background-color: #f0f2f6;
        padding: 1.5rem;
        border-radius: 0.5rem;
        margin: 1rem 0;
    }
    </style>
""", unsafe_allow_html=True)

# ============================================================================
# Database Connection
# ============================================================================
@st.cache_resource
def get_db_connection():
    """Create database connection."""
    conn = psycopg2.connect(
        dbname="memphis_civic_pulse",
        user="golamhisham",
        password="postgres",
        host="localhost"
    )
    return conn

# ============================================================================
# Data Loading Functions
# ============================================================================
@st.cache_data
def load_incidents_data():
    """Load all incidents data."""
    conn = get_db_connection()
    query = """
        SELECT request_id, request_type, address, status, latitude, longitude,
               submission_date, resolution_date
        FROM public.requests_raw
        WHERE source_system = 'mpd_public_safety'
    """
    df = pd.read_sql(query, conn)
    return df

@st.cache_data
def get_incident_stats():
    """Get summary statistics."""
    conn = get_db_connection()
    query = """
        SELECT
            COUNT(*) as total,
            SUM(CASE WHEN status = 'OPEN' THEN 1 ELSE 0 END) as open,
            SUM(CASE WHEN status = 'CLOSED' THEN 1 ELSE 0 END) as closed,
            SUM(CASE WHEN status = 'IN_PROGRESS' THEN 1 ELSE 0 END) as in_progress
        FROM public.requests_raw
        WHERE source_system = 'mpd_public_safety'
    """
    df = pd.read_sql(query, conn)
    return df.iloc[0]

@st.cache_data
def get_incidents_by_type():
    """Get incidents by type."""
    conn = get_db_connection()
    query = """
        SELECT request_type, COUNT(*) as count
        FROM public.requests_raw
        WHERE source_system = 'mpd_public_safety'
        GROUP BY request_type
        ORDER BY count DESC
    """
    df = pd.read_sql(query, conn)
    return df

@st.cache_data
def get_incidents_by_location():
    """Get incidents by location."""
    conn = get_db_connection()
    query = """
        SELECT address, COUNT(*) as count
        FROM public.requests_raw
        WHERE source_system = 'mpd_public_safety'
        AND address IS NOT NULL
        GROUP BY address
        ORDER BY count DESC
    """
    df = pd.read_sql(query, conn)
    return df

@st.cache_data
def get_incidents_by_status():
    """Get incidents by status."""
    conn = get_db_connection()
    query = """
        SELECT status, COUNT(*) as count
        FROM public.requests_raw
        WHERE source_system = 'mpd_public_safety'
        GROUP BY status
    """
    df = pd.read_sql(query, conn)
    return df

# ============================================================================
# Dashboard Header
# ============================================================================
st.title("🚨 Memphis Civic Pulse - MPD Incidents Dashboard")
st.markdown("Real-time visualization of Memphis Police Department public safety incidents")

# ============================================================================
# Key Metrics
# ============================================================================
st.markdown("---")
col1, col2, col3, col4 = st.columns(4)

stats = get_incident_stats()

with col1:
    st.metric("Total Incidents", f"{int(stats['total']):,}")

with col2:
    st.metric("Open", f"{int(stats['open']):,}", delta=f"{100*int(stats['open'])/int(stats['total']):.1f}%")

with col3:
    st.metric("Closed", f"{int(stats['closed']):,}", delta=f"{100*int(stats['closed'])/int(stats['total']):.1f}%")

with col4:
    st.metric("In Progress", f"{int(stats['in_progress']):,}", delta=f"{100*int(stats['in_progress'])/int(stats['total']):.1f}%")

st.markdown("---")

# ============================================================================
# Section 1: Status Overview
# ============================================================================
st.subheader("📊 Incident Status Overview")

col1, col2 = st.columns(2)

with col1:
    # Status pie chart
    status_df = get_incidents_by_status()
    fig_status = px.pie(
        status_df,
        values='count',
        names='status',
        title='Incidents by Status',
        color_discrete_map={'OPEN': '#FF6B6B', 'CLOSED': '#51CF66', 'IN_PROGRESS': '#FFD93D'}
    )
    st.plotly_chart(fig_status, use_container_width=True)

with col2:
    # Status table
    st.dataframe(status_df, use_container_width=True, hide_index=True)

st.markdown("---")

# ============================================================================
# Section 2: Incident Types
# ============================================================================
st.subheader("🔍 Incident Types Analysis")

type_df = get_incidents_by_type()

col1, col2 = st.columns([2, 1])

with col1:
    # Horizontal bar chart of top incident types
    fig_types = px.bar(
        type_df.head(15),
        x='count',
        y='request_type',
        orientation='h',
        title='Top 15 Incident Types',
        labels={'count': 'Number of Incidents', 'request_type': 'Incident Type'},
        color='count',
        color_continuous_scale='Blues'
    )
    fig_types.update_layout(yaxis={'categoryorder': 'total ascending'})
    st.plotly_chart(fig_types, use_container_width=True)

with col1:
    # Table of all incident types
    st.dataframe(type_df, use_container_width=True, hide_index=True)

st.markdown("---")

# ============================================================================
# Section 3: Geographic Distribution
# ============================================================================
st.subheader("🗺️ Geographic Distribution")

incidents_df = load_incidents_data()
incidents_clean = incidents_df.dropna(subset=['latitude', 'longitude'])

# Scatter map
fig_geo = px.scatter_geo(
    incidents_clean,
    lat='latitude',
    lon='longitude',
    hover_data=['request_type', 'address', 'status'],
    title='MPD Incidents - Geographic Distribution',
    color='status',
    color_discrete_map={'OPEN': '#FF6B6B', 'CLOSED': '#51CF66', 'IN_PROGRESS': '#FFD93D'},
    zoom=10,
    center={"lat": 35.15, "lon": -90.20}
)
st.plotly_chart(fig_geo, use_container_width=True)

# Scatter plot (cartesian)
fig_scatter = px.scatter(
    incidents_clean,
    x='longitude',
    y='latitude',
    hover_data=['request_type', 'address', 'status'],
    title='Incidents Scatter Plot',
    color='status',
    color_discrete_map={'OPEN': '#FF6B6B', 'CLOSED': '#51CF66', 'IN_PROGRESS': '#FFD93D'},
    opacity=0.6
)
st.plotly_chart(fig_scatter, use_container_width=True)

st.markdown("---")

# ============================================================================
# Section 4: Top Locations
# ============================================================================
st.subheader("📍 Top Neighborhoods/Locations")

location_df = get_incidents_by_location()

col1, col2 = st.columns([2, 1])

with col1:
    fig_locations = px.bar(
        location_df.head(15),
        x='count',
        y='address',
        orientation='h',
        title='Top 15 Neighborhoods by Incident Count',
        labels={'count': 'Number of Incidents', 'address': 'Location'},
        color='count',
        color_continuous_scale='Reds'
    )
    fig_locations.update_layout(yaxis={'categoryorder': 'total ascending'})
    st.plotly_chart(fig_locations, use_container_width=True)

with col1:
    st.dataframe(location_df, use_container_width=True, hide_index=True)

st.markdown("---")

# ============================================================================
# Section 5: Incident Type by Status
# ============================================================================
st.subheader("🔄 Incident Type Distribution by Status")

conn = get_db_connection()
query = """
    SELECT request_type, status, COUNT(*) as count
    FROM public.requests_raw
    WHERE source_system = 'mpd_public_safety'
    GROUP BY request_type, status
    ORDER BY count DESC
"""
type_status_df = pd.read_sql(query, conn)

fig_type_status = px.bar(
    type_status_df.head(30),
    x='count',
    y='request_type',
    color='status',
    orientation='h',
    title='Incident Types by Status',
    labels={'count': 'Number of Incidents', 'request_type': 'Incident Type'},
    color_discrete_map={'OPEN': '#FF6B6B', 'CLOSED': '#51CF66', 'IN_PROGRESS': '#FFD93D'}
)
st.plotly_chart(fig_type_status, use_container_width=True)

st.markdown("---")

# ============================================================================
# Section 6: Data Table with Filters
# ============================================================================
st.subheader("📋 Incident Details")

col1, col2, col3 = st.columns(3)

with col1:
    selected_status = st.multiselect(
        "Filter by Status:",
        options=incidents_df['status'].unique(),
        default=incidents_df['status'].unique()
    )

with col2:
    selected_type = st.multiselect(
        "Filter by Incident Type:",
        options=incidents_df['request_type'].unique(),
        default=incidents_df['request_type'].unique()[:5]
    )

with col3:
    rows_to_show = st.slider("Rows to Display:", 10, 100, 50)

# Filter data
filtered_df = incidents_df[
    (incidents_df['status'].isin(selected_status)) &
    (incidents_df['request_type'].isin(selected_type))
].head(rows_to_show)

st.dataframe(filtered_df, use_container_width=True, hide_index=True)

st.markdown("---")

# ============================================================================
# Footer
# ============================================================================
col1, col2, col3 = st.columns(3)

with col1:
    st.info(f"📊 Total Incidents: {int(stats['total']):,}")

with col2:
    st.success(f"✅ Last Updated: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")

with col3:
    st.warning(f"Data Source: Memphis Police Department (MPD)")

st.markdown("""
---
**Memphis Civic Pulse** | Interactive Dashboard for Public Safety Data
""")
