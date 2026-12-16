from __future__ import annotations

from pathlib import Path

from flask import Blueprint, Response, current_app, flash, redirect, render_template, request, url_for
from flask_login import current_user

from ..ai_modules.webcam import local_camera_stream
from ..extensions import db
from ..models import ActivityLog, CheatingLog, Exam, Screenshot, User
from ..services.audit_service import log_activity
from ..services.dashboard_service import (
    candidate_summary,
    dashboard_metrics,
    recent_activity,
    recent_exams,
    recent_logs,
    recent_screenshots,
)
from ..services.exam_service import (
    create_exam_template,
    delete_exam_template,
    get_all_exam_templates,
    get_exam_template_by_id,
    parse_exam_template_form,
    prepare_exam_template_values,
    set_active_exam_template,
    update_exam_template,
)
from ..services.user_service import change_student_status, delete_student_by_id
from ..utils.security import admin_required


admin_bp = Blueprint("admin", __name__)


@admin_bp.route("/admin/dashboard")
@admin_required
def dashboard():
    return render_template(
        "admin/dashboard.html",
        metrics=dashboard_metrics(),
        candidates=candidate_summary(),
        logs=recent_logs(25),
        exams=recent_exams(20),
        activity=recent_activity(20),
    )


@admin_bp.route("/admin/students")
@admin_required
def students():
    return render_template("admin/students.html", candidates=candidate_summary())


@admin_bp.route("/admin/students/<int:user_id>")
@admin_required
def student_detail(user_id: int):
    student = db.session.get(User, user_id)
    if not student or student.role != "student":
        flash("Student not found.", "danger")
        return redirect(url_for("admin.students"))

    exams = Exam.query.filter_by(user_id=student.id).order_by(Exam.started_at.desc()).all()
    logs = CheatingLog.query.filter_by(user_id=student.id).order_by(CheatingLog.timestamp.desc()).all()
    screenshots = Screenshot.query.filter_by(user_id=student.id).order_by(Screenshot.timestamp.desc()).all()
    activity = ActivityLog.query.filter_by(user_id=student.id).order_by(ActivityLog.timestamp.desc()).limit(150).all()

    submitted = [e for e in exams if e.status == "submitted"]
    avg_score = sum(float(e.score_percent or 0) for e in submitted) / len(submitted) if submitted else 0.0
    max_risk = max((float(e.cheating_score or 0) for e in exams), default=0.0)

    return render_template(
        "admin/student_detail.html",
        student=student,
        exams=exams,
        logs=logs,
        screenshots=screenshots,
        activity=activity,
        avg_score=round(avg_score, 1),
        max_risk=round(max_risk, 1),
    )


@admin_bp.route("/admin/students/<int:user_id>/suspend", methods=["POST"])
@admin_required
def suspend_student(user_id: int):
    user = change_student_status(user_id, "suspended")
    if not user:
        flash("Student not found.", "danger")
        return redirect(url_for("admin.students"))
    log_activity(current_user.id, "student_suspended", metadata={"student_id": user.id})
    flash(f"{user.full_name} has been suspended.", "warning")
    return redirect(request.referrer or url_for("admin.students"))


@admin_bp.route("/admin/students/<int:user_id>/activate", methods=["POST"])
@admin_required
def activate_student(user_id: int):
    user = change_student_status(user_id, "active")
    if not user:
        flash("Student not found.", "danger")
        return redirect(url_for("admin.students"))
    log_activity(current_user.id, "student_activated", metadata={"student_id": user.id})
    flash(f"{user.full_name} is active again.", "success")
    return redirect(request.referrer or url_for("admin.students"))


@admin_bp.route("/admin/students/<int:user_id>/delete", methods=["POST"])
@admin_required
def delete_student(user_id: int):
    user = delete_student_by_id(user_id)
    if not user:
        flash("Student not found.", "danger")
        return redirect(url_for("admin.students"))
    log_activity(current_user.id, "student_deleted", metadata={"student_id": user.id})
    flash(f"{user.full_name} has been deleted.", "success")
    return redirect(request.referrer or url_for("admin.students"))


@admin_bp.route("/admin/exams", methods=["GET", "POST"])
@admin_required
def exams():
    if request.method == "POST":
        try:
            title, description, category, scheduled_at, duration_minutes, questions, is_active = parse_exam_template_form(
                request.form,
                request.files,
            )
        except RuntimeError as exc:
            flash(str(exc), "warning")
            return redirect(url_for("admin.exams"))
        except ValueError as exc:
            flash(str(exc), "danger")
            return redirect(url_for("admin.exams"))

        template = create_exam_template(
            title=title,
            description=description,
            category=category,
            scheduled_at=scheduled_at,
            duration_minutes=duration_minutes,
            questions=questions,
            is_active=is_active,
        )
        log_activity(current_user.id, "exam_template_created", metadata={"template_id": template.id})
        flash("Exam template created.", "success")
        return redirect(url_for("admin.exams"))

    templates = get_all_exam_templates()
    return render_template("admin/exams.html", templates=templates)


@admin_bp.route("/admin/exams/<int:template_id>/edit", methods=["GET", "POST"])
@admin_required
def edit_exam(template_id: int):
    template = get_exam_template_by_id(template_id)
    if not template:
        flash("Exam template not found.", "danger")
        return redirect(url_for("admin.exams"))

    if request.method == "POST":
        try:
            title, description, category, scheduled_at, duration_minutes, questions, is_active = parse_exam_template_form(
                request.form,
                request.files,
                default_questions_json=template.questions_json or "[]",
            )
        except RuntimeError as exc:
            flash(str(exc), "warning")
            return redirect(url_for("admin.edit_exam", template_id=template.id))
        except ValueError as exc:
            flash(str(exc), "danger")
            return redirect(url_for("admin.edit_exam", template_id=template.id))

        updated_template = update_exam_template(
            template=template,
            title=title,
            description=description,
            category=category,
            scheduled_at=scheduled_at,
            duration_minutes=duration_minutes,
            questions=questions,
            is_active=is_active,
        )
        log_activity(current_user.id, "exam_template_updated", metadata={"template_id": updated_template.id})
        flash("Exam template updated.", "success")
        return redirect(url_for("admin.exams"))

    templates = get_all_exam_templates()
    edit_values = prepare_exam_template_values(template)
    return render_template(
        "admin/exams.html",
        templates=templates,
        template_to_edit=template,
        edit_values=edit_values,
    )


@admin_bp.route("/admin/exams/<int:template_id>/delete", methods=["POST"])
@admin_required
def delete_exam(template_id: int):
    template = get_exam_template_by_id(template_id)
    if not template:
        flash("Exam template not found.", "danger")
        return redirect(url_for("admin.exams"))
    delete_exam_template(template)
    log_activity(current_user.id, "exam_template_deleted", metadata={"template_id": template.id})
    flash("Exam template deleted.", "success")
    return redirect(url_for("admin.exams"))


@admin_bp.route("/admin/exams/<int:template_id>/activate", methods=["POST"])
@admin_required
def activate_exam(template_id: int):
    template = get_exam_template_by_id(template_id)
    if not template:
        flash("Exam template not found.", "danger")
        return redirect(url_for("admin.exams"))
    set_active_exam_template(template)
    log_activity(current_user.id, "exam_template_activated", metadata={"template_id": template.id})
    flash("Active exam template updated.", "success")
    return redirect(url_for("admin.exams"))


@admin_bp.route("/admin/logs")
@admin_required
def logs():
    entries = recent_logs(300)
    return render_template("admin/logs.html", logs=entries)


@admin_bp.route("/admin/snapshots")
@admin_required
def snapshots():
    screenshots = recent_screenshots(200)
    return render_template("admin/snapshots.html", screenshots=screenshots)


@admin_bp.route("/admin/snapshots/<int:screenshot_id>/delete", methods=["POST"])
@admin_required
def delete_snapshot(screenshot_id: int):
    screenshot = db.session.get(Screenshot, screenshot_id)
    if not screenshot:
        flash("Snapshot not found.", "danger")
        return redirect(url_for("admin.snapshots"))

    stored_path = screenshot.path
    db.session.delete(screenshot)
    db.session.commit()
    _delete_snapshot_file(stored_path)
    log_activity(current_user.id, "snapshot_deleted", metadata={"screenshot_id": screenshot_id})
    flash("Snapshot deleted.", "success")
    return redirect(request.referrer or url_for("admin.snapshots"))


def _delete_snapshot_file(stored_path: str) -> None:
    static_folder = current_app.static_folder
    if not static_folder or not stored_path:
        return

    static_root = Path(static_folder).resolve()
    file_path = (static_root / stored_path).resolve()
    try:
        file_path.relative_to(static_root)
    except ValueError:
        current_app.logger.warning("Skipped snapshot delete outside static folder: %s", stored_path)
        return

    if file_path.is_file():
        try:
            file_path.unlink()
        except OSError as exc:
            current_app.logger.warning("Unable to delete snapshot file %s: %s", stored_path, exc)



@admin_bp.route("/admin/activity")
@admin_required
def activity():
    entries = recent_activity(250)
    return render_template("admin/activity.html", activity=entries)


@admin_bp.route("/video-feed")
@admin_required
def video_feed():
    return Response(local_camera_stream(), mimetype="multipart/x-mixed-replace; boundary=frame")
