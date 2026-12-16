from __future__ import annotations

import base64
import hashlib
import hmac
import json
import secrets
from datetime import datetime
from typing import Any

from flask import current_app
from flask_login import UserMixin
from werkzeug.security import check_password_hash

from app.extensions import bcrypt, db


def utc_now() -> str:
    return datetime.utcnow().isoformat(timespec="seconds")


class User(UserMixin, db.Model):
    __tablename__ = "users"

    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=False, index=True)
    roll_number = db.Column(db.String(80), unique=True, nullable=True, index=True)
    password_hash = db.Column(db.String(255), nullable=False)
    role = db.Column(db.String(20), nullable=False, index=True)
    full_name = db.Column(db.String(160), nullable=False)
    phone_number = db.Column(db.String(32), nullable=True)
    email = db.Column(db.String(180), unique=False, nullable=True, index=True)
    face_encoding_json = db.Column(db.Text, nullable=True)
    pre_exam_encoding_json = db.Column(db.Text, nullable=True)
    gaze_calibration_json = db.Column(db.Text, nullable=True)
    created_at = db.Column(db.String(32), nullable=False, default=utc_now)

    email_verified = db.Column(db.Boolean, nullable=False, default=False)
    profile_image = db.Column(db.String(255), nullable=True)
    pre_exam_image = db.Column(db.String(255), nullable=True)
    image_path = db.Column(db.String(255), nullable=True)
    verification_status = db.Column(db.String(32), nullable=False, default="pending")
    warning_count = db.Column(db.Integer, nullable=False, default=0)
    status = db.Column(db.String(20), nullable=False, default="active")
    last_login_at = db.Column(db.String(32), nullable=True)
    updated_at = db.Column(db.String(32), nullable=True)
    reset_token_hash = db.Column(db.String(255), nullable=True)
    reset_token_expires = db.Column(db.String(32), nullable=True)
    verification_token_hash = db.Column(db.String(255), nullable=True)
    verification_token_expires = db.Column(db.String(32), nullable=True)

    exams = db.relationship("Exam", back_populates="student", lazy="dynamic", cascade="all, delete-orphan")
    cheating_logs = db.relationship("CheatingLog", back_populates="user", lazy="dynamic", cascade="all, delete-orphan")
    screenshots = db.relationship("Screenshot", back_populates="user", lazy="dynamic", cascade="all, delete-orphan")
    activity_logs = db.relationship("ActivityLog", back_populates="user", lazy="dynamic", cascade="all, delete-orphan")

    @property
    def is_active(self) -> bool:  # type: ignore[override]
        return self.status == "active"

    @property
    def is_admin(self) -> bool:
        return self.role == "admin"

    @property
    def is_student(self) -> bool:
        return self.role == "student"

    def set_password(self, password: str) -> None:
        self.password_hash = bcrypt.generate_password_hash(password).decode("utf-8")

    def check_password(self, password: str) -> bool:
        if self.password_hash.startswith(("$2a$", "$2b$", "$2y$")):
            return bool(bcrypt.check_password_hash(self.password_hash, password))
        return check_password_hash(self.password_hash, password)

    def get_face_encoding(self) -> list[float] | None:
        return _decode_secure_json(self.face_encoding_json)

    def set_face_encoding(self, encoding: list[float]) -> None:
        self.face_encoding_json = _encode_secure_json(encoding)
        self.updated_at = utc_now()

    def get_pre_exam_face_encoding(self) -> list[float] | None:
        return _decode_secure_json(self.pre_exam_encoding_json)

    def set_pre_exam_face_encoding(self, encoding: list[float]) -> None:
        self.pre_exam_encoding_json = _encode_secure_json(encoding)
        self.updated_at = utc_now()

    def get_gaze_calibration(self) -> dict[str, Any] | None:
        if not self.gaze_calibration_json:
            return None
        return json.loads(self.gaze_calibration_json)

    def set_gaze_calibration(self, calibration: dict[str, Any]) -> None:
        self.gaze_calibration_json = json.dumps(calibration)
        self.updated_at = utc_now()


class ExamTemplate(db.Model):
    __tablename__ = "exam_templates"

    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(180), nullable=False)
    description = db.Column(db.Text, nullable=True)
    category = db.Column(db.String(80), nullable=False, default="Data Analysis")
    scheduled_at = db.Column(db.String(32), nullable=True)
    duration_seconds = db.Column(db.Integer, nullable=False, default=1800)
    questions_json = db.Column(db.Text, nullable=False, default="[]")
    is_active = db.Column(db.Boolean, nullable=False, default=True)
    created_at = db.Column(db.String(32), nullable=False, default=utc_now)
    updated_at = db.Column(db.String(32), nullable=True)

    def questions(self) -> list[dict[str, Any]]:
        return json.loads(self.questions_json or "[]")

    def set_questions(self, questions: list[dict[str, Any]]) -> None:
        self.questions_json = json.dumps(questions)
        self.updated_at = utc_now()


class Exam(db.Model):
    __tablename__ = "exams"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    title = db.Column(db.String(180), nullable=False)
    started_at = db.Column(db.String(32), nullable=False, default=utc_now)
    submitted_at = db.Column(db.String(32), nullable=True)
    duration_seconds = db.Column(db.Integer, nullable=False)
    total_questions = db.Column(db.Integer, nullable=False, default=0)
    correct_answers = db.Column(db.Integer, nullable=False, default=0)
    score_percent = db.Column(db.Float, nullable=False, default=0)
    cheating_score = db.Column(db.Float, nullable=False, default=0)
    status = db.Column(db.String(32), nullable=False, default="in_progress", index=True)
    answers_json = db.Column(db.Text, nullable=False, default="{}")

    template_id = db.Column(db.Integer, db.ForeignKey("exam_templates.id"), nullable=True)
    device_check_passed = db.Column(db.Boolean, nullable=False, default=False)
    browser_info = db.Column(db.Text, nullable=True)
    microphone_noise_score = db.Column(db.Float, nullable=False, default=0)

    student = db.relationship("User", back_populates="exams")
    template = db.relationship("ExamTemplate", lazy="joined")
    logs = db.relationship("CheatingLog", back_populates="exam", lazy="dynamic")

    def answers(self) -> dict[str, str]:
        return json.loads(self.answers_json or "{}")

    def set_answers(self, answers: dict[str, str]) -> None:
        self.answers_json = json.dumps(answers)


class CheatingLog(db.Model):
    __tablename__ = "cheating_logs"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    exam_id = db.Column(db.Integer, db.ForeignKey("exams.id", ondelete="SET NULL"), nullable=True)
    event_type = db.Column(db.String(80), nullable=False, index=True)
    severity = db.Column(db.String(24), nullable=False, index=True)
    confidence = db.Column(db.Float, nullable=False, default=0)
    message = db.Column(db.Text, nullable=False)
    timestamp = db.Column(db.String(32), nullable=False, default=utc_now, index=True)
    screenshot_path = db.Column(db.String(255), nullable=True)
    metadata_json = db.Column(db.Text, nullable=False, default="{}")
    risk_score = db.Column(db.Float, nullable=False, default=0)
    warning_level = db.Column(db.Integer, nullable=False, default=1)
    score_delta = db.Column(db.Float, nullable=False, default=0)

    user = db.relationship("User", back_populates="cheating_logs", lazy="joined")
    exam = db.relationship("Exam", back_populates="logs")

    def metadata_dict(self) -> dict[str, Any]:
        return json.loads(self.metadata_json or "{}")


class Screenshot(db.Model):
    __tablename__ = "screenshots"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    exam_id = db.Column(db.Integer, db.ForeignKey("exams.id", ondelete="SET NULL"), nullable=True)
    path = db.Column(db.String(255), nullable=False)
    reason = db.Column(db.String(120), nullable=False)
    timestamp = db.Column(db.String(32), nullable=False, default=utc_now)

    user = db.relationship("User", back_populates="screenshots", lazy="joined")
    exam = db.relationship("Exam", lazy="joined")


class ActivityLog(db.Model):
    __tablename__ = "activity_logs"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    exam_id = db.Column(db.Integer, db.ForeignKey("exams.id", ondelete="SET NULL"), nullable=True)
    activity = db.Column(db.String(120), nullable=False, index=True)
    timestamp = db.Column(db.String(32), nullable=False, default=utc_now)
    metadata_json = db.Column(db.Text, nullable=False, default="{}")
    confidence_score = db.Column(db.Float, nullable=False, default=0)
    remarks = db.Column(db.Text, nullable=True)

    user = db.relationship("User", back_populates="activity_logs", lazy="joined")
    exam = db.relationship("Exam", lazy="joined")

    def metadata_dict(self) -> dict[str, Any]:
        return json.loads(self.metadata_json or "{}")


def _encoding_secret() -> bytes:
    try:
        secret = current_app.config.get("FACE_ENCODING_SECRET") or current_app.config.get("SECRET_KEY")
    except RuntimeError:
        secret = None
    return str(secret or "dev-change-this-secret-key").encode("utf-8")


def _keystream(secret: bytes, nonce: bytes, length: int) -> bytes:
    blocks: list[bytes] = []
    counter = 0
    while sum(len(block) for block in blocks) < length:
        blocks.append(hashlib.blake2b(nonce + counter.to_bytes(4, "big"), key=secret, digest_size=64).digest())
        counter += 1
    return b"".join(blocks)[:length]


def _encode_secure_json(value: Any) -> str:
    plaintext = json.dumps(value, separators=(",", ":")).encode("utf-8")
    nonce = secrets.token_bytes(16)
    secret = _encoding_secret()
    stream = _keystream(secret, nonce, len(plaintext))
    ciphertext = bytes(left ^ right for left, right in zip(plaintext, stream))
    tag = hmac.new(secret, nonce + ciphertext, hashlib.sha256).digest()
    return json.dumps(
        {
            "v": 1,
            "nonce": base64.b64encode(nonce).decode("ascii"),
            "ciphertext": base64.b64encode(ciphertext).decode("ascii"),
            "tag": base64.b64encode(tag).decode("ascii"),
        },
        separators=(",", ":"),
    )


def _decode_secure_json(value: str | None) -> Any:
    if not value:
        return None
    payload = json.loads(value)
    if not isinstance(payload, dict) or payload.get("v") != 1:
        return payload

    nonce = base64.b64decode(payload["nonce"])
    ciphertext = base64.b64decode(payload["ciphertext"])
    expected_tag = base64.b64decode(payload["tag"])
    secret = _encoding_secret()
    actual_tag = hmac.new(secret, nonce + ciphertext, hashlib.sha256).digest()
    if not hmac.compare_digest(actual_tag, expected_tag):
        return None
    stream = _keystream(secret, nonce, len(ciphertext))
    plaintext = bytes(left ^ right for left, right in zip(ciphertext, stream))
    return json.loads(plaintext.decode("utf-8"))
