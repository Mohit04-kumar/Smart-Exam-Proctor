from __future__ import annotations

from flask import Blueprint, flash, redirect, render_template, request, session, url_for
from flask_login import current_user, login_user, logout_user

from app.services.user_service import (
    authenticate_user,
    find_user_by_identifier,
    get_user_by_id,
    is_email_available,
    is_username_available,
    record_user_login,
    register_student,
)
from app.services.audit_service import log_activity
from app.services.email_service import (
    clear_reset_token,
    send_password_reset_email,
    send_verification_email,
    verify_reset_token,
    verify_user_email_token,
)
from app.utils.security import request_ip


auth_bp = Blueprint("auth", __name__)


@auth_bp.route("/login", methods=["GET", "POST"])
def login():
    if current_user.is_authenticated:
        return redirect(url_for("admin.dashboard" if current_user.role == "admin" else "student.dashboard"))

    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")
        role = request.form.get("role", "student")
        remember = bool(request.form.get("remember"))
        user = authenticate_user(username, password, role)
        if not user:
            flash("Invalid credentials or selected role.", "danger")
            return render_template("auth/login.html")

        login_user(user, remember=remember)
        record_user_login(user)
        log_activity(user.id, "login", metadata={"role": user.role, "ip": request_ip()})
        return redirect(url_for("admin.dashboard" if user.role == "admin" else "student.dashboard"))

    return render_template("auth/login.html")


@auth_bp.route("/register", methods=["GET", "POST"])
def register():
    if current_user.is_authenticated:
        return redirect(url_for("student.dashboard"))

    if request.method == "POST":
        full_name = request.form.get("full_name", "").strip()
        username = request.form.get("username", "").strip()
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        confirm_password = request.form.get("confirm_password", "")
        if not all([full_name, username, email, password]):
            flash("All fields are required.", "danger")
            return render_template("auth/register.html")
        if password != confirm_password:
            flash("Passwords do not match.", "danger")
            return render_template("auth/register.html")
        if not is_username_available(username):
            flash("That username is already registered.", "danger")
            return render_template("auth/register.html")
        if not is_email_available(email):
            flash("That email is already registered.", "danger")
            return render_template("auth/register.html")

        user = register_student(full_name, username, email, password)
        log_activity(user.id, "student_registered", metadata={"ip": request_ip()})
        send_verification_email(user)
        flash("Account created. Check your email, or logs/app.log in development, to verify it.", "success")
        return redirect(url_for("auth.login"))

    return render_template("auth/register.html")


@auth_bp.route("/logout")
def logout():
    if current_user.is_authenticated:
        log_activity(current_user.id, "logout")
    logout_user()
    session.clear()
    flash("Signed out successfully.", "success")
    return redirect(url_for("auth.login"))


@auth_bp.route("/forgot-password", methods=["GET", "POST"])
def forgot_password():
    if request.method == "POST":
        identifier = request.form.get("identifier", "").strip().lower()
        user = find_user_by_identifier(identifier)
        if user:
            send_password_reset_email(user)
            log_activity(user.id, "password_reset_requested", metadata={"ip": request_ip()})
        flash("If an account matches that information, a reset link has been sent.", "success")
        return redirect(url_for("auth.login"))
    return render_template("auth/forgot_password.html")


@auth_bp.route("/reset-password/<int:user_id>/<token>", methods=["GET", "POST"])
def reset_password(user_id: int, token: str):
    user = get_user_by_id(user_id)
    if not user or not verify_reset_token(user, token):
        flash("The reset link is invalid or expired.", "danger")
        return redirect(url_for("auth.forgot_password"))
    if request.method == "POST":
        password = request.form.get("password", "")
        confirm_password = request.form.get("confirm_password", "")
        if len(password) < 8:
            flash("Password must be at least 8 characters.", "danger")
            return render_template("auth/reset_password.html", user=user, token=token)
        if password != confirm_password:
            flash("Passwords do not match.", "danger")
            return render_template("auth/reset_password.html", user=user, token=token)
        user.set_password(password)
        clear_reset_token(user)
        log_activity(user.id, "password_reset_completed")
        flash("Password updated. You can sign in now.", "success")
        return redirect(url_for("auth.login"))
    return render_template("auth/reset_password.html", user=user, token=token)


@auth_bp.route("/verify-email/<int:user_id>/<token>")
def verify_email(user_id: int, token: str):
    user = get_user_by_id(user_id)
    if user and verify_user_email_token(user, token):
        log_activity(user.id, "email_verified")
        flash("Email verified successfully.", "success")
    else:
        flash("Verification link is invalid or expired.", "danger")
    return redirect(url_for("auth.login"))


@auth_bp.route("/theme", methods=["POST"])
def theme():
    requested_theme = request.form.get("theme", "dark")
    session["theme"] = "light" if requested_theme == "light" else "dark"
    return redirect(request.referrer or url_for("index"))
