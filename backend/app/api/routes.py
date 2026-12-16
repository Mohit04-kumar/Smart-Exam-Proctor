from __future__ import annotations

from typing import Any

from flask import Blueprint, current_app, jsonify, request, url_for
from flask_jwt_extended import create_access_token, get_jwt_identity, verify_jwt_in_request
from flask_login import current_user

from app.extensions import csrf
from app.models import ActivityLog, CheatingLog, User
from app.services.audit_service import log_activity
from app.services.dashboard_service import (
    dashboard_metrics,
    recent_activity,
    recent_logs,
    serialize_activity,
    serialize_log,
)
from app.services.exam_service import get_exam_for_student, get_exam_by_id, submit_exam
from app.services.identity_service import validate_live_face, verify_live_identity
from app.services.proctor_service import (
    analyze_gaze_calibration,
    get_proctor_score,
    process_proctor_frame,
    record_browser_proctor_event,
    save_gaze_calibration,
)
from app.services.user_service import authenticate_user, get_user_by_id
from app.utils.security import request_ip


api_bp = Blueprint("api", __name__)
csrf.exempt(api_bp)


@api_bp.before_request
def _enforce_session_csrf():
    """Enforce CSRF for cookie-authenticated mutations while allowing Bearer JWT clients."""
    if not current_app.config.get("WTF_CSRF_ENABLED", True):
        return None
    if request.method not in {"POST", "PUT", "PATCH", "DELETE"}:
        return None
    if request.endpoint == "api.token":
        return None
    auth_header = request.headers.get("Authorization", "")
    if auth_header.startswith("Bearer "):
        return None
    csrf.protect()
    return None


def _parse_int(value: Any, default: int | None = 0) -> int | None:
    if value in (None, ""):
        return default
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


@api_bp.route("/auth/token", methods=["POST"])
@csrf.exempt
def token():
    payload = request.get_json(silent=True) or request.form
    username = str(payload.get("username", "")).strip()
    password = str(payload.get("password", ""))
    role = str(payload.get("role", "student"))
    user = authenticate_user(username, password, role)
    if not user:
        return jsonify({"error": "invalid credentials"}), 401
    access_token = create_access_token(identity=str(user.id), additional_claims={"role": user.role})
    log_activity(user.id, "jwt_issued", metadata={"ip": request_ip()})
    return jsonify({"access_token": access_token, "role": user.role, "user_id": user.id})


@api_bp.route("/auth/face-validate", methods=["POST"])
def auth_face_validate():
    payload = request.get_json(silent=True) or {}
    image_data = payload.get("image")
    challenge = payload.get("challenge")
    if not image_data:
        return jsonify({"error": "image is required"}), 400
    try:
        return jsonify(validate_live_face(str(image_data), str(challenge) if challenge else None))
    except Exception as exc:
        return jsonify({"error": str(exc)}), 400


@api_bp.route("/identity/verify", methods=["POST"])
def identity_verify():
    user = _api_user("student")
    if not user:
        return jsonify({"error": "authentication required"}), 401
    payload = request.get_json(silent=True) or {}
    image_data = payload.get("image")
    challenge = payload.get("challenge")
    if not image_data:
        return jsonify({"error": "image is required"}), 400
    try:
        finalize = bool(payload.get("finalize", True))
        return jsonify(verify_live_identity(user, str(image_data), str(challenge) if challenge else None, finalize=finalize))
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400


@api_bp.route("/proctor/frame", methods=["POST"])
def proctor_frame():
    user = _api_user("student")
    if not user:
        return jsonify({"error": "authentication required"}), 401

    payload = request.get_json(silent=True) or {}
    image_data = payload.get("image")
    exam_id = _parse_int(payload.get("exam_id"), default=0)
    if not image_data or not exam_id:
        return jsonify({"error": "image and valid exam_id are required"}), 400

    exam = get_exam_by_id(exam_id)
    if not exam or exam.user_id != user.id or exam.status != "in_progress":
        return jsonify({"error": "invalid exam"}), 403

    try:
        result = process_proctor_frame(user, exam, payload)
    except Exception as exc:
        return jsonify({"error": str(exc)}), 400

    return jsonify(result)


@api_bp.route("/proctor/browser-event", methods=["POST"])
def proctor_browser_event():
    user = _api_user("student")
    if not user:
        return jsonify({"error": "authentication required"}), 401

    payload = request.get_json(silent=True) or {}
    exam_id = _parse_int(payload.get("exam_id"), default=0)
    event_type = str(payload.get("event_type", "")).strip()
    if not exam_id or not event_type:
        return jsonify({"error": "valid exam_id and event_type are required"}), 400

    exam = get_exam_by_id(exam_id)
    if not exam or exam.user_id != user.id or exam.status != "in_progress":
        return jsonify({"error": "invalid exam"}), 403

    try:
        result = record_browser_proctor_event(user, exam, payload)
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400

    return jsonify(result)


@api_bp.route("/exam/submit", methods=["POST"])
def submit_exam_api():
    user = _api_user("student")
    if not user:
        return jsonify({"error": "authentication required"}), 401
    payload = request.get_json(silent=True) or {}
    exam_id = _parse_int(payload.get("exam_id"), default=0)
    if not exam_id:
        return jsonify({"error": "valid exam_id is required"}), 400
    answers = payload.get("answers") or {}
    if not isinstance(answers, dict):
        return jsonify({"error": "answers must be an object"}), 400
    exam = get_exam_for_student(exam_id, user.id)
    if not exam:
        return jsonify({"error": "invalid exam"}), 403
    if exam.status != "in_progress":
        return jsonify({"redirect": url_for("student.report", exam_id=exam.id)})

    cheating_score = get_proctor_score(user.id, exam.id)
    grade = submit_exam(exam, answers, cheating_score)
    log_activity(
        user.id,
        "exam_submitted",
        exam_id=exam.id,
        metadata={"score_percent": grade["score_percent"], "cheating_score": cheating_score},
    )
    return jsonify({"redirect": url_for("student.report", exam_id=exam.id), "grade": grade})


@api_bp.route("/activity", methods=["POST"])
def activity():
    user = _api_user()
    if not user:
        return jsonify({"error": "authentication required"}), 401
    payload = request.get_json(silent=True) or {}
    raw_exam_id = payload.get("exam_id")
    exam_id = _parse_int(raw_exam_id, default=None)
    if raw_exam_id not in (None, "") and exam_id is None:
        return jsonify({"error": "invalid exam_id"}), 400
    if exam_id is not None:
        exam = get_exam_by_id(exam_id)
        if not exam or (user.role == "student" and exam.user_id != user.id):
            return jsonify({"error": "invalid exam"}), 403
    metadata = payload.get("metadata") if isinstance(payload.get("metadata"), dict) else {}
    log_activity(
        user.id,
        str(payload.get("activity", "unknown_activity")),
        exam_id=exam_id,
        metadata=metadata,
    )
    return jsonify({"ok": True})


@api_bp.route("/proctor/calibrate", methods=["POST"])
def proctor_calibrate():
    user = _api_user("student")
    if not user:
        return jsonify({"error": "authentication required"}), 401

    payload = request.get_json(silent=True) or {}
    image_data = payload.get("image")
    point = payload.get("point")

    if not image_data or not point:
        return jsonify({"error": "image and point are required"}), 400

    try:
        result = analyze_gaze_calibration(image_data)
        result["point"] = point
        return jsonify(result)
    except Exception as exc:
        return jsonify({"error": str(exc)}), 400


@api_bp.route("/proctor/calibrate/save", methods=["POST"])
def proctor_calibrate_save():
    user = _api_user("student")
    if not user:
        return jsonify({"error": "authentication required"}), 401

    payload = request.get_json(silent=True) or {}
    calibration = payload.get("calibration")
    if not calibration or not isinstance(calibration, dict):
        return jsonify({"error": "calibration data is required"}), 400

    try:
        # Capture the current browser User-Agent to detect device switching later
        calibration["user_agent"] = request.headers.get("User-Agent", "")
        save_gaze_calibration(user, calibration)
        return jsonify({"success": True})
    except Exception as exc:
        return jsonify({"error": str(exc)}), 400


@api_bp.route("/dashboard/stats")
def dashboard_stats():
    user = _api_user("admin")
    if not user:
        return jsonify({"error": "authentication required"}), 401
    return jsonify(
        {
            "metrics": dashboard_metrics(),
            "logs": [serialize_log(item) for item in recent_logs(20)],
            "activity": [serialize_activity(item) for item in recent_activity(20)],
        }
    )


def _api_user(required_role: str | None = None) -> User | None:
    user: User | None = None
    if current_user.is_authenticated:
        user = current_user  # type: ignore[assignment]
    else:
        try:
            verify_jwt_in_request(optional=True)
            identity = get_jwt_identity()
            user = get_user_by_id(int(identity)) if identity else None
        except Exception:
            user = None
    if not user or user.status != "active":
        return None
    if required_role and user.role != required_role:
        return None
    return user


