CREATE DATABASE IF NOT EXISTS bionic;

CREATE TABLE IF NOT EXISTS bionic.report_mart
(
    username      String,
    report_date   Date,
    events_count  UInt64,
    avg_signal    Float64,
    crm_full_name String,
    crm_email     String,
    ingested_at   DateTime DEFAULT now()
)
ENGINE = MergeTree()
ORDER BY (username, report_date)
SETTINGS index_granularity = 8192;

CREATE TABLE IF NOT EXISTS bionic.etl_watermark
(
    id                  UInt8,
    max_source_ts       DateTime,
    pipeline_updated_at DateTime
)
ENGINE = MergeTree()
ORDER BY id;

-- Rows are populated by the Airflow DAG on each run.
