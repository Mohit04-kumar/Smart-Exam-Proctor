from __future__ import annotations

import json
import shutil
from pathlib import Path

from flask import Flask
from sqlalchemy import text

from app.extensions import db
from app.models import ExamTemplate, User, utc_now


DEFAULT_QUESTIONS = [
    {
        "id": "q1",
        "text": "Which Python library is primarily used for real-time computer vision?",
        "options": ["Pandas", "OpenCV", "Flask", "SQLite"],
        "correct_answer": "OpenCV",
    },
    {
        "id": "q2",
        "text": "What does a high AI risk score indicate?",
        "options": [
            "Excellent network speed",
            "Higher likelihood of suspicious proctoring events",
            "More questions answered correctly",
            "Lower webcam resolution",
        ],
        "correct_answer": "Higher likelihood of suspicious proctoring events",
    },
    {
        "id": "q3",
        "text": "Which HTTP method is most suitable for submitting exam answers?",
        "options": ["GET", "POST", "TRACE", "OPTIONS"],
        "correct_answer": "POST",
    },
    {
        "id": "q4",
        "text": "Which database is used by default for local persistence?",
        "options": ["MongoDB", "SQLite", "Redis", "Cassandra"],
        "correct_answer": "SQLite",
    },
    {
        "id": "q5",
        "text": "YOLOv8 is commonly used for which AI task?",
        "options": ["Object detection", "Password hashing", "SQL migrations", "CSS compilation"],
        "correct_answer": "Object detection",
    },
    {
        "id": "q6",
        "text": "What browser event often indicates a candidate left the exam tab?",
        "options": ["visibilitychange", "mouseover", "DOMContentLoaded", "resize"],
        "correct_answer": "visibilitychange",
    },
    {
        "id": "q7",
        "text": "MediaPipe Face Mesh is useful for detecting which behavior?",
        "options": [
            "Head pose and facial landmarks",
            "Database backups",
            "Email delivery",
            "Payment processing",
        ],
        "correct_answer": "Head pose and facial landmarks",
    },
    {
        "id": "q8",
        "text": "Why are screenshots stored during suspicious events?",
        "options": [
            "To replace answer sheets",
            "To provide audit evidence for review",
            "To speed up Flask routing",
            "To train Bootstrap components",
        ],
        "correct_answer": "To provide audit evidence for review",
    },
]


SQLITE_ALTER_COLUMNS = {
    "users": {
        "roll_number": "TEXT",
        "phone_number": "TEXT",
        "email_verified": "INTEGER NOT NULL DEFAULT 0",
        "profile_image": "TEXT",
        "pre_exam_image": "TEXT",
        "face_encoding_json": "TEXT",
        "pre_exam_encoding_json": "TEXT",
        "image_path": "TEXT",
        "verification_status": "TEXT NOT NULL DEFAULT 'pending'",
        "warning_count": "INTEGER NOT NULL DEFAULT 0",
        "status": "TEXT NOT NULL DEFAULT 'active'",
        "last_login_at": "TEXT",
        "updated_at": "TEXT",
        "reset_token_hash": "TEXT",
        "reset_token_expires": "TEXT",
        "verification_token_hash": "TEXT",
        "verification_token_expires": "TEXT",
        "gaze_calibration_json": "TEXT",
    },
    "exams": {
        "template_id": "INTEGER",
        "device_check_passed": "INTEGER NOT NULL DEFAULT 0",
        "browser_info": "TEXT",
        "microphone_noise_score": "REAL NOT NULL DEFAULT 0",
    },
    "cheating_logs": {
        "risk_score": "REAL NOT NULL DEFAULT 0",
        "warning_level": "INTEGER NOT NULL DEFAULT 1",
        "score_delta": "REAL NOT NULL DEFAULT 0",
    },
    "activity_logs": {
        "confidence_score": "REAL NOT NULL DEFAULT 0",
        "remarks": "TEXT",
    },
}


def ensure_schema(app: Flask) -> None:
    """Patch legacy SQLite tables so SQLAlchemy models can use new columns."""

    if not app.config["SQLALCHEMY_DATABASE_URI"].startswith("sqlite:///"):
        return

    existing_tables = _sqlite_tables()
    for table, columns in SQLITE_ALTER_COLUMNS.items():
        if table not in existing_tables:
            continue
        existing_columns = _sqlite_columns(table)
        for column, definition in columns.items():
            if column in existing_columns:
                continue
            db.session.execute(text(f"ALTER TABLE {table} ADD COLUMN {column} {definition}"))

    db.session.execute(text("UPDATE users SET status = 'active' WHERE status IS NULL OR status = ''"))
    db.session.execute(text("UPDATE users SET roll_number = username WHERE roll_number IS NULL OR roll_number = ''"))
    db.session.execute(
        text("UPDATE users SET verification_status = 'pending' WHERE verification_status IS NULL OR verification_status = ''")
    )
    db.session.execute(
        text(
            "UPDATE users SET email_verified = 1 "
            "WHERE email_verified = 0 AND username IN ('admin', 'student')"
        )
    )
    db.session.commit()


def seed_default_data(app: Flask) -> None:
    if User.query.filter_by(username=app.config["DEFAULT_ADMIN_USERNAME"]).first() is None:
        admin = User(
            username=app.config["DEFAULT_ADMIN_USERNAME"],
            roll_number=app.config["DEFAULT_ADMIN_USERNAME"],
            role="admin",
            full_name="System Administrator",
            phone_number="",
            email="admin@example.com",
            email_verified=True,
            status="active",
            created_at=utc_now(),
        )
        admin.set_password(app.config["DEFAULT_ADMIN_PASSWORD"])
        db.session.add(admin)

    if User.query.filter_by(username=app.config["DEFAULT_STUDENT_USERNAME"]).first() is None:
        student = User(
            username=app.config["DEFAULT_STUDENT_USERNAME"],
            roll_number=app.config["DEFAULT_STUDENT_USERNAME"],
            role="student",
            full_name="Demo Student",
            phone_number="",
            email="student@example.com",
            email_verified=True,
            status="active",
            created_at=utc_now(),
        )
        student.set_password(app.config["DEFAULT_STUDENT_PASSWORD"])
        db.session.add(student)

    if ExamTemplate.query.count() == 0:
        template = ExamTemplate(
            title="AI Proctored Aptitude Assessment",
            description="Baseline aptitude exam used for the demo proctoring workflow.",
            duration_seconds=30 * 60,
            questions_json=json.dumps(DEFAULT_QUESTIONS),
            is_active=True,
            created_at=utc_now(),
        )
        db.session.add(template)

    db.session.commit()

    _sync_legacy_screenshots(app)


def _sqlite_tables() -> set[str]:
    rows = db.session.execute(
        text("SELECT name FROM sqlite_master WHERE type = 'table'")
    ).fetchall()
    return {str(row[0]) for row in rows}


def _sqlite_columns(table: str) -> set[str]:
    rows = db.session.execute(text(f"PRAGMA table_info({table})")).fetchall()
    return {str(row[1]) for row in rows}


def _sync_legacy_screenshots(app: Flask) -> None:
    target = Path(app.config["SCREENSHOT_FOLDER"])
    target.mkdir(parents=True, exist_ok=True)
    legacy = Path(app.root_path).parent / "static" / "screenshots"
    if not legacy.exists():
        return
    for source in legacy.glob("*"):
        if not source.is_file():
            continue
        destination = target / source.name
        if not destination.exists():
            shutil.copy2(source, destination)
