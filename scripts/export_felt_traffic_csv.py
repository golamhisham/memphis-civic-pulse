"""Export traffic citations to CSV for Felt map upload with address-based geocoding."""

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

# Export Traffic Citations with addresses and coordinates for geocoding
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
    source_system
FROM requests_raw
WHERE source_system = 'mpd_traffic_citations'
  AND address IS NOT NULL AND address != ''
ORDER BY submission_date DESC
"""

df = pd.read_sql(query, conn)

# Data cleaning: Handle any remaining nulls
df['request_type'] = df['request_type'].fillna('Unknown Type')
df['status'] = df['status'].fillna('UNKNOWN')

# Drop rows with missing critical address (safety check)
df = df.dropna(subset=['address'])

# Remove rows where address is just whitespace or 'Unknown'
df = df[df['address'].str.strip() != '']
df = df[df['address'].str.strip() != 'Unknown']

# Rename address column to full_address so Felt recognizes it
df = df.rename(columns={'address': 'full_address'})

# Save to Documents folder
output_path = os.path.expanduser('~/Documents/my_projects/memphis-civic-pulse/memphis_traffic_citations_map.csv')
df.to_csv(output_path, index=False)

print(f"✓ Exported {len(df)} records to {output_path}")
print(f"✓ Columns: {list(df.columns)}")
print(f"✓ Date range: {df['submission_date'].min()} to {df['submission_date'].max()}")
print(f"✓ Data cleaning: Null values and unknown addresses handled")
print(f"✓ Column 'address' renamed to 'full_address' for Felt compatibility")
print(f"\n✓ CSV ready for upload to Felt.com (Felt will recognize and geocode full_address)")

conn.close()
