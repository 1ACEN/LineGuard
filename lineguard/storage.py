"""Storage abstraction: DuckDB/Parquet local default with optional TimescaleDB export."""
import os
import duckdb
import pandas as pd


def query_parquet(sql: str, params: list | None = None) -> pd.DataFrame:
    """Execute read-only analytical SQL queries directly on Parquet data via DuckDB."""
    with duckdb.connect() as conn:
        return conn.execute(sql, params or []).df()


def timescaledb_ddl() -> str:
    """Return PostgreSQL + TimescaleDB hypertable DDL for production telemetry and incidents."""
    return """
    CREATE EXTENSION IF NOT EXISTS timescaledb;
    CREATE TABLE IF NOT EXISTS boiler_telemetry (
        recorded_at TIMESTAMPTZ NOT NULL,
        tag TEXT NOT NULL,
        value DOUBLE PRECISION,
        quality_flag TEXT DEFAULT 'valid'
    );
    SELECT create_hypertable('boiler_telemetry', 'recorded_at', if_not_exists => TRUE);
    CREATE TABLE IF NOT EXISTS lineguard_incidents (
        incident_id SERIAL PRIMARY KEY,
        started_at TIMESTAMPTZ NOT NULL,
        ended_at TIMESTAMPTZ NOT NULL,
        peak_score DOUBLE PRECISION NOT NULL,
        affected_subsystem TEXT,
        leading_tag TEXT,
        uncertainty DOUBLE PRECISION
    );
    """.strip()


def sync_to_timescaledb(frame: pd.DataFrame, dsn: str | None = None) -> int:
    """Optionally push long-format boiler telemetry rows to TimescaleDB if configured."""
    target = dsn or os.getenv("LINEGUARD_PG_DSN")
    if not target:
        return 0
    import psycopg  # optional dependency only when TimescaleDB DSN is active
    melted = frame.reset_index().melt(id_vars=["date"], var_name="tag", value_name="value")
    with psycopg.connect(target) as conn:
        with conn.cursor() as cur:
            cur.execute(timescaledb_ddl())
            cur.executemany(
                "INSERT INTO boiler_telemetry (recorded_at, tag, value) VALUES (%s, %s, %s)",
                list(melted.itertuples(index=False, name=None)),
            )
        conn.commit()
    return len(melted)
