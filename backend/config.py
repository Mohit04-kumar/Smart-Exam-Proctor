from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv


BASE_DIR = Path(__file__).resolve().parent
ROOT_DIR = BASE_DIR.parent
ROOT_ENV_FILE = BASE_DIR.parent / ".env"
BACKEND_ENV_FILE = BASE_DIR / ".env"

if ROOT_ENV_FILE.exists():
    load_dotenv(ROOT_ENV_FILE)
elif BACKEND_ENV_FILE.exists():
    load_dotenv(BACKEND_ENV_FILE)


def resolve_runtime_path(value: str | None, default: Path) -> str:
    path = Path(value) if value else default
    if not path.is_absolute():
        path = ROOT_DIR / path
    return str(path)


def resolve_database_uri(value: str | None) -> str:
    uri = value or f"sqlite:///{(BASE_DIR / 'database' / 'proctoring.db').as_posix()}"
    
    # Fix legacy/Heroku/Railway postgres:// dialect prefix for SQLAlchemy 1.4/2.0+
    if uri.startswith("postgres://"):
        uri = uri.replace("postgres://", "postgresql://", 1)
        
    sqlite_prefix = "sqlite:///"
    if not uri.startswith(sqlite_prefix) or uri == "sqlite:///:memory:":
        return uri

    database_path = Path(uri[len(sqlite_prefix):])
    if not database_path.is_absolute():
        database_path = ROOT_DIR / database_path
    return f"sqlite:///{database_path.as_posix()}"


class Config:
    """Application configuration loaded from environment variables."""

    SECRET_KEY = os.getenv("SECRET_KEY", "dev-change-this-secret-key")
    JWT_SECRET_KEY = os.getenv("JWT_SECRET_KEY", os.getenv("JWT_SECRET", SECRET_KEY))
    FACE_ENCODING_SECRET = os.getenv("FACE_ENCODING_SECRET", SECRET_KEY)
    CLOUDINARY_CLOUD_NAME = os.getenv("CLOUDINARY_CLOUD_NAME")
    CLOUDINARY_API_KEY = os.getenv("CLOUDINARY_API_KEY")
    CLOUDINARY_SECRET = os.getenv("CLOUDINARY_SECRET")

    SQLALCHEMY_DATABASE_URI = resolve_database_uri(os.getenv("DATABASE_URL"))
    SQLALCHEMY_TRACK_MODIFICATIONS = False

    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"
    SESSION_COOKIE_SECURE = os.getenv("SESSION_COOKIE_SECURE", "false").lower() == "true"
    REMEMBER_COOKIE_HTTPONLY = True
    REMEMBER_COOKIE_SECURE = SESSION_COOKIE_SECURE
    WTF_CSRF_TIME_LIMIT = None

    MAX_CONTENT_LENGTH = int(os.getenv("MAX_CONTENT_LENGTH", str(12 * 1024 * 1024)))
    UPLOAD_FOLDER = resolve_runtime_path(os.getenv("UPLOAD_FOLDER"), BASE_DIR / "uploads")
    PROFILE_UPLOAD_FOLDER = resolve_runtime_path(
        os.getenv("PROFILE_UPLOAD_FOLDER"),
        BASE_DIR / "app" / "static" / "uploads" / "profiles",
    )
    SCREENSHOT_FOLDER = resolve_runtime_path(
        os.getenv("SCREENSHOT_FOLDER"),
        BASE_DIR / "app" / "static" / "screenshots",
    )
    MODEL_FOLDER = resolve_runtime_path(os.getenv("MODEL_FOLDER"), BASE_DIR / "models")

    MAIL_SERVER = os.getenv("MAIL_SERVER")
    MAIL_PORT = int(os.getenv("MAIL_PORT", "587"))
    MAIL_USE_TLS = os.getenv("MAIL_USE_TLS", "true").lower() == "true"
    MAIL_USE_SSL = os.getenv("MAIL_USE_SSL", "false").lower() == "true"
    MAIL_USERNAME = os.getenv("MAIL_USERNAME")
    MAIL_PASSWORD = os.getenv("MAIL_PASSWORD")
    MAIL_DEFAULT_SENDER = os.getenv("MAIL_DEFAULT_SENDER", "no-reply@smartproctor.local")

    DEFAULT_ADMIN_USERNAME = os.getenv("DEFAULT_ADMIN_USERNAME", "admin")
    DEFAULT_ADMIN_PASSWORD = os.getenv("DEFAULT_ADMIN_PASSWORD", "admin-secure-proctor-fallback-2026")
    DEFAULT_STUDENT_USERNAME = os.getenv("DEFAULT_STUDENT_USERNAME", "student")
    DEFAULT_STUDENT_PASSWORD = os.getenv("DEFAULT_STUDENT_PASSWORD", "student123")

    PROCTOR_FRAME_INTERVAL_MS = int(os.getenv("PROCTOR_FRAME_INTERVAL_MS", "1300"))
    PROCTOR_EVENT_COOLDOWN_SECONDS = int(os.getenv("PROCTOR_EVENT_COOLDOWN_SECONDS", "8"))
    FACE_MATCH_THRESHOLD_PERCENT = float(os.getenv("FACE_MATCH_THRESHOLD_PERCENT", "70"))
    
    # Render memory optimization - bypass loading PyTorch & YOLOv8
    _is_render = "RENDER" in os.environ
    if _is_render and os.getenv("ENABLE_YOLO", "false").lower() not in ("true", "1", "yes"):
        DISABLE_YOLO = True
    else:
        DISABLE_YOLO = os.getenv("DISABLE_YOLO", "false").lower() in ("true", "1", "yes")



class DevelopmentConfig(Config):
    DEBUG = True


class TestingConfig(Config):
    TESTING = True
    WTF_CSRF_ENABLED = False
    SQLALCHEMY_DATABASE_URI = os.getenv("TEST_DATABASE_URL", "sqlite:///:memory:")


class ProductionConfig(Config):
    DEBUG = False
    SESSION_COOKIE_SECURE = True
    REMEMBER_COOKIE_SECURE = True


CONFIG_BY_NAME = {
    "development": DevelopmentConfig,
    "testing": TestingConfig,
    "production": ProductionConfig,
    "default": DevelopmentConfig,
}
