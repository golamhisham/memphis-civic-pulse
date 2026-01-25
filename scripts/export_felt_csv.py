"""Export geocoded public safety incidents to CSV for Felt map upload."""

import psycopg2
import pandas as pd
import os

# Database connection
conn = psycopg2.connect(
    dbname='memphis_civic_pulse',
    user='golamhisham',
    password='postgres',
    host='localhost',
    port=5432
)

# Export Public Safety incidents with coordinates
query = """
SELECT
    request_id,
    request_type,
    status,
    COALESCE(address, 'Unknown') as address,
    submission_date,
    resolution_date,
    latitude,
    longitude,
    source_system,
    CASE
        WHEN status = 'OPEN' THEN 'red'
        WHEN status = 'IN_PROGRESS' THEN 'orange'
        WHEN status = 'CLOSED' THEN 'green'
        ELSE 'gray'
    END as marker_color
FROM requests_raw
WHERE latitude IS NOT NULL
  AND longitude IS NOT NULL
  AND source_system = 'mpd_public_safety'
ORDER BY submission_date DESC
"""

df = pd.read_sql(query, conn)

# Data cleaning: Handle any remaining nulls
df['request_type'] = df['request_type'].fillna('Unknown Type')
df['status'] = df['status'].fillna('UNKNOWN')
df['marker_color'] = df['marker_color'].fillna('gray')

# Drop rows with missing critical coordinates (safety check)
df = df.dropna(subset=['latitude', 'longitude'])

# Save to Desktop for easy access
output_path = os.path.expanduser('~/Desktop/memphis_public_safety_map.csv')
df.to_csv(output_path, index=False)

print(f"✓ Exported {len(df)} records to {output_path}")
print(f"✓ Columns: {list(df.columns)}")
print(f"✓ Date range: {df['submission_date'].min()} to {df['submission_date'].max()}")
print(f"✓ Data cleaning: Null values handled")
print(f"\n✓ CSV ready for upload to Felt.com")

conn.close()
