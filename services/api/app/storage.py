from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path


DB_PATH = Path(__file__).resolve().parents[3] / "data" / "migration-smart-drive.sqlite3"


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def connect() -> sqlite3.Connection:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")
    init_db(conn)
    return conn


def init_db(conn: sqlite3.Connection) -> None:
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS scan_tasks (
          task_id TEXT PRIMARY KEY,
          task_type TEXT NOT NULL,
          status TEXT NOT NULL,
          created_at TEXT NOT NULL,
          started_at TEXT,
          completed_at TEXT,
          error_code TEXT,
          error_message TEXT
        );

        CREATE TABLE IF NOT EXISTS scan_sessions (
          session_id TEXT PRIMARY KEY,
          status TEXT NOT NULL,
          scanner_version TEXT NOT NULL,
          dataset_root TEXT NOT NULL,
          source_roots_json TEXT NOT NULL,
          source_mode TEXT NOT NULL DEFAULT 'demo',
          device_id TEXT,
          started_at TEXT NOT NULL,
          completed_at TEXT,
          file_count INTEGER NOT NULL,
          fingerprinted_files INTEGER NOT NULL,
          total_bytes INTEGER NOT NULL,
          extension_counts_json TEXT NOT NULL,
          source_root_counts_json TEXT NOT NULL,
          error_code TEXT,
          error_message TEXT,
          elapsed_ms REAL NOT NULL DEFAULT 0,
          new_files INTEGER NOT NULL DEFAULT 0,
          changed_files INTEGER NOT NULL DEFAULT 0,
          reused_fingerprints INTEGER NOT NULL DEFAULT 0,
          removed_files INTEGER NOT NULL DEFAULT 0,
          scan_error_count INTEGER NOT NULL DEFAULT 0,
          created_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS file_items (
          id INTEGER PRIMARY KEY AUTOINCREMENT,
          session_id TEXT NOT NULL,
          file_id TEXT NOT NULL,
          sha256 TEXT NOT NULL,
          path TEXT NOT NULL,
          name TEXT NOT NULL,
          extension TEXT NOT NULL,
          size_bytes INTEGER NOT NULL,
          mtime TEXT NOT NULL,
          source_root TEXT NOT NULL,
          text_status TEXT NOT NULL,
          risk_level TEXT NOT NULL,
          scan_status TEXT NOT NULL DEFAULT 'new',
          created_at TEXT NOT NULL,
          FOREIGN KEY (session_id) REFERENCES scan_sessions(session_id) ON DELETE CASCADE
        );

        CREATE INDEX IF NOT EXISTS idx_file_items_session_path
          ON file_items(session_id, path);

        CREATE TABLE IF NOT EXISTS scan_errors (
          id INTEGER PRIMARY KEY AUTOINCREMENT,
          session_id TEXT NOT NULL,
          path TEXT,
          error_code TEXT NOT NULL,
          error_message TEXT NOT NULL,
          created_at TEXT NOT NULL,
          FOREIGN KEY (session_id) REFERENCES scan_sessions(session_id) ON DELETE CASCADE
        );

        CREATE TABLE IF NOT EXISTS document_texts (
          id INTEGER PRIMARY KEY AUTOINCREMENT,
          session_id TEXT NOT NULL,
          file_id TEXT NOT NULL,
          path TEXT NOT NULL,
          text_status TEXT NOT NULL,
          extractor TEXT NOT NULL,
          char_count INTEGER NOT NULL,
          text_content TEXT NOT NULL,
          snippet TEXT NOT NULL,
          error_code TEXT,
          error_message TEXT,
          created_at TEXT NOT NULL,
          FOREIGN KEY (session_id) REFERENCES scan_sessions(session_id) ON DELETE CASCADE
        );

        CREATE INDEX IF NOT EXISTS idx_document_texts_session_path
          ON document_texts(session_id, path);

        CREATE TABLE IF NOT EXISTS text_cache (
          sha256 TEXT PRIMARY KEY,
          text_status TEXT NOT NULL,
          extractor TEXT NOT NULL,
          char_count INTEGER NOT NULL,
          text_content TEXT NOT NULL,
          snippet TEXT NOT NULL,
          error_code TEXT,
          error_message TEXT,
          created_at TEXT NOT NULL,
          updated_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS duplicate_groups (
          group_id TEXT PRIMARY KEY,
          session_id TEXT NOT NULL,
          group_type TEXT NOT NULL,
          title TEXT NOT NULL,
          reason TEXT NOT NULL,
          representative_path TEXT NOT NULL,
          member_count INTEGER NOT NULL,
          duplicate_bytes INTEGER NOT NULL,
          similarity REAL,
          threshold REAL,
          created_at TEXT NOT NULL,
          FOREIGN KEY (session_id) REFERENCES scan_sessions(session_id) ON DELETE CASCADE
        );

        CREATE INDEX IF NOT EXISTS idx_duplicate_groups_session_type
          ON duplicate_groups(session_id, group_type);

        CREATE TABLE IF NOT EXISTS duplicate_group_items (
          id INTEGER PRIMARY KEY AUTOINCREMENT,
          group_id TEXT NOT NULL,
          session_id TEXT NOT NULL,
          file_id TEXT NOT NULL,
          sha256 TEXT NOT NULL,
          path TEXT NOT NULL,
          name TEXT NOT NULL,
          extension TEXT NOT NULL,
          size_bytes INTEGER NOT NULL,
          role TEXT NOT NULL,
          created_at TEXT NOT NULL,
          FOREIGN KEY (group_id) REFERENCES duplicate_groups(group_id) ON DELETE CASCADE,
          FOREIGN KEY (session_id) REFERENCES scan_sessions(session_id) ON DELETE CASCADE
        );

        CREATE TABLE IF NOT EXISTS duplicate_analysis_runs (
          session_id TEXT PRIMARY KEY,
          status TEXT NOT NULL,
          policy_json TEXT NOT NULL,
          unsupported_image_count INTEGER NOT NULL,
          created_at TEXT NOT NULL,
          FOREIGN KEY (session_id) REFERENCES scan_sessions(session_id) ON DELETE CASCADE
        );

        CREATE TABLE IF NOT EXISTS version_analysis_runs (
          session_id TEXT PRIMARY KEY,
          status TEXT NOT NULL,
          policy_json TEXT NOT NULL,
          created_at TEXT NOT NULL,
          FOREIGN KEY (session_id) REFERENCES scan_sessions(session_id) ON DELETE CASCADE
        );

        CREATE TABLE IF NOT EXISTS version_groups (
          group_id TEXT PRIMARY KEY,
          session_id TEXT NOT NULL,
          title TEXT NOT NULL,
          reason TEXT NOT NULL,
          representative_path TEXT NOT NULL,
          member_count INTEGER NOT NULL,
          recommended_path TEXT NOT NULL,
          confidence REAL NOT NULL,
          created_at TEXT NOT NULL,
          FOREIGN KEY (session_id) REFERENCES scan_sessions(session_id) ON DELETE CASCADE
        );

        CREATE INDEX IF NOT EXISTS idx_version_groups_session
          ON version_groups(session_id);

        CREATE TABLE IF NOT EXISTS version_group_items (
          id INTEGER PRIMARY KEY AUTOINCREMENT,
          group_id TEXT NOT NULL,
          session_id TEXT NOT NULL,
          file_id TEXT NOT NULL,
          sha256 TEXT NOT NULL,
          path TEXT NOT NULL,
          name TEXT NOT NULL,
          extension TEXT NOT NULL,
          size_bytes INTEGER NOT NULL,
          mtime TEXT NOT NULL,
          role TEXT NOT NULL,
          version_label TEXT NOT NULL,
          evidence_json TEXT NOT NULL,
          created_at TEXT NOT NULL,
          FOREIGN KEY (group_id) REFERENCES version_groups(group_id) ON DELETE CASCADE,
          FOREIGN KEY (session_id) REFERENCES scan_sessions(session_id) ON DELETE CASCADE
        );

        CREATE TABLE IF NOT EXISTS search_index_runs (
          session_id TEXT PRIMARY KEY,
          status TEXT NOT NULL,
          model_name TEXT NOT NULL,
          chunk_count INTEGER NOT NULL,
          searchable_file_count INTEGER NOT NULL,
          index_path TEXT,
          error_code TEXT,
          error_message TEXT,
          created_at TEXT NOT NULL,
          FOREIGN KEY (session_id) REFERENCES scan_sessions(session_id) ON DELETE CASCADE
        );

        CREATE TABLE IF NOT EXISTS search_chunks (
          id INTEGER PRIMARY KEY AUTOINCREMENT,
          session_id TEXT NOT NULL,
          chunk_id TEXT NOT NULL,
          vector_position INTEGER NOT NULL,
          file_id TEXT NOT NULL,
          path TEXT NOT NULL,
          name TEXT NOT NULL,
          chunk_index INTEGER NOT NULL,
          snippet TEXT NOT NULL,
          char_count INTEGER NOT NULL,
          created_at TEXT NOT NULL,
          FOREIGN KEY (session_id) REFERENCES scan_sessions(session_id) ON DELETE CASCADE
        );

        CREATE INDEX IF NOT EXISTS idx_search_chunks_session_position
          ON search_chunks(session_id, vector_position);

        CREATE TABLE IF NOT EXISTS risk_analysis_runs (
          session_id TEXT PRIMARY KEY,
          status TEXT NOT NULL,
          rule_version TEXT NOT NULL,
          detectors_json TEXT NOT NULL,
          high_count INTEGER NOT NULL,
          medium_count INTEGER NOT NULL,
          risk_file_count INTEGER NOT NULL,
          finding_count INTEGER NOT NULL,
          created_at TEXT NOT NULL,
          FOREIGN KEY (session_id) REFERENCES scan_sessions(session_id) ON DELETE CASCADE
        );

        CREATE TABLE IF NOT EXISTS risk_findings (
          id INTEGER PRIMARY KEY AUTOINCREMENT,
          session_id TEXT NOT NULL,
          file_id TEXT NOT NULL,
          path TEXT NOT NULL,
          name TEXT NOT NULL,
          risk_type TEXT NOT NULL,
          risk_level TEXT NOT NULL,
          masked_value TEXT NOT NULL,
          snippet TEXT NOT NULL,
          detector TEXT NOT NULL,
          confidence REAL NOT NULL,
          created_at TEXT NOT NULL,
          FOREIGN KEY (session_id) REFERENCES scan_sessions(session_id) ON DELETE CASCADE
        );

        CREATE INDEX IF NOT EXISTS idx_risk_findings_session_level
          ON risk_findings(session_id, risk_level);
        """
    )
    _ensure_column(conn, "scan_sessions", "elapsed_ms", "REAL NOT NULL DEFAULT 0")
    _ensure_column(conn, "scan_sessions", "source_mode", "TEXT NOT NULL DEFAULT 'demo'")
    _ensure_column(conn, "scan_sessions", "device_id", "TEXT")
    _ensure_column(conn, "scan_sessions", "new_files", "INTEGER NOT NULL DEFAULT 0")
    _ensure_column(conn, "scan_sessions", "changed_files", "INTEGER NOT NULL DEFAULT 0")
    _ensure_column(conn, "scan_sessions", "reused_fingerprints", "INTEGER NOT NULL DEFAULT 0")
    _ensure_column(conn, "scan_sessions", "removed_files", "INTEGER NOT NULL DEFAULT 0")
    _ensure_column(conn, "scan_sessions", "scan_error_count", "INTEGER NOT NULL DEFAULT 0")
    _ensure_column(conn, "file_items", "scan_status", "TEXT NOT NULL DEFAULT 'new'")
    conn.commit()


def _ensure_column(conn: sqlite3.Connection, table: str, column: str, definition: str) -> None:
    columns = {row["name"] for row in conn.execute(f"PRAGMA table_info({table})").fetchall()}
    if column not in columns:
        conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} {definition}")


def save_scan(session: dict, items: list[dict], errors: list[dict] | None = None) -> dict:
    errors = errors or []
    created_at = now_iso()
    stats = session["stats"]
    performance = stats.get("performance", {})

    with connect() as conn:
        conn.execute(
            """
            INSERT OR REPLACE INTO scan_tasks (
              task_id, task_type, status, created_at, started_at, completed_at,
              error_code, error_message
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                session["session_id"],
                "scan_dataset",
                session["status"],
                created_at,
                session["started_at"],
                session.get("completed_at"),
                session.get("error_code"),
                session.get("error_message"),
            ),
        )
        conn.execute(
            """
            INSERT OR REPLACE INTO scan_sessions (
              session_id, status, scanner_version, dataset_root, source_roots_json,
              source_mode, device_id, started_at, completed_at, file_count, fingerprinted_files, total_bytes,
              extension_counts_json, source_root_counts_json, error_code, error_message,
              elapsed_ms, new_files, changed_files, reused_fingerprints, removed_files,
              scan_error_count, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                session["session_id"],
                session["status"],
                session["scanner_version"],
                session["dataset_root"],
                json.dumps(session["source_roots"], ensure_ascii=False),
                session.get("source_mode", "demo"),
                session.get("device_id"),
                session["started_at"],
                session.get("completed_at"),
                stats["file_count"],
                stats["fingerprinted_files"],
                stats["total_bytes"],
                json.dumps(stats["extension_counts"], ensure_ascii=False),
                json.dumps(stats["source_root_counts"], ensure_ascii=False),
                session.get("error_code"),
                session.get("error_message"),
                performance.get("elapsed_ms", 0),
                performance.get("new_files", stats["file_count"]),
                performance.get("changed_files", 0),
                performance.get("reused_fingerprints", 0),
                performance.get("removed_files", 0),
                performance.get("scan_error_count", len(errors)),
                created_at,
            ),
        )
        conn.execute("DELETE FROM file_items WHERE session_id = ?", (session["session_id"],))
        conn.execute("DELETE FROM duplicate_group_items WHERE session_id = ?", (session["session_id"],))
        conn.execute("DELETE FROM duplicate_groups WHERE session_id = ?", (session["session_id"],))
        conn.execute("DELETE FROM duplicate_analysis_runs WHERE session_id = ?", (session["session_id"],))
        conn.execute("DELETE FROM version_group_items WHERE session_id = ?", (session["session_id"],))
        conn.execute("DELETE FROM version_groups WHERE session_id = ?", (session["session_id"],))
        conn.execute("DELETE FROM version_analysis_runs WHERE session_id = ?", (session["session_id"],))
        conn.execute("DELETE FROM search_chunks WHERE session_id = ?", (session["session_id"],))
        conn.execute("DELETE FROM search_index_runs WHERE session_id = ?", (session["session_id"],))
        conn.execute("DELETE FROM risk_findings WHERE session_id = ?", (session["session_id"],))
        conn.execute("DELETE FROM risk_analysis_runs WHERE session_id = ?", (session["session_id"],))
        conn.executemany(
            """
            INSERT INTO file_items (
              session_id, file_id, sha256, path, name, extension, size_bytes, mtime,
              source_root, text_status, risk_level, scan_status, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            [
                (
                    session["session_id"],
                    item["file_id"],
                    item["sha256"],
                    item["path"],
                    item["name"],
                    item["extension"],
                    item["size_bytes"],
                    item["mtime"],
                    item["source_root"],
                    item["text_status"],
                    item["risk_level"],
                    item.get("scan_status", "new"),
                    created_at,
                )
                for item in items
            ],
        )
        conn.execute("DELETE FROM scan_errors WHERE session_id = ?", (session["session_id"],))
        conn.executemany(
            """
            INSERT INTO scan_errors (session_id, path, error_code, error_message, created_at)
            VALUES (?, ?, ?, ?, ?)
            """,
            [
                (
                    session["session_id"],
                    error.get("path"),
                    error["error_code"],
                    error["error_message"],
                    created_at,
                )
                for error in errors
            ],
        )
        conn.commit()

    return get_scan_session(session["session_id"]) or session


def _session_from_row(row: sqlite3.Row) -> dict:
    performance = {
        "elapsed_ms": row["elapsed_ms"],
        "new_files": row["new_files"],
        "changed_files": row["changed_files"],
        "reused_fingerprints": row["reused_fingerprints"],
        "removed_files": row["removed_files"],
        "scan_error_count": row["scan_error_count"],
    }
    return {
        "session_id": row["session_id"],
        "status": row["status"],
        "scanner_version": row["scanner_version"],
        "dataset_root": row["dataset_root"],
        "source_roots": json.loads(row["source_roots_json"]),
        "source_mode": row["source_mode"],
        "device_id": row["device_id"],
        "started_at": row["started_at"],
        "completed_at": row["completed_at"],
        "stats": {
            "file_count": row["file_count"],
            "fingerprinted_files": row["fingerprinted_files"],
            "total_bytes": row["total_bytes"],
            "extension_counts": json.loads(row["extension_counts_json"]),
            "source_root_counts": json.loads(row["source_root_counts_json"]),
            "performance": performance,
        },
        "performance": performance,
        "storage": {
            "db_path": str(DB_PATH),
            "persisted": True,
        },
        "error_code": row["error_code"],
        "error_message": row["error_message"],
    }


def get_scan_session(session_id: str | None = None) -> dict | None:
    with connect() as conn:
        if session_id:
            row = conn.execute(
                "SELECT * FROM scan_sessions WHERE session_id = ?",
                (session_id,),
            ).fetchone()
        else:
            row = conn.execute(
                "SELECT * FROM scan_sessions ORDER BY created_at DESC LIMIT 1"
            ).fetchone()
    return _session_from_row(row) if row else None


def list_files(session_id: str | None = None) -> list[dict]:
    session = get_scan_session(session_id)
    if not session:
        return []
    with connect() as conn:
        rows = conn.execute(
            """
            SELECT file_id, sha256, path, name, extension, size_bytes, mtime,
                   source_root, text_status, risk_level, scan_status
            FROM file_items
            WHERE session_id = ?
            ORDER BY path
            """,
            (session["session_id"],),
        ).fetchall()
    return [dict(row) for row in rows]


def storage_summary() -> dict:
    with connect() as conn:
        sessions = conn.execute("SELECT COUNT(*) AS count FROM scan_sessions").fetchone()["count"]
        tasks = conn.execute("SELECT COUNT(*) AS count FROM scan_tasks").fetchone()["count"]
        files = conn.execute("SELECT COUNT(*) AS count FROM file_items").fetchone()["count"]
        errors = conn.execute("SELECT COUNT(*) AS count FROM scan_errors").fetchone()["count"]
        texts = conn.execute("SELECT COUNT(*) AS count FROM document_texts").fetchone()["count"]
        cache = conn.execute(
            "SELECT COUNT(*) AS count FROM text_cache WHERE text_status NOT IN ('unsupported', 'failed')"
        ).fetchone()["count"]
        latest = conn.execute(
            "SELECT * FROM scan_sessions ORDER BY created_at DESC LIMIT 1"
        ).fetchone()

    return {
        "db_path": str(DB_PATH),
        "session_count": sessions,
        "task_count": tasks,
        "file_item_count": files,
        "error_count": errors,
        "document_text_count": texts,
        "text_cache_count": cache,
        "latest_session": _session_from_row(latest) if latest else None,
    }


def get_text_cache(sha256: str) -> dict | None:
    with connect() as conn:
        row = conn.execute(
            """
            SELECT sha256, text_status, extractor, char_count, text_content, snippet,
                   error_code, error_message, updated_at
            FROM text_cache
            WHERE sha256 = ?
            """,
            (sha256,),
        ).fetchone()
    return dict(row) if row else None


def save_text_cache(sha256: str, result: dict) -> None:
    timestamp = now_iso()
    with connect() as conn:
        existing = conn.execute(
            "SELECT created_at FROM text_cache WHERE sha256 = ?",
            (sha256,),
        ).fetchone()
        created_at = existing["created_at"] if existing else timestamp
        conn.execute(
            """
            INSERT OR REPLACE INTO text_cache (
              sha256, text_status, extractor, char_count, text_content, snippet,
              error_code, error_message, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                sha256,
                result["text_status"],
                result["extractor"],
                result["char_count"],
                result["text_content"],
                result["snippet"],
                result.get("error_code"),
                result.get("error_message"),
                created_at,
                timestamp,
            ),
        )
        conn.commit()


def save_text_results(session_id: str, results: list[dict]) -> dict:
    created_at = now_iso()
    with connect() as conn:
        conn.execute("DELETE FROM document_texts WHERE session_id = ?", (session_id,))
        conn.executemany(
            """
            INSERT INTO document_texts (
              session_id, file_id, path, text_status, extractor, char_count,
              text_content, snippet, error_code, error_message, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            [
                (
                    session_id,
                    result["file_id"],
                    result["path"],
                    result["text_status"],
                    result["extractor"],
                    result["char_count"],
                    result["text_content"],
                    result["snippet"],
                    result.get("error_code"),
                    result.get("error_message"),
                    created_at,
                )
                for result in results
            ],
        )
        for result in results:
            conn.execute(
                """
                UPDATE file_items
                SET text_status = ?
                WHERE session_id = ? AND path = ?
                """,
                (result["text_status"], session_id, result["path"]),
            )
        conn.commit()
    return text_summary(session_id)


def list_text_results(session_id: str | None = None) -> list[dict]:
    session = get_scan_session(session_id)
    if not session:
        return []
    with connect() as conn:
        rows = conn.execute(
            """
            SELECT file_id, path, text_status, extractor, char_count, snippet,
                   error_code, error_message
            FROM document_texts
            WHERE session_id = ?
            ORDER BY path
            """,
            (session["session_id"],),
        ).fetchall()
    return [dict(row) for row in rows]


def list_text_documents(session_id: str | None = None) -> list[dict]:
    session = get_scan_session(session_id)
    if not session:
        return []
    with connect() as conn:
        rows = conn.execute(
            """
            SELECT dt.file_id, dt.path, fi.name, fi.sha256, dt.text_status,
                   dt.extractor, dt.char_count, dt.text_content, dt.snippet
            FROM document_texts dt
            LEFT JOIN file_items fi
              ON fi.session_id = dt.session_id AND fi.file_id = dt.file_id
            WHERE dt.session_id = ?
              AND dt.text_status NOT IN ('unsupported', 'failed', 'empty')
              AND dt.text_content <> ''
            ORDER BY dt.path
            """,
            (session["session_id"],),
        ).fetchall()
    return [dict(row) for row in rows]


def text_summary(session_id: str | None = None) -> dict:
    session = get_scan_session(session_id)
    if not session:
        return {
            "session_id": None,
            "total": 0,
            "status_counts": {},
            "extractor_counts": {},
            "cache": {
                "cache_hits": 0,
                "cache_records": 0,
            },
            "sample_texts": [],
        }

    rows = list_text_results(session["session_id"])
    status_counts: dict[str, int] = {}
    extractor_counts: dict[str, int] = {}
    for row in rows:
        status_counts[row["text_status"]] = status_counts.get(row["text_status"], 0) + 1
        extractor_counts[row["extractor"]] = extractor_counts.get(row["extractor"], 0) + 1

    with connect() as conn:
        cache_records = conn.execute(
            "SELECT COUNT(*) AS count FROM text_cache WHERE text_status NOT IN ('unsupported', 'failed')"
        ).fetchone()["count"]

    return {
        "session_id": session["session_id"],
        "total": len(rows),
        "status_counts": status_counts,
        "extractor_counts": extractor_counts,
        "cache": {
            "cache_hits": status_counts.get("cached", 0),
            "cache_records": cache_records,
        },
        "sample_texts": rows[:8],
    }


def save_duplicate_analysis(session_id: str, analysis: dict) -> dict:
    created_at = now_iso()
    groups = analysis.get("groups", [])

    def scoped_group_id(group: dict) -> str:
        return f"{session_id}:{group['group_id']}"

    with connect() as conn:
        existing = conn.execute(
            "SELECT group_id FROM duplicate_groups WHERE session_id = ?",
            (session_id,),
        ).fetchall()
        group_ids = [row["group_id"] for row in existing]
        if group_ids:
            conn.executemany(
                "DELETE FROM duplicate_group_items WHERE group_id = ?",
                [(group_id,) for group_id in group_ids],
            )
        conn.execute("DELETE FROM duplicate_groups WHERE session_id = ?", (session_id,))
        conn.execute(
            """
            INSERT OR REPLACE INTO duplicate_analysis_runs (
              session_id, status, policy_json, unsupported_image_count, created_at
            ) VALUES (?, ?, ?, ?, ?)
            """,
            (
                session_id,
                analysis.get("status", "completed"),
                json.dumps(analysis.get("policy", {}), ensure_ascii=False),
                analysis.get("unsupported_image_count", 0),
                created_at,
            ),
        )

        conn.executemany(
            """
            INSERT INTO duplicate_groups (
              group_id, session_id, group_type, title, reason, representative_path,
              member_count, duplicate_bytes, similarity, threshold, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            [
                (
                    scoped_group_id(group),
                    session_id,
                    group["group_type"],
                    group["title"],
                    group["reason"],
                    group["representative_path"],
                    group["member_count"],
                    group["duplicate_bytes"],
                    group.get("similarity"),
                    group.get("threshold"),
                    created_at,
                )
                for group in groups
            ],
        )

        item_rows = []
        for group in groups:
            stored_group_id = scoped_group_id(group)
            for item in group["items"]:
                item_rows.append(
                    (
                        stored_group_id,
                        session_id,
                        item["file_id"],
                        item["sha256"],
                        item["path"],
                        item["name"],
                        item["extension"],
                        item["size_bytes"],
                        item["role"],
                        created_at,
                    )
                )
        conn.executemany(
            """
            INSERT INTO duplicate_group_items (
              group_id, session_id, file_id, sha256, path, name, extension,
              size_bytes, role, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            item_rows,
        )
        conn.commit()

    return duplicate_summary(session_id, analysis.get("policy"))


def duplicate_summary(session_id: str | None = None, policy: dict | None = None) -> dict:
    session = get_scan_session(session_id)
    if not session:
        return {
            "session_id": None,
            "status": "not_started",
            "exact_duplicates": {"group_count": 0, "duplicate_file_count": 0, "reclaimable_bytes": 0},
            "near_images": {"group_count": 0, "file_count": 0, "threshold": policy.get("near_image_threshold") if policy else 0.82},
            "policy": policy or {},
            "unsupported_image_count": 0,
            "groups": [],
            "sample_groups": [],
        }

    with connect() as conn:
        run_row = conn.execute(
            """
            SELECT status, policy_json, unsupported_image_count, created_at
            FROM duplicate_analysis_runs
            WHERE session_id = ?
            """,
            (session["session_id"],),
        ).fetchone()
        group_rows = conn.execute(
            """
            SELECT group_id, group_type, title, reason, representative_path,
                   member_count, duplicate_bytes, similarity, threshold, created_at
            FROM duplicate_groups
            WHERE session_id = ?
            ORDER BY group_type, duplicate_bytes DESC, group_id
            """,
            (session["session_id"],),
        ).fetchall()
        item_rows = conn.execute(
            """
            SELECT group_id, file_id, sha256, path, name, extension, size_bytes, role
            FROM duplicate_group_items
            WHERE session_id = ?
            ORDER BY group_id, CASE role WHEN 'representative' THEN 0 ELSE 1 END, path
            """,
            (session["session_id"],),
        ).fetchall()

    items_by_group: dict[str, list[dict]] = {}
    for row in item_rows:
        items_by_group.setdefault(row["group_id"], []).append(dict(row))

    groups = []
    for row in group_rows:
        group = dict(row)
        group["items"] = items_by_group.get(row["group_id"], [])
        groups.append(group)

    exact_groups = [group for group in groups if group["group_type"] == "exact_sha256"]
    near_groups = [group for group in groups if group["group_type"] == "near_image"]
    analyzed_at = run_row["created_at"] if run_row else (group_rows[0]["created_at"] if group_rows else None)
    resolved_policy = policy or (json.loads(run_row["policy_json"]) if run_row else None) or {
        "exact_strategy": "sha256",
        "near_image_threshold": 0.82,
        "image_extensions": [".svg", ".png", ".jpg", ".jpeg", ".webp", ".heic"],
    }

    return {
        "session_id": session["session_id"],
        "status": run_row["status"] if run_row else ("completed" if groups else "not_started"),
        "analyzed_at": analyzed_at,
        "exact_duplicates": {
            "group_count": len(exact_groups),
            "duplicate_file_count": sum(max(group["member_count"] - 1, 0) for group in exact_groups),
            "reclaimable_bytes": sum(group["duplicate_bytes"] for group in exact_groups),
        },
        "near_images": {
            "group_count": len(near_groups),
            "file_count": sum(group["member_count"] for group in near_groups),
            "threshold": resolved_policy["near_image_threshold"],
        },
        "policy": resolved_policy,
        "unsupported_image_count": run_row["unsupported_image_count"] if run_row else 0,
        "groups": groups,
        "sample_groups": groups[:6],
    }


def save_version_analysis(session_id: str, analysis: dict) -> dict:
    created_at = now_iso()
    groups = analysis.get("groups", [])

    def scoped_group_id(group: dict) -> str:
        return f"{session_id}:{group['group_id']}"

    with connect() as conn:
        existing = conn.execute(
            "SELECT group_id FROM version_groups WHERE session_id = ?",
            (session_id,),
        ).fetchall()
        group_ids = [row["group_id"] for row in existing]
        if group_ids:
            conn.executemany(
                "DELETE FROM version_group_items WHERE group_id = ?",
                [(group_id,) for group_id in group_ids],
            )
        conn.execute("DELETE FROM version_groups WHERE session_id = ?", (session_id,))
        conn.execute(
            """
            INSERT OR REPLACE INTO version_analysis_runs (
              session_id, status, policy_json, created_at
            ) VALUES (?, ?, ?, ?)
            """,
            (
                session_id,
                analysis.get("status", "completed"),
                json.dumps(analysis.get("policy", {}), ensure_ascii=False),
                created_at,
            ),
        )

        conn.executemany(
            """
            INSERT INTO version_groups (
              group_id, session_id, title, reason, representative_path,
              member_count, recommended_path, confidence, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            [
                (
                    scoped_group_id(group),
                    session_id,
                    group["title"],
                    group["reason"],
                    group["representative_path"],
                    group["member_count"],
                    group["recommended_path"],
                    group["confidence"],
                    created_at,
                )
                for group in groups
            ],
        )

        item_rows = []
        for group in groups:
            stored_group_id = scoped_group_id(group)
            for item in group["items"]:
                item_rows.append(
                    (
                        stored_group_id,
                        session_id,
                        item["file_id"],
                        item["sha256"],
                        item["path"],
                        item["name"],
                        item["extension"],
                        item["size_bytes"],
                        item["mtime"],
                        item["role"],
                        item["version_label"],
                        json.dumps(item.get("evidence", {}), ensure_ascii=False),
                        created_at,
                    )
                )
        conn.executemany(
            """
            INSERT INTO version_group_items (
              group_id, session_id, file_id, sha256, path, name, extension,
              size_bytes, mtime, role, version_label, evidence_json, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            item_rows,
        )
        conn.commit()

    return version_summary(session_id, analysis.get("policy"))


def version_summary(session_id: str | None = None, policy: dict | None = None) -> dict:
    session = get_scan_session(session_id)
    if not session:
        return {
            "session_id": None,
            "status": "not_started",
            "group_count": 0,
            "conflict_file_count": 0,
            "recommended_count": 0,
            "policy": policy or {},
            "groups": [],
            "sample_groups": [],
        }

    with connect() as conn:
        run_row = conn.execute(
            """
            SELECT status, policy_json, created_at
            FROM version_analysis_runs
            WHERE session_id = ?
            """,
            (session["session_id"],),
        ).fetchone()
        group_rows = conn.execute(
            """
            SELECT group_id, title, reason, representative_path, member_count,
                   recommended_path, confidence, created_at
            FROM version_groups
            WHERE session_id = ?
            ORDER BY confidence DESC, group_id
            """,
            (session["session_id"],),
        ).fetchall()
        item_rows = conn.execute(
            """
            SELECT group_id, file_id, sha256, path, name, extension, size_bytes,
                   mtime, role, version_label, evidence_json
            FROM version_group_items
            WHERE session_id = ?
            ORDER BY group_id, CASE role WHEN 'recommended' THEN 0 WHEN 'older_version' THEN 1 ELSE 2 END, path
            """,
            (session["session_id"],),
        ).fetchall()

    items_by_group: dict[str, list[dict]] = {}
    for row in item_rows:
        item = dict(row)
        item["evidence"] = json.loads(item.pop("evidence_json"))
        items_by_group.setdefault(row["group_id"], []).append(item)

    groups = []
    for row in group_rows:
        group = dict(row)
        group["items"] = items_by_group.get(row["group_id"], [])
        groups.append(group)

    resolved_policy = policy or (json.loads(run_row["policy_json"]) if run_row else None) or {
        "name_strategy": "normalized_filename_similarity",
        "version_tokens": ["final-v2", "v2", "最终版", "提交版", "草稿"],
        "min_group_size": 2,
    }

    return {
        "session_id": session["session_id"],
        "status": run_row["status"] if run_row else ("completed" if groups else "not_started"),
        "analyzed_at": run_row["created_at"] if run_row else (group_rows[0]["created_at"] if group_rows else None),
        "group_count": len(groups),
        "conflict_file_count": sum(group["member_count"] for group in groups),
        "recommended_count": sum(1 for group in groups if group["recommended_path"]),
        "policy": resolved_policy,
        "groups": groups,
        "sample_groups": groups[:6],
    }


def save_search_index(session_id: str, index: dict) -> dict:
    created_at = now_iso()
    chunks = index.get("chunks", [])
    with connect() as conn:
        conn.execute("DELETE FROM search_chunks WHERE session_id = ?", (session_id,))
        conn.execute(
            """
            INSERT OR REPLACE INTO search_index_runs (
              session_id, status, model_name, chunk_count, searchable_file_count,
              index_path, error_code, error_message, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                session_id,
                index.get("status", "completed"),
                index.get("model_name", ""),
                index.get("chunk_count", len(chunks)),
                index.get("searchable_file_count", 0),
                index.get("index_path"),
                index.get("error_code"),
                index.get("error_message"),
                created_at,
            ),
        )
        conn.executemany(
            """
            INSERT INTO search_chunks (
              session_id, chunk_id, vector_position, file_id, path, name,
              chunk_index, snippet, char_count, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            [
                (
                    session_id,
                    chunk["chunk_id"],
                    chunk["vector_position"],
                    chunk["file_id"],
                    chunk["path"],
                    chunk["name"],
                    chunk["chunk_index"],
                    chunk["snippet"],
                    chunk["char_count"],
                    created_at,
                )
                for chunk in chunks
            ],
        )
        conn.commit()
    return search_summary(session_id)


def save_search_index_status(session_id: str, status: dict) -> dict:
    created_at = now_iso()
    with connect() as conn:
        conn.execute("DELETE FROM search_chunks WHERE session_id = ?", (session_id,))
        conn.execute(
            """
            INSERT OR REPLACE INTO search_index_runs (
              session_id, status, model_name, chunk_count, searchable_file_count,
              index_path, error_code, error_message, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                session_id,
                status.get("status", "failed"),
                status.get("model_name", ""),
                status.get("chunk_count", 0),
                status.get("searchable_file_count", 0),
                status.get("index_path"),
                status.get("error_code"),
                status.get("error_message"),
                created_at,
            ),
        )
        conn.commit()
    return search_summary(session_id)


def search_summary(session_id: str | None = None) -> dict:
    session = get_scan_session(session_id)
    if not session:
        return {
            "session_id": None,
            "status": "not_started",
            "model_name": "",
            "chunk_count": 0,
            "searchable_file_count": 0,
            "index_path": None,
            "error_code": None,
            "error_message": None,
            "sample_chunks": [],
        }

    with connect() as conn:
        run_row = conn.execute(
            """
            SELECT status, model_name, chunk_count, searchable_file_count,
                   index_path, error_code, error_message, created_at
            FROM search_index_runs
            WHERE session_id = ?
            """,
            (session["session_id"],),
        ).fetchone()
        chunk_rows = conn.execute(
            """
            SELECT chunk_id, vector_position, file_id, path, name, chunk_index,
                   snippet, char_count
            FROM search_chunks
            WHERE session_id = ?
            ORDER BY vector_position
            LIMIT 6
            """,
            (session["session_id"],),
        ).fetchall()

    if not run_row:
        return {
            "session_id": session["session_id"],
            "status": "not_started",
            "model_name": "",
            "chunk_count": 0,
            "searchable_file_count": 0,
            "index_path": None,
            "error_code": None,
            "error_message": None,
            "sample_chunks": [],
        }

    return {
        "session_id": session["session_id"],
        "status": run_row["status"],
        "model_name": run_row["model_name"],
        "chunk_count": run_row["chunk_count"],
        "searchable_file_count": run_row["searchable_file_count"],
        "index_path": run_row["index_path"],
        "error_code": run_row["error_code"],
        "error_message": run_row["error_message"],
        "indexed_at": run_row["created_at"],
        "sample_chunks": [dict(row) for row in chunk_rows],
    }


def list_search_chunks(session_id: str | None = None) -> list[dict]:
    session = get_scan_session(session_id)
    if not session:
        return []
    with connect() as conn:
        rows = conn.execute(
            """
            SELECT chunk_id, vector_position, file_id, path, name, chunk_index,
                   snippet, char_count
            FROM search_chunks
            WHERE session_id = ?
            ORDER BY vector_position
            """,
            (session["session_id"],),
        ).fetchall()
    return [dict(row) for row in rows]


def recommended_version_paths(session_id: str | None = None) -> set[str]:
    session = get_scan_session(session_id)
    if not session:
        return set()
    with connect() as conn:
        rows = conn.execute(
            """
            SELECT recommended_path
            FROM version_groups
            WHERE session_id = ? AND recommended_path <> ''
            """,
            (session["session_id"],),
        ).fetchall()
    return {row["recommended_path"] for row in rows}


def _risk_rank(level: str) -> int:
    return {"low": 0, "medium": 1, "high": 2}.get(level, 0)


def save_risk_analysis(session_id: str, analysis: dict) -> dict:
    created_at = now_iso()
    findings = analysis.get("findings", [])
    high_paths = {finding["path"] for finding in findings if finding["risk_level"] == "high"}
    medium_paths = {
        finding["path"]
        for finding in findings
        if finding["risk_level"] == "medium" and finding["path"] not in high_paths
    }

    with connect() as conn:
        conn.execute("DELETE FROM risk_findings WHERE session_id = ?", (session_id,))
        conn.execute("DELETE FROM risk_analysis_runs WHERE session_id = ?", (session_id,))
        conn.execute(
            """
            INSERT INTO risk_analysis_runs (
              session_id, status, rule_version, detectors_json, high_count,
              medium_count, risk_file_count, finding_count, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                session_id,
                analysis.get("status", "completed"),
                analysis.get("rule_version", ""),
                json.dumps(analysis.get("detectors", {}), ensure_ascii=False),
                len(high_paths),
                len(medium_paths),
                len(high_paths | medium_paths),
                len(findings),
                created_at,
            ),
        )
        conn.executemany(
            """
            INSERT INTO risk_findings (
              session_id, file_id, path, name, risk_type, risk_level,
              masked_value, snippet, detector, confidence, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            [
                (
                    session_id,
                    finding["file_id"],
                    finding["path"],
                    finding["name"],
                    finding["risk_type"],
                    finding["risk_level"],
                    finding["masked_value"],
                    finding["snippet"],
                    finding["detector"],
                    finding["confidence"],
                    created_at,
                )
                for finding in findings
            ],
        )
        conn.execute(
            "UPDATE file_items SET risk_level = 'low' WHERE session_id = ?",
            (session_id,),
        )
        for path in medium_paths:
            conn.execute(
                "UPDATE file_items SET risk_level = 'medium' WHERE session_id = ? AND path = ?",
                (session_id, path),
            )
        for path in high_paths:
            conn.execute(
                "UPDATE file_items SET risk_level = 'high' WHERE session_id = ? AND path = ?",
                (session_id, path),
            )
        conn.commit()
    return risk_summary(session_id)


def risk_summary(session_id: str | None = None) -> dict:
    session = get_scan_session(session_id)
    if not session:
        return {
            "session_id": None,
            "status": "not_started",
            "rule_version": "",
            "detectors": {},
            "high_count": 0,
            "medium_count": 0,
            "risk_file_count": 0,
            "finding_count": 0,
            "findings": [],
            "sample_findings": [],
        }

    with connect() as conn:
        run_row = conn.execute(
            """
            SELECT status, rule_version, detectors_json, high_count, medium_count,
                   risk_file_count, finding_count, created_at
            FROM risk_analysis_runs
            WHERE session_id = ?
            """,
            (session["session_id"],),
        ).fetchone()
        rows = conn.execute(
            """
            SELECT file_id, path, name, risk_type, risk_level, masked_value,
                   snippet, detector, confidence
            FROM risk_findings
            WHERE session_id = ?
            ORDER BY CASE risk_level WHEN 'high' THEN 0 WHEN 'medium' THEN 1 ELSE 2 END,
                     path, risk_type
            """,
            (session["session_id"],),
        ).fetchall()

    findings = [dict(row) for row in rows]
    if not run_row:
        return {
            "session_id": session["session_id"],
            "status": "not_started",
            "rule_version": "",
            "detectors": {},
            "high_count": 0,
            "medium_count": 0,
            "risk_file_count": 0,
            "finding_count": 0,
            "findings": [],
            "sample_findings": [],
        }

    return {
        "session_id": session["session_id"],
        "status": run_row["status"],
        "rule_version": run_row["rule_version"],
        "detectors": json.loads(run_row["detectors_json"]),
        "high_count": run_row["high_count"],
        "medium_count": run_row["medium_count"],
        "risk_file_count": run_row["risk_file_count"],
        "finding_count": run_row["finding_count"],
        "analyzed_at": run_row["created_at"],
        "findings": findings,
        "sample_findings": findings[:8],
    }


def performance_summary(session_id: str | None = None) -> dict:
    session = get_scan_session(session_id)
    if not session:
        return {
            "session_id": None,
            "status": "not_started",
            "incremental_scan": {
                "elapsed_ms": 0,
                "new_files": 0,
                "changed_files": 0,
                "reused_fingerprints": 0,
                "removed_files": 0,
                "scan_error_count": 0,
                "reuse_rate": 0,
            },
            "cache": {
                "cache_hits": 0,
                "cache_records": 0,
                "cache_hit_rate": 0,
            },
            "exceptions": {
                "scan_errors": 0,
                "recent_errors": [],
            },
            "search_index": search_summary(None),
        }

    with connect() as conn:
        error_rows = conn.execute(
            """
            SELECT path, error_code, error_message, created_at
            FROM scan_errors
            WHERE session_id = ?
            ORDER BY created_at DESC, id DESC
            LIMIT 6
            """,
            (session["session_id"],),
        ).fetchall()
        scan_error_count = conn.execute(
            "SELECT COUNT(*) AS count FROM scan_errors WHERE session_id = ?",
            (session["session_id"],),
        ).fetchone()["count"]

    text = text_summary(session["session_id"])
    cache_hits = text["cache"]["cache_hits"]
    total_text_rows = text["total"]
    scanned_files = session["stats"]["file_count"]
    reused = session["performance"]["reused_fingerprints"]

    return {
        "session_id": session["session_id"],
        "status": "completed",
        "incremental_scan": {
            **session["performance"],
            "reuse_rate": round(reused / scanned_files, 3) if scanned_files else 0,
        },
        "cache": {
            "cache_hits": cache_hits,
            "cache_records": text["cache"]["cache_records"],
            "cache_hit_rate": round(cache_hits / total_text_rows, 3) if total_text_rows else 0,
        },
        "exceptions": {
            "scan_errors": scan_error_count,
            "recent_errors": [dict(row) for row in error_rows],
        },
        "search_index": search_summary(session["session_id"]),
    }
