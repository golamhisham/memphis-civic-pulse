-- Data freshness and pipeline status views
-- User Story 1.3: Run logging & data freshness

-- Data freshness view showing how recent the data is
CREATE OR REPLACE VIEW public.v_data_freshness AS
SELECT
    source_system,
    COUNT(*) as total_records,
    MAX(ingested_at) as last_ingest_time,
    CAST(MAX(raw_payload->>'created_date') AS TIMESTAMP) as max_event_date,
    CAST(FLOOR(EXTRACT(DAY FROM NOW() - CAST(MAX(raw_payload->>'created_date') AS TIMESTAMP))) AS INTEGER) as days_behind,
    CASE
        WHEN EXTRACT(DAY FROM NOW() - CAST(MAX(raw_payload->>'created_date') AS TIMESTAMP)) <= 7 THEN 'FRESH'
        WHEN EXTRACT(DAY FROM NOW() - CAST(MAX(raw_payload->>'created_date') AS TIMESTAMP)) <= 14 THEN 'STALE'
        ELSE 'VERY_STALE'
    END as freshness_status
FROM public.raw_events
GROUP BY source_system;

-- Latest pipeline run status view
CREATE OR REPLACE VIEW public.v_latest_pipeline_run AS
SELECT DISTINCT ON (pipeline_name)
    pipeline_name,
    run_id,
    started_at,
    completed_at,
    CAST(duration_seconds AS INTEGER) as duration_seconds,
    status,
    records_fetched,
    records_inserted,
    CAST(data_lag_days AS NUMERIC(5, 1)) as data_lag_days,
    CASE
        WHEN status = 'success' AND (data_lag_days IS NULL OR data_lag_days <= 7) THEN 'HEALTHY'
        WHEN status = 'success' AND data_lag_days > 7 THEN 'STALE'
        WHEN status = 'failed' THEN 'ERROR'
        WHEN status = 'running' THEN 'IN_PROGRESS'
        ELSE 'UNKNOWN'
    END as health_status
FROM public.pipeline_runs
ORDER BY pipeline_name, started_at DESC;

-- Pipeline run history summary (last 30 days)
CREATE OR REPLACE VIEW public.v_pipeline_run_history AS
SELECT
    DATE(started_at) as run_date,
    pipeline_name,
    COUNT(*) as runs_count,
    SUM(CASE WHEN status = 'success' THEN 1 ELSE 0 END) as successful_runs,
    SUM(CASE WHEN status = 'failed' THEN 1 ELSE 0 END) as failed_runs,
    SUM(records_inserted) as total_records_inserted,
    CAST(AVG(duration_seconds) AS INTEGER) as avg_duration_seconds
FROM public.pipeline_runs
WHERE completed_at IS NOT NULL
    AND started_at >= NOW() - INTERVAL '30 days'
GROUP BY DATE(started_at), pipeline_name
ORDER BY run_date DESC;
