from __future__ import annotations

import io

from flask import Blueprint, Response, flash, redirect, render_template, request, session, url_for
from flask_login import current_user, login_required

from app.services.audit_service import log_activity
from app.services.email_service import send_verification_email
from app.services.exam_service import (
    create_exam,
    get_active_template,
    get_exam_by_id,
    get_exam_for_student,
    grade_answers,
    public_questions,
    report_dataframe,
)
from app.services.identity_service import identity_verified_for_session
from app.services.student_service import get_exam_logs, get_student_dashboard_context
from app.services.user_service import update_student_profile
from app.utils.security import save_profile_image, student_required


student_bp = Blueprint("student", __name__)


@student_bp.route("/student/dashboard")
@student_required
def dashboard():
    template = get_active_template()
    dashboard_context = get_student_dashboard_context(
        current_user.id,
        device_ready=session.get("device_check_passed", False),
    )
    return render_template(
        "student/dashboard.html",
        exam_template=template,
        duration_minutes=template.duration_seconds // 60,
        **dashboard_context,
    )


@student_bp.route("/student/profile", methods=["GET", "POST"])
@student_required
def profile():
    if request.method == "POST":
        full_name = request.form.get("full_name", current_user.full_name).strip()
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
    return render_template("student/device_check.html")


@student_bp.route("/student/face-verification")
@student_required
def face_verification():
    return render_template("student/face_verification.html")


@student_bp.route("/student/device-check/complete", methods=["POST"])
@student_required
def complete_device_check():
    session["device_check_passed"] = True
    log_activity(current_user.id, "device_check_passed")
    flash("Device check completed. You can start the exam.", "success")
    return redirect(url_for("student.dashboard"))


@student_bp.route("/exam/start", methods=["POST"])
@student_required
def start_exam():
    if not identity_verified_for_session(current_user):
        flash("Complete live AI face verification before starting the exam.", "warning")
        return redirect(url_for("student.face_verification"))
    if not session.get("device_check_passed"):
        flash("Complete the device check before starting your exam.", "warning")
        return redirect(url_for("student.device_check"))
    exam = create_exam(
        current_user,
        browser_info=request.headers.get("User-Agent", ""),
        device_check_passed=True,
    )
    log_activity(current_user.id, "exam_started", exam_id=exam.id)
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
    return render_template("reports/report.html", exam=exam, logs=logs, grade=grade_answers(exam, exam.answers()))


@student_bp.route("/download/report/<int:exam_id>")
@login_required
def download_report(exam_id: int):
    exam = get_exam_by_id(exam_id)
    if not exam:
        return Response("Report not found", status=404)
    if current_user.role == "student" and exam.user_id != current_user.id:
        return Response("Forbidden", status=403)
    logs = get_exam_logs(exam.id, limit=500)
    dataframe = report_dataframe(exam, logs)
    buffer = io.StringIO()
    dataframe.to_csv(buffer, index=False)
    return Response(
        buffer.getvalue(),
        mimetype="text/csv",
        headers={"Content-Disposition": f"attachment; filename=exam_report_{exam.id}.csv"},
    )
