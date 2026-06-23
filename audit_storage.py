import json
import sqlite3
from contextlib import closing
from datetime import UTC, datetime
from pathlib import Path


SCHEMA = """
CREATE TABLE IF NOT EXISTS audits (
    audit_id INTEGER PRIMARY KEY AUTOINCREMENT,
    created_at TEXT NOT NULL,
    business_name TEXT NOT NULL,
    industry TEXT NOT NULL,
    location TEXT NOT NULL,
    overall_score INTEGER NOT NULL,
    business_info_json TEXT NOT NULL,
    scores_json TEXT NOT NULL,
    seo_signals_json TEXT NOT NULL,
    report_markdown TEXT NOT NULL,
    artifacts_json TEXT NOT NULL
)
"""

INDEXES = (
    "CREATE INDEX IF NOT EXISTS idx_audits_business_name ON audits(business_name)",
    "CREATE INDEX IF NOT EXISTS idx_audits_created_at ON audits(created_at)",
)


def get_connection(db_path: Path) -> sqlite3.Connection:
    connection = sqlite3.connect(db_path, timeout=30)
    connection.execute("PRAGMA journal_mode=WAL")
    connection.execute("PRAGMA busy_timeout = 5000")
    return connection


def initialize_database(db_path: Path) -> None:
    db_path = Path(db_path)
    db_path.parent.mkdir(parents=True, exist_ok=True)
    with closing(get_connection(db_path)) as connection:
        connection.execute(SCHEMA)
        for statement in INDEXES:
            connection.execute(statement)
        connection.commit()


def save_audit_record(db_path: Path, payload: dict) -> dict:
    initialize_database(db_path)
    created_at = datetime.now(UTC).isoformat(timespec="seconds").replace("+00:00", "Z")

    with closing(get_connection(db_path)) as connection:
        cursor = connection.execute(
            """
            INSERT INTO audits (
                created_at,
                business_name,
                industry,
                location,
                overall_score,
                business_info_json,
                scores_json,
                seo_signals_json,
                report_markdown,
                artifacts_json
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                created_at,
                payload["business_name"],
                payload["business_info"]["industry"],
                payload["business_info"]["location"],
                payload["scores"]["overall_score"],
                json.dumps(payload["business_info"]),
                json.dumps(payload["scores"]),
                json.dumps(payload["seo_signals"]),
                payload["report_markdown"],
                json.dumps(payload["artifacts"]),
            ),
        )
        connection.commit()
        return {"audit_id": int(cursor.lastrowid), "created_at": created_at}


def list_audits(db_path: Path, search: str | None = None, limit: int = 20, offset: int = 0) -> list[dict]:
    initialize_database(db_path)
    sanitized_limit = max(1, min(limit, 100))
    sanitized_offset = max(offset, 0)

    query = """
        SELECT audit_id, created_at, business_name, industry, location, overall_score
        FROM audits
    """
    parameters: list[object] = []

    if search:
        query += " WHERE business_name LIKE ? OR industry LIKE ? OR location LIKE ?"
        search_term = f"%{search}%"
        parameters.extend([search_term, search_term, search_term])

    query += " ORDER BY audit_id DESC LIMIT ? OFFSET ?"
    parameters.extend([sanitized_limit, sanitized_offset])

    with closing(get_connection(db_path)) as connection:
        connection.row_factory = sqlite3.Row
        rows = connection.execute(query, tuple(parameters)).fetchall()
    return [dict(row) for row in rows]


def get_audit(db_path: Path, audit_id: int) -> dict | None:
    initialize_database(db_path)
    with closing(get_connection(db_path)) as connection:
        connection.row_factory = sqlite3.Row
        row = connection.execute(
            """
            SELECT audit_id, created_at, business_name, industry, location, overall_score,
                   business_info_json, scores_json, seo_signals_json, report_markdown, artifacts_json
            FROM audits
            WHERE audit_id = ?
            """,
            (audit_id,),
        ).fetchone()

    if row is None:
        return None

    return {
        "audit_id": row["audit_id"],
        "created_at": row["created_at"],
        "business_name": row["business_name"],
        "industry": row["industry"],
        "location": row["location"],
        "overall_score": row["overall_score"],
        "business_info": json.loads(row["business_info_json"]),
        "scores": json.loads(row["scores_json"]),
        "seo_signals": json.loads(row["seo_signals_json"]),
        "report_markdown": row["report_markdown"],
        "artifacts": json.loads(row["artifacts_json"]),
    }
