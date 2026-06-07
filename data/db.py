"""SQLite data layer for Investment Lab."""
from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Any

DB_PATH = Path(__file__).resolve().parent / "investment.db"
SCHEMA_PATH = Path(__file__).resolve().parent / "schema.sql"


def get_connection() -> sqlite3.Connection:
    """Get a SQLite connection with WAL mode and foreign keys enabled."""
    conn = sqlite3.connect(str(DB_PATH))
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")
    conn.row_factory = sqlite3.Row
    return conn


@contextmanager
def transaction():
    """Context manager for atomic transactions."""
    conn = get_connection()
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db() -> None:
    """Initialize the database schema. Idempotent and safe to call repeatedly."""
    schema = SCHEMA_PATH.read_text(encoding="utf-8")
    conn = get_connection()
    try:
        conn.executescript(schema)
        conn.commit()
    finally:
        conn.close()


def ensure_schema() -> None:
    """Public alias for idempotent schema setup."""
    init_db()


# Asset CRUD

def upsert_asset(asset: dict[str, Any]) -> None:
    with transaction() as conn:
        conn.execute(
            """INSERT OR REPLACE INTO assets (id, symbol, name, asset_class, currency, training_reason)
               VALUES (?, ?, ?, ?, ?, ?)""",
            (
                asset["id"],
                asset["symbol"],
                asset["name"],
                asset.get("asset_class", ""),
                asset.get("currency", "USD"),
                asset.get("training_reason", ""),
            ),
        )


def get_assets() -> list[dict[str, Any]]:
    conn = get_connection()
    try:
        rows = conn.execute("SELECT * FROM assets ORDER BY id").fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


# Price CRUD

def insert_prices(asset_id: str, rows: list[dict[str, Any]]) -> int:
    """Insert price rows and return the number of newly inserted rows."""
    count = 0
    with transaction() as conn:
        for row in rows:
            cursor = conn.execute(
                """INSERT OR IGNORE INTO prices
                   (asset_id, date, open, high, low, close, volume, adj_close,
                    source, fetched_at, is_adjusted, quality_flag)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    asset_id,
                    row["date"],
                    row.get("open"),
                    row.get("high"),
                    row.get("low"),
                    row.get("close"),
                    row.get("volume", 0),
                    row.get("adj_close"),
                    row.get("source", "unknown"),
                    row.get("fetched_at", ""),
                    int(row.get("is_adjusted", 0)),
                    row.get("quality_flag", "normal"),
                ),
            )
            count += cursor.rowcount
    return count


def get_prices(asset_id: str, start_date: str | None = None, end_date: str | None = None) -> list[dict[str, Any]]:
    conn = get_connection()
    try:
        query = "SELECT * FROM prices WHERE asset_id = ?"
        params = [asset_id]
        if start_date:
            query += " AND date >= ?"
            params.append(start_date)
        if end_date:
            query += " AND date <= ?"
            params.append(end_date)
        query += " ORDER BY date ASC"
        return [dict(r) for r in conn.execute(query, params).fetchall()]
    finally:
        conn.close()


def get_latest_date(asset_id: str) -> str | None:
    conn = get_connection()
    try:
        row = conn.execute(
            "SELECT MAX(date) FROM prices WHERE asset_id = ?", (asset_id,)
        ).fetchone()
        return row[0] if row and row[0] else None
    finally:
        conn.close()


# Metrics CRUD

def upsert_metrics(asset_id: str, date: str, data: dict[str, Any]) -> None:
    with transaction() as conn:
        conn.execute(
            """INSERT OR REPLACE INTO metrics (asset_id, date, computed_at, data)
               VALUES (?, ?, datetime('now'), ?)""",
            (asset_id, date, json.dumps(data, ensure_ascii=False)),
        )


def get_metrics(asset_id: str, start_date: str | None = None, end_date: str | None = None) -> list[dict[str, Any]]:
    conn = get_connection()
    try:
        query = "SELECT * FROM metrics WHERE asset_id = ?"
        params = [asset_id]
        if start_date:
            query += " AND date >= ?"
            params.append(start_date)
        if end_date:
            query += " AND date <= ?"
            params.append(end_date)
        query += " ORDER BY date ASC"
        return [dict(r) for r in conn.execute(query, params).fetchall()]
    finally:
        conn.close()


# Collection log

def log_collection(asset_count: int, row_count: int, issues: list[str], duration_ms: int) -> None:
    with transaction() as conn:
        conn.execute(
            "INSERT INTO collection_log (asset_count, row_count, issues, duration_ms) VALUES (?, ?, ?, ?)",
            (asset_count, row_count, json.dumps(issues, ensure_ascii=False), duration_ms),
        )


def get_last_collection() -> dict[str, Any] | None:
    conn = get_connection()
    try:
        row = conn.execute(
            "SELECT * FROM collection_log ORDER BY run_at DESC LIMIT 1"
        ).fetchone()
        return dict(row) if row else None
    finally:
        conn.close()


# Event CRUD

def _json_text(value: Any) -> str:
    return json.dumps(value if value is not None else [], ensure_ascii=False)


def upsert_event(event: dict[str, Any]) -> None:
    with transaction() as conn:
        conn.execute(
            """INSERT INTO events (
                   id, event_date, event_time, title, summary, category, region, scope,
                   source_id, source_name, authority, source_url, tier,
                   reliability_score, reliability_label, risk_level,
                   risk_tags, asset_ids, sectors, expected_channels, questions, labels,
                   updated_at
               )
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, datetime('now'))
               ON CONFLICT(id) DO UPDATE SET
                   event_date = excluded.event_date,
                   event_time = excluded.event_time,
                   title = excluded.title,
                   summary = excluded.summary,
                   category = excluded.category,
                   region = excluded.region,
                   scope = excluded.scope,
                   source_id = excluded.source_id,
                   source_name = excluded.source_name,
                   authority = excluded.authority,
                   source_url = excluded.source_url,
                   tier = excluded.tier,
                   reliability_score = excluded.reliability_score,
                   reliability_label = excluded.reliability_label,
                   risk_level = excluded.risk_level,
                   risk_tags = excluded.risk_tags,
                   asset_ids = excluded.asset_ids,
                   sectors = excluded.sectors,
                   expected_channels = excluded.expected_channels,
                   questions = excluded.questions,
                   labels = excluded.labels,
                   updated_at = datetime('now')""",
            (
                event["id"],
                event["event_date"],
                event.get("event_time", ""),
                event["title"],
                event.get("summary", ""),
                event.get("category", "general"),
                event.get("region", "GLOBAL"),
                event.get("scope", "global"),
                event.get("source_id", ""),
                event.get("source_name", ""),
                event.get("authority", ""),
                event.get("source_url", ""),
                event.get("tier", ""),
                int(event.get("reliability_score", 1) or 1),
                event.get("reliability_label", ""),
                event.get("risk_level", "low"),
                _json_text(event.get("risk_tags", [])),
                _json_text(event.get("asset_ids", [])),
                _json_text(event.get("sectors", [])),
                _json_text(event.get("expected_channels", [])),
                _json_text(event.get("questions", [])),
                _json_text(event.get("labels", [])),
            ),
        )


def upsert_event_impact(impact: dict[str, Any]) -> None:
    with transaction() as conn:
        conn.execute(
            """INSERT INTO event_impacts (
                   event_id, asset_id, window_days, event_date, asset_close,
                   future_date, future_close, asset_return, benchmark_id,
                   benchmark_return, abnormal_return, computed_at
               )
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, datetime('now'))
               ON CONFLICT(event_id, asset_id, window_days) DO UPDATE SET
                   event_date = excluded.event_date,
                   asset_close = excluded.asset_close,
                   future_date = excluded.future_date,
                   future_close = excluded.future_close,
                   asset_return = excluded.asset_return,
                   benchmark_id = excluded.benchmark_id,
                   benchmark_return = excluded.benchmark_return,
                   abnormal_return = excluded.abnormal_return,
                   computed_at = datetime('now')""",
            (
                impact["event_id"],
                impact["asset_id"],
                int(impact["window_days"]),
                impact["event_date"],
                impact.get("asset_close"),
                impact.get("future_date", ""),
                impact.get("future_close"),
                impact.get("asset_return"),
                impact.get("benchmark_id", ""),
                impact.get("benchmark_return"),
                impact.get("abnormal_return"),
            ),
        )


def log_event_collection(event_count: int, impact_count: int, issues: list[str], duration_ms: int) -> None:
    with transaction() as conn:
        conn.execute(
            "INSERT INTO event_collection_log (event_count, impact_count, issues, duration_ms) VALUES (?, ?, ?, ?)",
            (event_count, impact_count, json.dumps(issues, ensure_ascii=False), duration_ms),
        )
