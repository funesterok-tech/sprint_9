"""
ETL: CRM (PostgreSQL) + telemetry (PostgreSQL) -> reporting mart in ClickHouse.

Joins client dimension to per-user, per-day telemetry aggregates for fast reads by username.
"""

from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Any

import clickhouse_connect
from airflow import DAG
from airflow.operators.python import PythonOperator
from airflow.providers.postgres.hooks.postgres import PostgresHook

logger = logging.getLogger(__name__)


def _refresh_report_mart() -> None:
    pg_hook = PostgresHook(postgres_conn_id="bionic_postgres")
    pg = pg_hook.get_conn()
    try:
        with pg.cursor() as cur:
            cur.execute(
                """
                SELECT
                    e.username,
                    (DATE_TRUNC('day', e.ts AT TIME ZONE 'UTC'))::date AS report_date,
                    COUNT(*)::bigint AS events_count,
                    AVG(e.signal_strength)::double precision AS avg_signal,
                    c.full_name,
                    c.email
                FROM telemetry.events e
                INNER JOIN crm.clients c ON c.username = e.username
                GROUP BY
                    e.username,
                    (DATE_TRUNC('day', e.ts AT TIME ZONE 'UTC'))::date,
                    c.full_name,
                    c.email
                ORDER BY e.username, report_date
                """
            )
            mart_rows: list[tuple[Any, ...]] = list(cur.fetchall())

            cur.execute("SELECT MAX(ts) FROM telemetry.events")
            row = cur.fetchone()
            max_ts = row[0] if row else None
    finally:
        pg.close()

    ch = clickhouse_connect.get_client(host="clickhouse", database="bionic")

    ch.command("TRUNCATE TABLE IF EXISTS bionic.report_mart")
    if mart_rows:
        ch.insert(
            "report_mart",
            mart_rows,
            column_names=[
                "username",
                "report_date",
                "events_count",
                "avg_signal",
                "crm_full_name",
                "crm_email",
            ],
        )

    ch.command("TRUNCATE TABLE IF EXISTS bionic.etl_watermark")
    pipeline_updated_at = datetime.now(timezone.utc).replace(tzinfo=None)
    max_source_naive = (
        max_ts.replace(tzinfo=None) if max_ts and max_ts.tzinfo else max_ts
    )
    if max_source_naive is None:
        max_source_naive = datetime(1970, 1, 1)

    ch.insert(
        "etl_watermark",
        [(1, max_source_naive, pipeline_updated_at)],
        column_names=["id", "max_source_ts", "pipeline_updated_at"],
    )
    logger.info("Mart rows: %s, watermark: %s", len(mart_rows), max_source_naive)


with DAG(
    dag_id="bionic_report_mart",
    description="Refresh OLAP mart from CRM + telemetry (PostgreSQL demo sources).",
    start_date=datetime(2024, 1, 1),
    schedule="@hourly",
    catchup=False,
    tags=["bionic", "reports", "etl"],
) as dag:
    PythonOperator(
        task_id="refresh_report_mart",
        python_callable=_refresh_report_mart,
    )
