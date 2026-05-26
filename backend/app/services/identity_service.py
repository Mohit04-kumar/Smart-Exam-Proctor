from __future__ import annotations

from typing import Any

from flask import session

from app.ai_modules.face_validation import FaceValidationService
from app.extensions import db
from app.models import User, utc_now
from app.services.audit_service import log_activity


face_validation_service = FaceValidationService()


def validate_live_face(image_data: str, challenge: str | None = None) -> dict[str, Any]:
    _frame, result, _analysis = face_validation_service.validate_capture(
        image_data,
        strict_pose=challenge is None,
        challenge=challenge,
    )
    return result.as_dict()


def enroll_live_face(user: User, image_data: str, roll_number: str) -> dict[str, Any]:
    frame, result, _analysis = face_validation_service.validate_capture(image_data, strict_pose=True)
    if not result.valid:
        raise ValueError(result.message)
    encoding = face_validation_service.generate_face_encoding(frame)
    image_path = face_validation_service.save_live_face_image(frame, roll_number)
    user.set_face_encoding(encoding)
    user.profile_image = image_path
    user.image_path = image_path
    user.verification_status = "enrolled"
    user.updated_at = utc_now()
    db.session.commit()
    log_activity(
        user.id,
        "live_face_enrolled",
        confidence_score=result.confidence,
        remarks=result.message,
        metadata={"quality": result.as_dict()},
    )
    return {**result.as_dict(), "image_path": image_path}


def verify_live_identity(
    user: User,
    image_data: str,
    challenge: str | None = None,
    finalize: bool = True,
) -> dict[str, Any]:
    reference = user.get_face_encoding()
    if not reference:
        raise ValueError("No registered face profile is available for this student.")
    frame, result, _analysis = face_validation_service.validate_capture(
        image_data,
        strict_pose=False,
        challenge=challenge,
    )
    comparison = face_validation_service.compare_face(frame, reference)
    verified = bool(result.valid and comparison.get("matched"))
    confidence = float(comparison.get("confidence", 0.0) or 0.0)
    if verified and finalize:
        user.verification_status = "verified"
        user.set_pre_exam_face_encoding(face_validation_service.generate_face_encoding(frame))
        user.pre_exam_image = face_validation_service.save_live_face_image(frame, user.roll_number or user.username, prefix="preexam")
        user.updated_at = utc_now()
        db.session.commit()
        session["identity_verified"] = True
        session["identity_verified_user_id"] = user.id
        log_activity(
            user.id,
            "identity_verified",
            confidence_score=confidence,
            remarks="Pre-exam live identity verification passed.",
            metadata={"comparison": comparison, "quality": result.as_dict()},
        )
    elif finalize:
        user.verification_status = "failed"
        user.warning_count = int(user.warning_count or 0) + 1
        user.updated_at = utc_now()
        db.session.commit()
        log_activity(
            user.id,
            "identity_verification_failed",
            confidence_score=confidence,
            remarks=comparison.get("message", result.message),
            metadata={"comparison": comparison, "quality": result.as_dict()},
        )
    return {
        "verified": verified,
        "quality": result.as_dict(),
        "comparison": comparison,
        "confidence": confidence,
        "warning_count": int(user.warning_count or 0),
    }


def identity_verified_for_session(user: User) -> bool:
    return bool(
        session.get("identity_verified")
        and session.get("identity_verified_user_id") == user.id
        and user.verification_status == "verified"
    )


def clear_identity_session() -> None:
    session.pop("identity_verified", None)
    session.pop("identity_verified_user_id", None)
