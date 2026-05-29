from __future__ import annotations

import logging
from logging.handlers import RotatingFileHandler
from pathlib import Path

from flask import Flask, redirect, render_template, session, url_for
from flask_cors import CORS
from flask_wtf.csrf import CSRFError
from jinja2 import ChoiceLoader, FileSystemLoader
from werkzeug.middleware.proxy_fix import ProxyFix

from config import CONFIG_BY_NAME, Config

from .extensions import bcrypt, csrf, db, jwt, login_manager, mail
from .models import User
from .services.schema_service import ensure_schema, seed_default_data
from .services.user_service import get_user_by_id


def create_app(config_object: type[Config] | None = None) -> Flask:
    frontend_templates = Path(__file__).resolve().parents[2] / "frontend" / "templates"
    nested_templates = frontend_templates / "templates"
    if frontend_templates.is_dir():
        app = Flask(
            __name__,
            template_folder=str(frontend_templates),
            static_folder="static",
            static_url_path="/static",
        )
        template_loaders = [FileSystemLoader(str(frontend_templates))]
        if nested_templates.is_dir():
            template_loaders.append(FileSystemLoader(str(nested_templates)))
        app.jinja_loader = ChoiceLoader(template_loaders)
    else:
        # If the frontend templates directory isn't available (for example when
        # frontend is deployed separately), fall back to the package default
        # template loading so the backend can still run without errors.
        app = Flask(
            __name__,
            static_folder="static",
            static_url_path="/static",
        )

    # Apply ProxyFix middleware so Flask correctly respects X-Forwarded-* headers when behind a reverse proxy like Railway/Render.
    app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1, x_prefix=1)

    # Enable Cross-Origin Resource Sharing (CORS) so Vercel can communicate with the backend
    CORS(app, supports_credentials=True)

    config_name = app.config.get("ENV") or "default"
    app.config.from_object(config_object or CONFIG_BY_NAME.get(config_name, CONFIG_BY_NAME["default"]))

    _ensure_runtime_dirs(app)
    _configure_logging(app)
    _init_extensions(app)
    _register_blueprints(app)
    _register_context(app)
    _register_template_filters(app)
    _register_errors(app)

    with app.app_context():
        db.create_all()
        ensure_schema(app)
        seed_default_data(app)

    return app


def _init_extensions(app: Flask) -> None:
    db.init_app(app)
    bcrypt.init_app(app)
    login_manager.init_app(app)
    jwt.init_app(app)
    mail.init_app(app)
    csrf.init_app(app)

    login_manager.login_view = "auth.login"
    login_manager.login_message_category = "warning"
    login_manager.session_protection = "strong"

    @login_manager.user_loader
    def load_user(user_id: str) -> User | None:
        if not user_id.isdigit():
            return None
        return get_user_by_id(int(user_id))

    @jwt.user_lookup_loader
    def user_lookup_callback(_jwt_header: dict, jwt_data: dict) -> User | None:
        identity = jwt_data.get("sub")
        try:
            return get_user_by_id(int(identity))
        except (TypeError, ValueError):
            return None


def _register_blueprints(app: Flask) -> None:
    from .admin.routes import admin_bp
    from .api.routes import api_bp
    from .auth.routes import auth_bp
    from .student.routes import student_bp

    app.register_blueprint(auth_bp)
    app.register_blueprint(student_bp)
    app.register_blueprint(admin_bp)
    app.register_blueprint(api_bp, url_prefix="/api")

    @app.route("/")
    def index():
        if session.get("_user_id"):
            from flask_login import current_user

            if current_user.is_authenticated and current_user.role == "admin":
                return redirect(url_for("admin.dashboard"))
            if current_user.is_authenticated:
                return redirect(url_for("student.dashboard"))
        return render_template("landing.html")


def _register_context(app: Flask) -> None:
    @app.context_processor
    def inject_layout_context() -> dict:
        return {
            "app_name": "Smart Exam Proctor",
            "theme": session.get("theme", "light"),
        }


def _register_template_filters(app: Flask) -> None:
    @app.template_filter('static_path')
    def static_path_filter(path: str) -> str:
        if not path:
            return ""
        # if a stored path accidentally includes a leading 'static/' prefix,
        # strip it so url_for('static', filename=...) receives a relative path
        return path.replace('static/', '') if path.startswith('static/') else path


def _register_errors(app: Flask) -> None:
    @app.errorhandler(403)
    def forbidden(_error):
        return render_template("errors/403.html"), 403

    @app.errorhandler(404)
    def not_found(_error):
        return render_template("errors/404.html"), 404

    @app.errorhandler(500)
    def server_error(_error):
        app.logger.exception("Unhandled server error")
        return render_template("errors/500.html"), 500

    @app.errorhandler(CSRFError)
    def csrf_error(error: CSRFError):
        return render_template("errors/csrf.html", reason=error.description), 400


def _ensure_runtime_dirs(app: Flask) -> None:
    for key in ("UPLOAD_FOLDER", "PROFILE_UPLOAD_FOLDER", "SCREENSHOT_FOLDER"):
        Path(app.config[key]).mkdir(parents=True, exist_ok=True)
    database_uri = app.config.get("SQLALCHEMY_DATABASE_URI", "")
    if database_uri.startswith("sqlite:///") and database_uri != "sqlite:///:memory:":
        Path(database_uri.replace("sqlite:///", "", 1)).parent.mkdir(parents=True, exist_ok=True)
    Path("logs").mkdir(parents=True, exist_ok=True)
    Path("database").mkdir(parents=True, exist_ok=True)


def _configure_logging(app: Flask) -> None:
    log_dir = Path("logs")
    log_dir.mkdir(parents=True, exist_ok=True)
    handler = RotatingFileHandler(log_dir / "app.log", maxBytes=1_000_000, backupCount=5)
    handler.setFormatter(
        logging.Formatter("%(asctime)s %(levelname)s [%(name)s] %(message)s")
    )
    handler.setLevel(logging.INFO)
    app.logger.addHandler(handler)
    app.logger.setLevel(logging.INFO)
