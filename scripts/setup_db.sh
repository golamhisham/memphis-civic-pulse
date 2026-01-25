#!/bin/bash
# Database initialization script for Memphis Civic Pulse
# Creates database and runs schema migrations

set -e

# Load environment variables
if [ -f .env ]; then
    export $(cat .env | grep -v '#' | xargs)
else
    echo "Error: .env file not found. Copy .env.example to .env and configure."
    exit 1
fi

# Set defaults if not provided
DB_HOST=${DB_HOST:-localhost}
DB_PORT=${DB_PORT:-5432}
DB_USER=${DB_USER:-postgres}
DB_NAME=${DB_NAME:-memphis_civic_pulse}

echo "=========================================="
echo "Memphis Civic Pulse Database Setup"
echo "=========================================="
echo "Host: $DB_HOST"
echo "Port: $DB_PORT"
echo "User: $DB_USER"
echo "Database: $DB_NAME"
echo "=========================================="

# Check if psql is available
if ! command -v psql &> /dev/null; then
    echo "Error: psql not found. Install PostgreSQL client tools."
    exit 1
fi

# Test connection to PostgreSQL server
echo "Testing PostgreSQL connection..."
if ! psql -h "$DB_HOST" -U "$DB_USER" -d postgres -c "SELECT 1" > /dev/null 2>&1; then
    echo "Error: Could not connect to PostgreSQL at $DB_HOST:$DB_PORT"
    echo "Make sure PostgreSQL is running and credentials are correct."
    exit 1
fi
echo "✓ PostgreSQL connection successful"

# Create database if it doesn't exist
echo ""
echo "Creating database if not exists..."
psql -h "$DB_HOST" -U "$DB_USER" -d postgres -tc \
    "SELECT 1 FROM pg_database WHERE datname = '$DB_NAME'" | grep -q 1 || \
    psql -h "$DB_HOST" -U "$DB_USER" -d postgres -c "CREATE DATABASE $DB_NAME"
echo "✓ Database ready"

# Run schema migrations
echo ""
echo "Running schema migrations..."
if [ ! -f "src/db/schema.sql" ]; then
    echo "Error: src/db/schema.sql not found"
    exit 1
fi

psql -h "$DB_HOST" -U "$DB_USER" -d "$DB_NAME" -f src/db/schema.sql
echo "✓ Schema migrations complete"

# Create views (User Story 1.3)
echo ""
echo "Creating views..."
if [ -f "src/db/views.sql" ]; then
    psql -h "$DB_HOST" -U "$DB_USER" -d "$DB_NAME" -f src/db/views.sql
    echo "✓ Views created"
else
    echo "⚠ src/db/views.sql not found (skipping views)"
fi

# Create fact events (User Story 2.1)
echo ""
echo "Creating fact events..."
if [ -f "src/db/fact_events.sql" ]; then
    psql -h "$DB_HOST" -U "$DB_USER" -d "$DB_NAME" -f src/db/fact_events.sql
    echo "✓ Fact events created"
else
    echo "⚠ src/db/fact_events.sql not found (skipping fact events)"
fi

# Create request type dimension (User Story 2.2)
echo ""
echo "Creating request type mappings..."
if [ -f "src/db/dim_request_type.sql" ]; then
    psql -h "$DB_HOST" -U "$DB_USER" -d "$DB_NAME" -f src/db/dim_request_type.sql
    echo "✓ Request type mappings created"
else
    echo "⚠ src/db/dim_request_type.sql not found (skipping type mappings)"
fi

# Create aggregation tables (User Story 2.3)
echo ""
echo "Creating aggregation tables..."
if [ -f "src/db/agg_tables.sql" ]; then
    psql -h "$DB_HOST" -U "$DB_USER" -d "$DB_NAME" -f src/db/agg_tables.sql
    echo "✓ Aggregation tables created"
else
    echo "⚠ src/db/agg_tables.sql not found (skipping aggregation tables)"
fi

# Create geographic dimension (User Story 3.1)
echo ""
echo "Creating geographic dimension..."
if [ -f "src/db/dim_geo_area.sql" ]; then
    psql -h "$DB_HOST" -U "$DB_USER" -d "$DB_NAME" -f src/db/dim_geo_area.sql
    echo "✓ Geographic dimension created"
else
    echo "⚠ src/db/dim_geo_area.sql not found (skipping geographic dimension)"
fi

# Create geo joins (User Story 3.2)
echo ""
echo "Creating point-in-polygon joins..."
if [ -f "src/db/geo_joins.sql" ]; then
    psql -h "$DB_HOST" -U "$DB_USER" -d "$DB_NAME" -f src/db/geo_joins.sql
    echo "✓ Geo joins created"
else
    echo "⚠ src/db/geo_joins.sql not found (skipping geo joins)"
fi

# Create geo metrics (User Story 3.3)
echo ""
echo "Creating choropleth-ready metrics..."
if [ -f "src/db/geo_metrics.sql" ]; then
    psql -h "$DB_HOST" -U "$DB_USER" -d "$DB_NAME" -f src/db/geo_metrics.sql
    echo "✓ Geo metrics created"
else
    echo "⚠ src/db/geo_metrics.sql not found (skipping geo metrics)"
fi

# Create point layer views (User Story 4.1)
echo ""
echo "Creating point layer views..."
if [ -f "src/db/point_layer.sql" ]; then
    psql -h "$DB_HOST" -U "$DB_USER" -d "$DB_NAME" -f src/db/point_layer.sql
    echo "✓ Point layer views created"
else
    echo "⚠ src/db/point_layer.sql not found (skipping point layer)"
fi

# Create choropleth layers (User Story 4.2 & 4.3)
echo ""
echo "Creating choropleth layers..."
if [ -f "src/db/choropleth_layers.sql" ]; then
    psql -h "$DB_HOST" -U "$DB_USER" -d "$DB_NAME" -f src/db/choropleth_layers.sql
    echo "✓ Choropleth layers created"
else
    echo "⚠ src/db/choropleth_layers.sql not found (skipping choropleth layers)"
fi

# Verify tables were created
echo ""
echo "Verifying schema..."
TABLE_COUNT=$(psql -h "$DB_HOST" -U "$DB_USER" -d "$DB_NAME" -tc \
    "SELECT COUNT(*) FROM information_schema.tables WHERE table_schema = 'public'")
echo "✓ Created $TABLE_COUNT tables"

echo ""
echo "=========================================="
echo "Database setup complete!"
echo "=========================================="
echo ""
echo "Next steps:"
echo "1. Install Python dependencies: pip install -r requirements.txt"
echo "2. Get Socrata app token from https://dev.socrata.com (optional but recommended)"
echo "3. Run ingestion: python -m src.pipeline.ingest"
echo ""
