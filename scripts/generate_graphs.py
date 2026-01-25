"""Generate visualizations from MPD incident data."""

import psycopg2
import matplotlib.pyplot as plt
import pandas as pd
from datetime import datetime

# Connect to database
conn = psycopg2.connect(
    dbname="memphis_civic_pulse",
    user="golamhisham",
    password="postgres",
    host="localhost"
)

# Create output directory
import os
os.makedirs("graphs", exist_ok=True)

print("Generating graphs from MPD incident data...\n")

# ============================================================================
# Graph 1: Incident Count by Type
# ============================================================================
print("1. Incident count by type...")
query = """
    SELECT request_type, COUNT(*) as count
    FROM public.requests_raw
    WHERE source_system = 'mpd_public_safety'
    GROUP BY request_type
    ORDER BY count DESC
    LIMIT 15
"""
df = pd.read_sql(query, conn)

plt.figure(figsize=(12, 6))
plt.barh(df['request_type'], df['count'], color='steelblue')
plt.xlabel('Number of Incidents')
plt.ylabel('Incident Type')
plt.title('MPD Incidents by Type (Top 15)')
plt.tight_layout()
plt.savefig('graphs/01_incidents_by_type.png', dpi=300, bbox_inches='tight')
plt.close()
print("   ✓ Saved: graphs/01_incidents_by_type.png")

# ============================================================================
# Graph 2: Incident Status Distribution
# ============================================================================
print("2. Incident status distribution...")
query = """
    SELECT status, COUNT(*) as count
    FROM public.requests_raw
    WHERE source_system = 'mpd_public_safety'
    GROUP BY status
"""
df = pd.read_sql(query, conn)

plt.figure(figsize=(8, 6))
colors = ['#FF6B6B', '#51CF66', '#FFD93D']
plt.pie(df['count'], labels=df['status'], autopct='%1.1f%%', colors=colors, startangle=90)
plt.title('MPD Incidents by Status')
plt.tight_layout()
plt.savefig('graphs/02_incidents_by_status.png', dpi=300, bbox_inches='tight')
plt.close()
print("   ✓ Saved: graphs/02_incidents_by_status.png")

# ============================================================================
# Graph 3: Geographic Distribution (Scatter Map)
# ============================================================================
print("3. Geographic distribution map...")
query = """
    SELECT latitude, longitude, request_type
    FROM public.requests_raw
    WHERE source_system = 'mpd_public_safety'
    AND latitude IS NOT NULL
    AND longitude IS NOT NULL
"""
df = pd.read_sql(query, conn)

plt.figure(figsize=(12, 10))
scatter = plt.scatter(df['longitude'], df['latitude'], alpha=0.5, s=30, c=range(len(df)), cmap='viridis')
plt.xlabel('Longitude')
plt.ylabel('Latitude')
plt.title('MPD Incidents - Geographic Distribution (Memphis Area)')
plt.grid(True, alpha=0.3)
plt.tight_layout()
plt.savefig('graphs/03_geographic_distribution.png', dpi=300, bbox_inches='tight')
plt.close()
print("   ✓ Saved: graphs/03_geographic_distribution.png")

# ============================================================================
# Graph 4: Top Neighborhoods by Incident Count
# ============================================================================
print("4. Top neighborhoods by incident count...")
query = """
    SELECT address, COUNT(*) as count
    FROM public.requests_raw
    WHERE source_system = 'mpd_public_safety'
    AND address IS NOT NULL
    GROUP BY address
    ORDER BY count DESC
    LIMIT 10
"""
df = pd.read_sql(query, conn)

plt.figure(figsize=(12, 6))
plt.barh(df['address'], df['count'], color='coral')
plt.xlabel('Number of Incidents')
plt.ylabel('Location/Neighborhood')
plt.title('Top 10 Neighborhoods by Incident Count')
plt.tight_layout()
plt.savefig('graphs/04_top_neighborhoods.png', dpi=300, bbox_inches='tight')
plt.close()
print("   ✓ Saved: graphs/04_top_neighborhoods.png")

# ============================================================================
# Graph 5: Incident Type Distribution by Status
# ============================================================================
print("5. Incident type distribution by status...")
query = """
    SELECT request_type, status, COUNT(*) as count
    FROM public.requests_raw
    WHERE source_system = 'mpd_public_safety'
    GROUP BY request_type, status
    ORDER BY count DESC
    LIMIT 20
"""
df = pd.read_sql(query, conn)

# Pivot for stacked bar chart
pivot_df = df.pivot_table(values='count', index='request_type', columns='status', fill_value=0)
pivot_df = pivot_df.head(10)

plt.figure(figsize=(12, 7))
pivot_df.plot(kind='barh', stacked=True, color=['#FF6B6B', '#51CF66', '#FFD93D'])
plt.xlabel('Number of Incidents')
plt.ylabel('Incident Type')
plt.title('Incident Distribution by Type and Status (Top 10)')
plt.legend(title='Status', bbox_to_anchor=(1.05, 1), loc='upper left')
plt.tight_layout()
plt.savefig('graphs/05_incidents_type_status.png', dpi=300, bbox_inches='tight')
plt.close()
print("   ✓ Saved: graphs/05_incidents_type_status.png")

# ============================================================================
# Graph 6: Summary Statistics
# ============================================================================
print("6. Summary statistics...")
query = """
    SELECT
        COUNT(*) as total_incidents,
        SUM(CASE WHEN status = 'OPEN' THEN 1 ELSE 0 END) as open,
        SUM(CASE WHEN status = 'CLOSED' THEN 1 ELSE 0 END) as closed,
        SUM(CASE WHEN status = 'IN_PROGRESS' THEN 1 ELSE 0 END) as in_progress
    FROM public.requests_raw
    WHERE source_system = 'mpd_public_safety'
"""
stats_df = pd.read_sql(query, conn)
stats = stats_df.iloc[0]

# Create summary text figure
fig, ax = plt.subplots(figsize=(10, 6))
ax.axis('off')

summary_text = f"""
MPD PUBLIC SAFETY INCIDENTS - SUMMARY STATISTICS

Total Incidents Loaded: {int(stats['total_incidents'])}

Status Breakdown:
  • Open: {int(stats['open'])} ({100*int(stats['open'])/int(stats['total_incidents']):.1f}%)
  • Closed: {int(stats['closed'])} ({100*int(stats['closed'])/int(stats['total_incidents']):.1f}%)
  • In Progress: {int(stats['in_progress'])} ({100*int(stats['in_progress'])/int(stats['total_incidents']):.1f}%)

Data Source: Memphis Police Department (MPD)
Generated: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}
"""

ax.text(0.1, 0.5, summary_text, fontsize=12, verticalalignment='center',
        fontfamily='monospace', bbox=dict(boxstyle='round', facecolor='wheat', alpha=0.5))

plt.tight_layout()
plt.savefig('graphs/06_summary_stats.png', dpi=300, bbox_inches='tight')
plt.close()
print("   ✓ Saved: graphs/06_summary_stats.png")

conn.close()

print("\n" + "="*60)
print("✓ All graphs generated successfully!")
print("="*60)
print("\nGraphs saved in: ./graphs/")
print("  1. incidents_by_type.png")
print("  2. incidents_by_status.png")
print("  3. geographic_distribution.png")
print("  4. top_neighborhoods.png")
print("  5. incidents_type_status.png")
print("  6. summary_stats.png")
