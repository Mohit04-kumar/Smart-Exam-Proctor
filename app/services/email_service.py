from __future__ import annotations

from datetime import datetime, timedelta

from flask import current_app, url_for
from flask_mail import Message

from app.extensions import db, mail
from app.models import User, utc_now
from app.utils.security import generate_token, hash_token, token_matches


def create_verification_link(user: User) -> str:
    token = generate_token()
    user.verification_token_hash = hash_token(token)
    user.verification_token_expires = _expires_in(hours=24)
    db.session.commit()
    return url_for("auth.verify_email", user_id=user.id, token=token, _external=True)


def create_reset_link(user: User) -> str:
    token = generate_token()
    user.reset_token_hash = hash_token(token)
    user.reset_token_expires = _expires_in(hours=1)
    db.session.commit()
    return url_for("auth.reset_password", user_id=user.id, token=token, _external=True)


def send_verification_email(user: User) -> None:
    link = create_verification_link(user)
    send_or_log(
        recipient=user.email or "",
        subject="Verify your Smart Exam Proctor account",
        body=(
            f"Hello {user.full_name},\n\n"
            f"Verify your account using this secure link:\n{link}\n\n"
            "This link expires in 24 hours."
        ),
        fallback_label="email_verification_link",
        fallback_link=link,
    )


def send_password_reset_email(user: User) -> None:
    link = create_reset_link(user)
    send_or_log(
        recipient=user.email or "",
        subject="Reset your Smart Exam Proctor password",
        body=(
            f"Hello {user.full_name},\n\n"
            f"Reset your password using this secure link:\n{link}\n\n"
            "This link expires in 1 hour."
        ),
        fallback_label="password_reset_link",
        fallback_link=link,
    )


def verify_user_email_token(user: User, token: str) -> bool:
    if not _not_expired(user.verification_token_expires):
        return False
    if not token_matches(token, user.verification_token_hash):
        return False
    user.email_verified = True
    user.verification_token_hash = None
    user.verification_token_expires = None
    user.updated_at = utc_now()
    db.session.commit()
    return True


def verify_reset_token(user: User, token: str) -> bool:
    if not _not_expired(user.reset_token_expires):
        return False
    return token_matches(token, user.reset_token_hash)


def clear_reset_token(user: User) -> None:
    user.reset_token_hash = None
    user.reset_token_expires = None
    user.updated_at = utc_now()
    db.session.commit()


def send_or_log(
    recipient: str,
    subject: str,
    body: str,
    fallback_label: str,
    fallback_link: str,
) -> None:
    if current_app.config.get("MAIL_SERVER") and recipient:
        message = Message(subject=subject, recipients=[recipient], body=body)
        mail.send(message)
        return
    current_app.logger.info("%s=%s", fallback_label, fallback_link)


def _expires_in(hours: int) -> str:
    return (datetime.utcnow() + timedelta(hours=hours)).isoformat(timespec="seconds")


def _not_expired(value: str | None) -> bool:
    if not value:
        return False
    try:
        return datetime.fromisoformat(value) >= datetime.utcnow()
    except ValueError:
        return False
