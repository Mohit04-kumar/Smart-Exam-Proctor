from __future__ import annotations

import io

from flask import Blueprint, Response, flash, jsonify, redirect, render_template, request, session, url_for
from flask_login import current_user, login_required

from app.services.audit_service import log_activity
from app.services.email_service import send_verification_email
from app.services.exam_service import (
    create_exam,
    get_active_template,
    get_all_exam_templates,
    get_exam_by_id,
    get_exam_for_student,
    grade_answers,
    public_questions,
    report_dataframe,
    report_summary,
)
from app.services.identity_service import (
    clear_identity_session,
    identity_verified_for_session,
    liveness_confirmed_for_session,
    spoof_detected_for_session,
)
from app.services.student_service import get_exam_logs, get_student_dashboard_context
from app.services.user_service import update_student_profile
from app.utils.security import save_profile_image, student_required


student_bp = Blueprint("student", __name__)


@student_bp.before_app_request
def restrict_navigation_during_exam():
    if current_user.is_authenticated and current_user.role == "student":
        from app.models import Exam
        active_exam = Exam.query.filter_by(user_id=current_user.id, status="in_progress").first()
        if active_exam:
            allowed_endpoints = {
                "student.exam_page",
                "static",
                "auth.logout",
            }
            endpoint = request.endpoint or ""
            is_allowed = (
                endpoint in allowed_endpoints
                or endpoint.startswith("api.")
            )
            if not is_allowed:
                flash("You have an active exam in progress. Navigation is locked until submission.", "warning")
                return redirect(url_for("student.exam_page", exam_id=active_exam.id))


START_BLOCKED_MESSAGE = (
    "Unable to start exam. Please ensure camera, microphone, and identity verification are successful."
)


def _bool_payload_value(payload, key: str, default: bool = False) -> bool:
    if hasattr(payload, "get"):
        value = payload.get(key, default)
    else:
        value = default
    if isinstance(value, str):
        return value.lower() in {"1", "true", "yes", "on"}
    return bool(value)


def _device_status_from_payload(payload) -> dict[str, bool]:
    return {
        "webcam": _bool_payload_value(payload, "webcam_permission"),
        "microphone": _bool_payload_value(payload, "microphone_permission"),
        "browser_compatible": _bool_payload_value(payload, "browser_compatible"),
        "fullscreen": _bool_payload_value(payload, "fullscreen_active"),
        "session_valid": current_user.is_authenticated and current_user.status == "active",
        "tab_focused": _bool_payload_value(payload, "tab_focused", True),
    }


def _persist_device_status(device: dict[str, bool]) -> None:
    session["webcam_permission"] = device["webcam"]
    session["microphone_permission"] = device["microphone"]
    session["browser_compatible"] = device["browser_compatible"]
    session["fullscreen_active"] = device["fullscreen"]
    session["tab_focused"] = device["tab_focused"]
    session["device_check_passed"] = all(device.values())


def _has_face_profile(user) -> bool:
    return bool(user.get_face_encoding() or user.get_pre_exam_face_encoding())


def _exam_readiness(user) -> dict:
    has_registered_face = _has_face_profile(user)
    device = {
        "webcam": bool(session.get("webcam_permission", False)),
        "microphone": bool(session.get("microphone_permission", False)),
        "browser_compatible": bool(session.get("browser_compatible", False)),
        "fullscreen": bool(session.get("fullscreen_active", False)),
        "session_valid": current_user.is_authenticated and current_user.status == "active",
        "tab_focused": bool(session.get("tab_focused", True)),
    }
    identity = {"verified": has_registered_face and identity_verified_for_session(user)}
    liveness = {"confirmed": has_registered_face and liveness_confirmed_for_session(user)}
    spoof = {"passed": not spoof_detected_for_session(user)}
    ready = (
        has_registered_face
        and all(device.values())
        and identity["verified"]
        and liveness["confirmed"]
        and spoof["passed"]
    )
    return {
        "device": device,
        "identity": identity,
        "liveness": liveness,
        "spoof": spoof,
        "profile_complete": has_registered_face,
        "ready": ready,
        "message": "Ready to start exam." if ready else START_BLOCKED_MESSAGE,
    }


def _wants_json() -> bool:
    return request.is_json or "application/json" in request.headers.get("Accept", "")


@student_bp.route("/student/dashboard")
@student_required
def dashboard():
    template = get_active_template()
    templates = get_all_exam_templates()
    dashboard_context = get_student_dashboard_context(
        current_user.id,
        device_ready=session.get("device_check_passed", False),
    )
    return render_template(
        "student/dashboard.html",
        exam_template=template,
        exam_templates=templates,
        duration_minutes=template.duration_seconds // 60,
        **dashboard_context,
    )


@student_bp.route("/student/exams")
@student_required
def exams():
    templates = get_all_exam_templates()
    active_template = get_active_template()
    selected_category = request.args.get("category", "all").strip()
    categories = sorted({(t.category or "Data Analysis") for t in templates})
    filtered = (
        templates
        if selected_category == "all"
        else [t for t in templates if (t.category or "Data Analysis") == selected_category]
    )
    return render_template(
        "student/exams.html",
        templates=filtered,
        all_templates=templates,
        active_template=active_template,
        categories=categories,
        selected_category=selected_category,
    )


@student_bp.route("/student/reports")
@student_required
def reports():
    dashboard_context = get_student_dashboard_context(current_user.id)
    return render_template("student/reports.html", **dashboard_context)


@student_bp.route("/student/analytics")
@student_required
def analytics():
    dashboard_context = get_student_dashboard_context(current_user.id)
    return render_template("student/analytics.html", **dashboard_context)


@student_bp.route("/student/profile", methods=["GET", "POST"])
@student_required
def profile():
    if request.method == "POST":
        full_name = request.form.get("full_name", current_user.full_name).strip()
        phone_number = request.form.get("phone_number", current_user.phone_number or "").strip()
        new_email = request.form.get("email", current_user.email or "").strip().lower()
        profile_image_path = None

        if "profile_image" in request.files and request.files["profile_image"].filename:
            try:
                profile_image_path = save_profile_image(request.files["profile_image"])
            except ValueError as exc:
                flash(str(exc), "danger")
                return render_template("student/profile.html")

        success, message = update_student_profile(
            current_user,
            full_name,
            phone_number,
            new_email,
            profile_image=profile_image_path,
            send_verification_callback=send_verification_email,
        )

        if not success:
            flash(message, "danger")
            return render_template("student/profile.html")

        flash(message, "success")
        log_activity(current_user.id, "profile_updated")
        return redirect(url_for("student.profile"))
    return render_template("student/profile.html")


@student_bp.route("/student/device-check")
@student_required
def device_check():
    flash("Device and identity checks run automatically when you start the exam.", "info")
    return redirect(url_for("student.dashboard"))


@student_bp.route("/student/face-verification")
@student_required
def face_verification():
    flash("Identity verification happens automatically when you start the exam.", "info")
    return redirect(url_for("student.dashboard"))


@student_bp.route("/student/device-check/complete", methods=["POST"])
@student_required
def complete_device_check():
    flash("Device checks are completed automatically from Start Exam.", "info")
    return redirect(url_for("student.dashboard"))


@student_bp.route("/exam/precheck", methods=["POST"])
@student_required
def exam_precheck():
    payload = request.get_json(silent=True) or request.form
    
    # Check and reset gaze calibration if User-Agent changed to force device re-calibration
    calibration = current_user.get_gaze_calibration()
    if calibration and "user_agent" in calibration:
        saved_ua = calibration.get("user_agent", "")
        current_ua = request.headers.get("User-Agent", "")
        if saved_ua != current_ua:
            current_user.gaze_calibration_json = None
            from app.extensions import db
            db.session.commit()
            log_activity(
                current_user.id,
                "gaze_calibration_reset_device_switch",
                remarks="Gaze calibration reset due to device switch."
            )
            flash("Eye tracking calibration reset because you switched devices. Please re-calibrate.", "info")

    if not _has_face_profile(current_user):
        clear_identity_session()
        return jsonify(_exam_readiness(current_user)), 400
    device = _device_status_from_payload(payload)
    _persist_device_status(device)
    readiness = _exam_readiness(current_user)
    if readiness["ready"]:
        log_activity(
            current_user.id,
            "pre_exam_checks_passed",
            metadata={
                "device": readiness["device"],
                "identity": readiness["identity"],
                "liveness": readiness["liveness"],
                "spoof": readiness["spoof"],
            },
            remarks="Unified pre-check completed successfully.",
        )
    return jsonify(readiness), 200 if readiness["ready"] else 400


@student_bp.route("/exam/start", methods=["POST"])
@student_required
def start_exam():
    readiness = _exam_readiness(current_user)
    if not readiness["ready"]:
        if _wants_json():
            return jsonify(readiness), 400
        flash(START_BLOCKED_MESSAGE, "warning")
        return redirect(url_for("student.dashboard"))
    payload = request.get_json(silent=True) or request.form
    raw_template_id = payload.get("template_id") if hasattr(payload, "get") else None
    try:
        template_id = int(raw_template_id) if raw_template_id else None
    except (TypeError, ValueError):
        template_id = None
    exam = create_exam(
        current_user,
        browser_info=request.headers.get("User-Agent", ""),
        device_check_passed=True,
        template_id=template_id,
    )
    log_activity(
        current_user.id,
        "exam_started",
        exam_id=exam.id,
        metadata={
            "identity_verification": "passed",
            "liveness_verification": "passed",
            "spoof_detection": "passed",
            "device_checks": readiness["device"],
        },
    )
    if _wants_json():
        return jsonify({"redirect": url_for("student.exam_page", exam_id=exam.id), "exam_id": exam.id})
    return redirect(url_for("student.exam_page", exam_id=exam.id))


@student_bp.route("/exam/<int:exam_id>")
@student_required
def exam_page(exam_id: int):
    exam = get_exam_for_student(exam_id, current_user.id)
    if not exam:
        flash("Exam record was not found.", "danger")
        return redirect(url_for("student.dashboard"))
    if exam.status != "in_progress":
        return redirect(url_for("student.report", exam_id=exam.id))
    return render_template(
        "exam/live.html",
        exam=exam,
        questions=public_questions(exam.template),
        duration_seconds=exam.duration_seconds,
    )


@student_bp.route("/report/<int:exam_id>")
@login_required
def report(exam_id: int):
    exam = get_exam_by_id(exam_id)
    if not exam:
        flash("Report not found.", "danger")
        return redirect(url_for("index"))
    if current_user.role == "student" and exam.user_id != current_user.id:
        flash("You can only view your own reports.", "danger")
        return redirect(url_for("student.dashboard"))
    logs = get_exam_logs(exam.id, limit=300)
    return render_template(
        "reports/report.html",
        exam=exam,
        logs=logs,
        grade=grade_answers(exam, exam.answers()),
        integrity=report_summary(exam, logs),
    )


@student_bp.route("/download/report/<int:exam_id>")
@login_required
def download_report(exam_id: int):
    exam = get_exam_by_id(exam_id)
    if not exam:
        return Response("Report not found", status=404)
    if current_user.role == "student" and exam.user_id != current_user.id:
        return Response("Forbidden", status=403)
    logs = get_exam_logs(exam.id, limit=500)
    
    from app.services.exam_service import generate_report_pdf
    buffer = generate_report_pdf(exam, logs)
    
    return Response(
        buffer.getvalue(),
        mimetype="application/pdf",
        headers={"Content-Disposition": f"attachment; filename=exam_report_{exam.id}.pdf"},
    )
