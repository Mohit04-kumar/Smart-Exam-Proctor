from __future__ import annotations

import json
import sqlite3
from contextlib import closing
from datetime import datetime
from pathlib import Path
from typing import Any

from werkzeug.security import check_password_hash, generate_password_hash


BASE_DIR = Path(__file__).resolve().parent
DATABASE_DIR = BASE_DIR / "database"
DATABASE_PATH = DATABASE_DIR / "proctoring.db"


def utc_now() -> str:
    return datetime.utcnow().isoformat(timespec="seconds")


def get_db_connection() -> sqlite3.Connection:
    DATABASE_DIR.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DATABASE_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db() -> None:
    DATABASE_DIR.mkdir(parents=True, exist_ok=True)
    with closing(get_db_connection()) as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT NOT NULL UNIQUE,
                roll_number TEXT UNIQUE,
                password_hash TEXT NOT NULL,
                role TEXT NOT NULL CHECK(role IN ('admin', 'student')),
                full_name TEXT NOT NULL,
                email TEXT,
                face_encoding_json TEXT,
                image_path TEXT,
                verification_status TEXT NOT NULL DEFAULT 'pending',
                warning_count INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS exams (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                title TEXT NOT NULL,
                started_at TEXT NOT NULL,
                submitted_at TEXT,
                duration_seconds INTEGER NOT NULL,
                total_questions INTEGER NOT NULL DEFAULT 0,
                correct_answers INTEGER NOT NULL DEFAULT 0,
                score_percent REAL NOT NULL DEFAULT 0,
                cheating_score REAL NOT NULL DEFAULT 0,
                status TEXT NOT NULL DEFAULT 'in_progress',
                answers_json TEXT NOT NULL DEFAULT '{}',
                FOREIGN KEY(user_id) REFERENCES users(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS cheating_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                exam_id INTEGER,
                event_type TEXT NOT NULL,
                severity TEXT NOT NULL,
                confidence REAL NOT NULL DEFAULT 0,
                message TEXT NOT NULL,
                timestamp TEXT NOT NULL,
                screenshot_path TEXT,
                metadata_json TEXT NOT NULL DEFAULT '{}',
                risk_score REAL NOT NULL DEFAULT 0,
                warning_level INTEGER NOT NULL DEFAULT 1,
                score_delta REAL NOT NULL DEFAULT 0,
                FOREIGN KEY(user_id) REFERENCES users(id) ON DELETE CASCADE,
                FOREIGN KEY(exam_id) REFERENCES exams(id) ON DELETE SET NULL
            );

            CREATE TABLE IF NOT EXISTS screenshots (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                exam_id INTEGER,
                path TEXT NOT NULL,
                reason TEXT NOT NULL,
                timestamp TEXT NOT NULL,
                FOREIGN KEY(user_id) REFERENCES users(id) ON DELETE CASCADE,
                FOREIGN KEY(exam_id) REFERENCES exams(id) ON DELETE SET NULL
            );

            CREATE TABLE IF NOT EXISTS activity_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                exam_id INTEGER,
                activity TEXT NOT NULL,
                timestamp TEXT NOT NULL,
                metadata_json TEXT NOT NULL DEFAULT '{}',
                confidence_score REAL NOT NULL DEFAULT 0,
                remarks TEXT,
                FOREIGN KEY(user_id) REFERENCES users(id) ON DELETE CASCADE,
                FOREIGN KEY(exam_id) REFERENCES exams(id) ON DELETE SET NULL
            );
            """
        )
        _ensure_column(conn, "users", "face_encoding_json", "TEXT")
        _ensure_column(conn, "users", "roll_number", "TEXT")
        _ensure_column(conn, "users", "image_path", "TEXT")
        _ensure_column(conn, "users", "verification_status", "TEXT NOT NULL DEFAULT 'pending'")
        _ensure_column(conn, "users", "warning_count", "INTEGER NOT NULL DEFAULT 0")
        _ensure_column(conn, "activity_logs", "confidence_score", "REAL NOT NULL DEFAULT 0")
        _ensure_column(conn, "activity_logs", "remarks", "TEXT")
        conn.execute("UPDATE users SET roll_number = username WHERE roll_number IS NULL OR roll_number = ''")
        _ensure_column(conn, "cheating_logs", "risk_score", "REAL NOT NULL DEFAULT 0")
        _ensure_column(conn, "cheating_logs", "warning_level", "INTEGER NOT NULL DEFAULT 1")
        _ensure_column(conn, "cheating_logs", "score_delta", "REAL NOT NULL DEFAULT 0")
        conn.commit()
    seed_default_users()


def seed_default_users() -> None:
    defaults = [
        {
            "username": "admin",
            "password": "admin123",
            "role": "admin",
            "full_name": "System Administrator",
            "email": "admin@example.com",
        },
        {
            "username": "student",
            "password": "student123",
            "role": "student",
            "full_name": "Demo Student",
            "email": "student@example.com",
        },
    ]
    with closing(get_db_connection()) as conn:
        for user in defaults:
            existing = conn.execute(
                "SELECT id FROM users WHERE username = ?", (user["username"],)
            ).fetchone()
            if existing:
                continue
            conn.execute(
                """
                INSERT INTO users (username, password_hash, role, full_name, email, created_at)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    user["username"],
                    generate_password_hash(user["password"]),
                    user["role"],
                    user["full_name"],
                    user["email"],
                    utc_now(),
                ),
            )
        conn.commit()


def create_user(
    username: str, password: str, role: str, full_name: str, email: str | None = None
) -> int:
    with closing(get_db_connection()) as conn:
        cursor = conn.execute(
            """
            INSERT INTO users (username, password_hash, role, full_name, email, created_at)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                username,
                generate_password_hash(password),
                role,
                full_name,
                email,
                utc_now(),
            ),
        )
        conn.commit()
        return int(cursor.lastrowid)


def verify_user(username: str, password: str, role: str | None = None) -> dict[str, Any] | None:
    with closing(get_db_connection()) as conn:
        user = conn.execute("SELECT * FROM users WHERE username = ?", (username,)).fetchone()
    if not user:
        return None
    if role and user["role"] != role:
        return None
    if not check_password_hash(user["password_hash"], password):
        return None
    return dict(user)


def get_user(user_id: int) -> dict[str, Any] | None:
    with closing(get_db_connection()) as conn:
        row = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
    return dict(row) if row else None


def get_user_face_encoding(user_id: int) -> list[float] | None:
    with closing(get_db_connection()) as conn:
        row = conn.execute(
            "SELECT face_encoding_json FROM users WHERE id = ?", (user_id,)
        ).fetchone()
    if not row or not row["face_encoding_json"]:
        return None
    return json.loads(row["face_encoding_json"])


def update_user_face_encoding(user_id: int, encoding: list[float]) -> None:
    with closing(get_db_connection()) as conn:
        conn.execute(
            "UPDATE users SET face_encoding_json = ? WHERE id = ?",
            (json.dumps(encoding), user_id),
        )
        conn.commit()


def list_candidates() -> list[dict[str, Any]]:
    with closing(get_db_connection()) as conn:
        rows = conn.execute(
            """
            SELECT
                u.id,
                u.username,
                u.full_name,
                u.email,
                COUNT(e.id) AS exams_taken,
                COALESCE(AVG(e.score_percent), 0) AS avg_score,
                COALESCE(MAX(e.cheating_score), 0) AS max_cheating_score,
                MAX(e.started_at) AS last_exam_at
            FROM users u
            LEFT JOIN exams e ON e.user_id = u.id
            WHERE u.role = 'student'
            GROUP BY u.id
            ORDER BY u.full_name
            """
        ).fetchall()
    return [dict(row) for row in rows]


def create_exam_record(
    user_id: int, title: str, duration_seconds: int, total_questions: int
) -> int:
    with closing(get_db_connection()) as conn:
        cursor = conn.execute(
            """
            INSERT INTO exams (user_id, title, started_at, duration_seconds, total_questions)
            VALUES (?, ?, ?, ?, ?)
            """,
            (user_id, title, utc_now(), duration_seconds, total_questions),
        )
        conn.commit()
        return int(cursor.lastrowid)


def get_exam(exam_id: int) -> dict[str, Any] | None:
    with closing(get_db_connection()) as conn:
        row = conn.execute(
            """
            SELECT e.*, u.full_name, u.username
            FROM exams e
            JOIN users u ON u.id = e.user_id
            WHERE e.id = ?
            """,
            (exam_id,),
        ).fetchone()
    return dict(row) if row else None


def update_exam_record(
    exam_id: int,
    answers: dict[str, str],
    correct_answers: int,
    score_percent: float,
    cheating_score: float,
    status: str = "submitted",
) -> None:
    with closing(get_db_connection()) as conn:
        conn.execute(
            """
            UPDATE exams
            SET submitted_at = ?,
                answers_json = ?,
                correct_answers = ?,
                score_percent = ?,
                cheating_score = ?,
                status = ?
            WHERE id = ?
            """,
            (
                utc_now(),
                json.dumps(answers),
                correct_answers,
                score_percent,
                cheating_score,
                status,
                exam_id,
            ),
        )
        conn.commit()


def update_exam_cheating_score(exam_id: int, cheating_score: float) -> None:
    with closing(get_db_connection()) as conn:
        conn.execute(
            "UPDATE exams SET cheating_score = MAX(cheating_score, ?) WHERE id = ?",
            (cheating_score, exam_id),
        )
        conn.commit()


def get_exam_history(user_id: int | None = None, limit: int = 50) -> list[dict[str, Any]]:
    params: tuple[Any, ...]
    where = ""
    if user_id is not None:
        where = "WHERE e.user_id = ?"
        params = (user_id, limit)
    else:
        params = (limit,)
    with closing(get_db_connection()) as conn:
        rows = conn.execute(
            f"""
            SELECT e.*, u.full_name, u.username
            FROM exams e
            JOIN users u ON u.id = e.user_id
            {where}
            ORDER BY e.started_at DESC
            LIMIT ?
            """,
            params,
        ).fetchall()
    return [dict(row) for row in rows]


def log_cheating_event(
    user_id: int,
    exam_id: int | None,
    event_type: str,
    severity: str,
    confidence: float,
    message: str,
    screenshot_path: str | None = None,
    metadata: dict[str, Any] | None = None,
    risk_score: float = 0.0,
    warning_level: int = 1,
    score_delta: float = 0.0,
) -> int:
    with closing(get_db_connection()) as conn:
        cursor = conn.execute(
            """
            INSERT INTO cheating_logs (
                user_id, exam_id, event_type, severity, confidence,
                message, timestamp, screenshot_path, metadata_json,
                risk_score, warning_level, score_delta
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                user_id,
                exam_id,
                event_type,
                severity,
                confidence,
                message,
                utc_now(),
                screenshot_path,
                json.dumps(metadata or {}),
                risk_score,
                warning_level,
                score_delta,
            ),
        )
        conn.commit()
        return int(cursor.lastrowid)


def save_screenshot_record(
    user_id: int, exam_id: int | None, path: str, reason: str
) -> int:
    with closing(get_db_connection()) as conn:
        cursor = conn.execute(
            """
            INSERT INTO screenshots (user_id, exam_id, path, reason, timestamp)
            VALUES (?, ?, ?, ?, ?)
            """,
            (user_id, exam_id, path, reason, utc_now()),
        )
        conn.commit()
        return int(cursor.lastrowid)


def log_activity(
    user_id: int,
    activity: str,
    exam_id: int | None = None,
    metadata: dict[str, Any] | None = None,
    confidence_score: float = 0.0,
    remarks: str | None = None,
) -> None:
    with closing(get_db_connection()) as conn:
        conn.execute(
            """
            INSERT INTO activity_logs (
                user_id, exam_id, activity, timestamp, metadata_json, confidence_score, remarks
            )
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (user_id, exam_id, activity, utc_now(), json.dumps(metadata or {}), confidence_score, remarks),
        )
        conn.commit()


def list_cheating_logs(
    user_id: int | None = None, exam_id: int | None = None, limit: int = 100
) -> list[dict[str, Any]]:
    filters = []
    params: list[Any] = []
    if user_id is not None:
        filters.append("l.user_id = ?")
        params.append(user_id)
    if exam_id is not None:
        filters.append("l.exam_id = ?")
        params.append(exam_id)
    where = f"WHERE {' AND '.join(filters)}" if filters else ""
    params.append(limit)
    with closing(get_db_connection()) as conn:
        rows = conn.execute(
            f"""
            SELECT l.*, u.full_name, u.username, e.title
            FROM cheating_logs l
            JOIN users u ON u.id = l.user_id
            LEFT JOIN exams e ON e.id = l.exam_id
            {where}
            ORDER BY l.timestamp DESC
            LIMIT ?
            """,
            tuple(params),
        ).fetchall()
    return [dict(row) for row in rows]


def list_activity_logs(
    user_id: int | None = None, exam_id: int | None = None, limit: int = 100
) -> list[dict[str, Any]]:
    filters = []
    params: list[Any] = []
    if user_id is not None:
        filters.append("a.user_id = ?")
        params.append(user_id)
    if exam_id is not None:
        filters.append("a.exam_id = ?")
        params.append(exam_id)
    where = f"WHERE {' AND '.join(filters)}" if filters else ""
    params.append(limit)
    with closing(get_db_connection()) as conn:
        rows = conn.execute(
            f"""
            SELECT a.*, u.full_name, u.username
            FROM activity_logs a
            JOIN users u ON u.id = a.user_id
            {where}
            ORDER BY a.timestamp DESC
            LIMIT ?
            """,
            tuple(params),
        ).fetchall()
    return [dict(row) for row in rows]


def get_dashboard_metrics() -> dict[str, Any]:
    with closing(get_db_connection()) as conn:
        totals = conn.execute(
            """
            SELECT
                (SELECT COUNT(*) FROM users WHERE role = 'student') AS candidates,
                (SELECT COUNT(*) FROM exams) AS exams,
                (SELECT COUNT(*) FROM cheating_logs) AS warnings,
                (SELECT COUNT(*) FROM screenshots) AS screenshots,
                (SELECT COALESCE(AVG(cheating_score), 0) FROM exams) AS avg_risk
            """
        ).fetchone()
        severity_rows = conn.execute(
            """
            SELECT severity, COUNT(*) AS count
            FROM cheating_logs
            GROUP BY severity
            """
        ).fetchall()
        event_rows = conn.execute(
            """
            SELECT event_type, COUNT(*) AS count
            FROM cheating_logs
            GROUP BY event_type
            ORDER BY count DESC
            LIMIT 8
            """
        ).fetchall()
        score_rows = conn.execute(
            """
            SELECT started_at, score_percent, cheating_score
            FROM exams
            ORDER BY started_at DESC
            LIMIT 12
            """
        ).fetchall()
    return {
        "totals": dict(totals),
        "severity": [dict(row) for row in severity_rows],
        "events": [dict(row) for row in event_rows],
        "scores": [dict(row) for row in reversed(score_rows)],
    }


def _ensure_column(conn: sqlite3.Connection, table: str, column: str, definition: str) -> None:
    columns = conn.execute(f"PRAGMA table_info({table})").fetchall()
    if any(row["name"] == column for row in columns):
        return
    conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} {definition}")
