from __future__ import annotations

from datetime import datetime, timedelta, timezone
import json
import shutil
from pathlib import Path

from flask import Flask
from sqlalchemy import func, text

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
    "exam_templates": {
        "category": "TEXT NOT NULL DEFAULT 'Data Analysis'",
        "scheduled_at": "TEXT",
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


DATA_ANALYSIS_EXAMS = [
    {
        "title": "Data Analysis & Python (Pandas / NumPy)",
        "category": "Data Analysis",
        "description": "Assessments on DataFrame manipulation, missing-value imputation, vectorization, and exploratory data analysis.",
        "duration_minutes": 30,
        "days_ahead": 2,
        "is_active": True,
        "questions": [
            {
                "id": "q1",
                "text": "Which Pandas method summarizes count, mean, std, min, and quartiles for numerical columns?",
                "options": ["df.info()", "df.describe()", "df.summary()", "df.profile()"],
                "correct_answer": "df.describe()",
            },
            {
                "id": "q2",
                "text": "Which Pandas function combines two DataFrames using a SQL-style key join?",
                "options": ["pd.merge()", "pd.stack()", "pd.pivot()", "pd.melt()"],
                "correct_answer": "pd.merge()",
            },
            {
                "id": "q3",
                "text": "In NumPy, what does ndarray.reshape(-1, 1) produce?",
                "options": ["A 1D flattened row", "A 2D column vector with inferred row count", "A transposed matrix", "An empty array"],
                "correct_answer": "A 2D column vector with inferred row count",
            },
            {
                "id": "q4",
                "text": "Which approach best handles skewed numeric outliers before computing a robust center?",
                "options": ["Use the median and IQR", "Use the arithmetic mean", "Multiply all values by 0", "Convert numeric values to strings"],
                "correct_answer": "Use the median and IQR",
            },
            {
                "id": "q5",
                "text": "Which Pandas operation computes group-level aggregations such as average revenue per region?",
                "options": ["df.groupby('region')['revenue'].mean()", "df.sort_values('region')", "df.drop_duplicates('region')", "df.reindex('region')"],
                "correct_answer": "df.groupby('region')['revenue'].mean()",
            },
            {
                "id": "q6",
                "text": "What does df.isna().sum() return?",
                "options": ["Total memory usage", "Count of missing values per column", "Correlation matrix", "Duplicate row count"],
                "correct_answer": "Count of missing values per column",
            },
        ],
    },
    {
        "title": "SQL, Joins & Data Warehousing",
        "category": "SQL & Databases",
        "description": "Covers relational joins, window functions, CTEs, star-schema modeling, and analytical query optimization.",
        "duration_minutes": 25,
        "days_ahead": 5,
        "is_active": False,
        "questions": [
            {
                "id": "q1",
                "text": "Which SQL clause filters aggregated groups created by GROUP BY?",
                "options": ["WHERE", "HAVING", "ORDER BY", "DISTINCT"],
                "correct_answer": "HAVING",
            },
            {
                "id": "q2",
                "text": "What does a LEFT JOIN return when no match exists in the right table?",
                "options": ["Drops the left row", "Keeps the left row with NULLs for right columns", "Raises an error", "Duplicates the entire table"],
                "correct_answer": "Keeps the left row with NULLs for right columns",
            },
            {
                "id": "q3",
                "text": "Which window function assigns consecutive ranks without gaps for tied values?",
                "options": ["ROW_NUMBER()", "RANK()", "DENSE_RANK()", "NTILE()"],
                "correct_answer": "DENSE_RANK()",
            },
            {
                "id": "q4",
                "text": "In a star schema data warehouse, what does a fact table store?",
                "options": ["User passwords", "Quantitative measurements and foreign keys to dimensions", "HTML templates", "Database backup logs"],
                "correct_answer": "Quantitative measurements and foreign keys to dimensions",
            },
            {
                "id": "q5",
                "text": "What is the purpose of a Common Table Expression (WITH cte AS ...)?",
                "options": ["Create permanent tables", "Structure readable, modular intermediate query results", "Disable indexes", "Encrypt columns"],
                "correct_answer": "Structure readable, modular intermediate query results",
            },
        ],
    },
    {
        "title": "Applied Statistics, Probability & A/B Testing",
        "category": "Statistics & Modeling",
        "description": "Evaluates hypothesis testing, p-values, confidence intervals, correlation vs causation, and experiment design.",
        "duration_minutes": 30,
        "days_ahead": 9,
        "is_active": False,
        "questions": [
            {
                "id": "q1",
                "text": "In hypothesis testing, what does a p-value below alpha (0.05) typically indicate?",
                "options": ["Accept the null hypothesis with 100% certainty", "Evidence against the null hypothesis at the 5% significance level", "Data has zero variance", "Sample size is too small"],
                "correct_answer": "Evidence against the null hypothesis at the 5% significance level",
            },
            {
                "id": "q2",
                "text": "What is a Type I error in an A/B experiment?",
                "options": ["Failing to detect a real difference", "Rejecting a true null hypothesis (false positive)", "Missing values in a CSV", "Using median instead of mode"],
                "correct_answer": "Rejecting a true null hypothesis (false positive)",
            },
            {
                "id": "q3",
                "text": "Which metric measures the linear relationship strength between two continuous variables (-1 to +1)?",
                "options": ["Pearson correlation coefficient (r)", "Chi-square statistic", "Log-loss", "Gini impurity"],
                "correct_answer": "Pearson correlation coefficient (r)",
            },
            {
                "id": "q4",
                "text": "Why is randomization critical when assigning users to control and treatment groups?",
                "options": ["It eliminates confounding bias between groups", "It shrinks the dataset", "It removes the need for metrics", "It guarantees p = 0"],
                "correct_answer": "It eliminates confounding bias between groups",
            },
            {
                "id": "q5",
                "text": "Which distribution models the count of rare events occurring in a fixed interval?",
                "options": ["Poisson distribution", "Uniform distribution", "Log-normal distribution", "Beta distribution"],
                "correct_answer": "Poisson distribution",
            },
        ],
    },
    {
        "title": "Data Visualization & BI Analytics",
        "category": "Visualization & BI",
        "description": "Focuses on choosing effective chart types, KPI design, cohort analysis, and executive dashboard storytelling.",
        "duration_minutes": 20,
        "days_ahead": 14,
        "is_active": False,
        "questions": [
            {
                "id": "q1",
                "text": "Which chart is best suited to visualize the distribution and outliers of a continuous variable across categories?",
                "options": ["Box plot", "Pie chart", "Stacked area chart", "Radar chart"],
                "correct_answer": "Box plot",
            },
            {
                "id": "q2",
                "text": "When tracking monthly user retention by signup month, which analysis method is standard?",
                "options": ["Cohort analysis heatmap", "3D pie chart", "Word cloud", "Histogram of IDs"],
                "correct_answer": "Cohort analysis heatmap",
            },
            {
                "id": "q3",
                "text": "Why should bar charts normally start their value axis at zero?",
                "options": ["To prevent visual exaggeration of differences", "To make labels shorter", "To hide negative values", "To speed up rendering"],
                "correct_answer": "To prevent visual exaggeration of differences",
            },
            {
                "id": "q4",
                "text": "Which visualization shows the relationship and density between two numeric variables?",
                "options": ["Scatter plot", "Donut chart", "Treemap", "Gauge chart"],
                "correct_answer": "Scatter plot",
            },
        ],
    },
]


def _future_schedule_iso(days_ahead: int) -> str:
    target = datetime.now(timezone.utc) + timedelta(days=days_ahead)
    return target.replace(hour=10, minute=0, second=0, microsecond=0).strftime("%Y-%m-%dT%H:%M:%SZ")


def seed_default_data(app: Flask) -> None:
    admin_username = (app.config["DEFAULT_ADMIN_USERNAME"] or "mk").strip().lower()
    admin_password = app.config["DEFAULT_ADMIN_PASSWORD"]
    existing_admin = User.query.filter(func.lower(User.username) == admin_username, User.role == "admin").first()
    if existing_admin is None:
        legacy_admin = User.query.filter(func.lower(User.username) == "admin", User.role == "admin").first()
        if legacy_admin is not None and admin_username != "admin":
            legacy_admin.username = admin_username
            legacy_admin.roll_number = admin_username
            legacy_admin.set_password(admin_password)
        else:
            admin = User(
                username=admin_username,
                roll_number=admin_username,
                role="admin",
                full_name="System Administrator",
                phone_number="",
                email="admin@example.com",
                email_verified=True,
                status="active",
                created_at=utc_now(),
            )
            admin.set_password(admin_password)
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

    now_utc = datetime.now(timezone.utc)
    has_active_template = ExamTemplate.query.filter_by(is_active=True).first() is not None
    for idx, spec in enumerate(DATA_ANALYSIS_EXAMS):
        existing = ExamTemplate.query.filter_by(title=spec["title"]).first()
        if existing is None:
            make_active = bool(spec.get("is_active")) and not has_active_template
            template = ExamTemplate(
                title=spec["title"],
                category=spec["category"],
                description=spec["description"],
                scheduled_at=_future_schedule_iso(spec["days_ahead"]),
                duration_seconds=spec["duration_minutes"] * 60,
                questions_json=json.dumps(spec["questions"]),
                is_active=make_active,
                created_at=utc_now(),
            )
            db.session.add(template)
            if make_active:
                has_active_template = True

    # Ensure existing templates carry a future scheduled date for realistic exam calendar UX
    for idx, template in enumerate(ExamTemplate.query.order_by(ExamTemplate.id.asc()).all(), start=1):
        needs_future = not template.scheduled_at
        if template.scheduled_at:
            try:
                parsed = datetime.fromisoformat(template.scheduled_at.replace("Z", "+00:00"))
                if parsed.tzinfo is None:
                    parsed = parsed.replace(tzinfo=timezone.utc)
                if parsed <= now_utc:
                    needs_future = True
            except ValueError:
                needs_future = True
        if needs_future:
            template.scheduled_at = _future_schedule_iso(idx * 2)
        if not template.category:
            template.category = "Data Analysis"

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
