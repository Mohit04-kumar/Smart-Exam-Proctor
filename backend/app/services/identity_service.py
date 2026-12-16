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
        strict_pose=False,
        challenge=challenge,
    )
    return result.as_dict()


def enroll_live_face(user: User, image_data: str, roll_number: str) -> dict[str, Any]:
    frame, result, _analysis = face_validation_service.validate_capture(image_data, strict_pose=False)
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
    
    motion_liveness = False
    if challenge and comparison.get("matched") and not result.spoof:
        metrics = result.metrics or {}
        ear = metrics.get("eye_aspect_ratio")
        pose = metrics.get("head_pose") or {}
        yaw = float(pose.get("yaw", 0.0) or 0.0)
        pitch = float(pose.get("pitch", 0.0) or 0.0)
        if not finalize:
            prev_ear_max = session.get("precheck_ear_max")
            prev_yaw = session.get("precheck_base_yaw")
            prev_pitch = session.get("precheck_base_pitch")
            if ear is not None:
                if prev_ear_max is None:
                    session["precheck_ear_max"] = float(ear)
                else:
                    session["precheck_ear_max"] = max(float(prev_ear_max), float(ear))
                    if float(prev_ear_max) - float(ear) >= 0.035:
                        motion_liveness = True
            if prev_yaw is None or prev_pitch is None:
                session["precheck_base_yaw"] = yaw
                session["precheck_base_pitch"] = pitch
            elif abs(yaw - float(prev_yaw)) >= 3.5 or abs(pitch - float(prev_pitch)) >= 3.5:
                motion_liveness = True

    liveness_confirmed = bool(
        challenge
        and (result.challenge_passed or motion_liveness)
        and comparison.get("matched")
        and not result.spoof
    )
    
    if liveness_confirmed:
        first_confirmation = not session.get("liveness_confirmed")
        session["liveness_confirmed"] = True
        session["liveness_verified_user_id"] = user.id
        session["spoof_detected"] = False
        session["spoof_detected_user_id"] = user.id
        if first_confirmation:
            log_activity(
                user.id,
                "liveness_confirmed",
                confidence_score=confidence,
                remarks="Single lightweight liveness challenge passed.",
                metadata={"challenge": challenge, "quality": result.as_dict()},
            )
    if result.spoof and not liveness_confirmed:
        session["spoof_detected"] = True
        session["spoof_detected_user_id"] = user.id
    if verified and finalize:
        session.pop("precheck_ear_max", None)
        session.pop("precheck_base_yaw", None)
        session.pop("precheck_base_pitch", None)
        user.verification_status = "verified"
        user.set_pre_exam_face_encoding(face_validation_service.generate_face_encoding(frame))
        user.pre_exam_image = face_validation_service.save_live_face_image(frame, user.roll_number or user.username, prefix="preexam")
        user.updated_at = utc_now()
        db.session.commit()
        session["identity_verified"] = True
        session["identity_verified_user_id"] = user.id
        session["spoof_detected"] = False
        session["spoof_detected_user_id"] = user.id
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
        "liveness_confirmed": liveness_confirmed or liveness_confirmed_for_session(user),
        "spoof_passed": not result.spoof,
        "warning_count": int(user.warning_count or 0),
    }


def identity_verified_for_session(user: User) -> bool:
    return bool(
        session.get("identity_verified")
        and session.get("identity_verified_user_id") == user.id
        and user.verification_status == "verified"
    )


def liveness_confirmed_for_session(user: User) -> bool:
    return bool(
        session.get("liveness_confirmed")
        and session.get("liveness_verified_user_id") == user.id
        and not spoof_detected_for_session(user)
    )


def spoof_detected_for_session(user: User) -> bool:
    return bool(
        session.get("spoof_detected")
        and session.get("spoof_detected_user_id") == user.id
    )


def clear_identity_session() -> None:
    session.pop("identity_verified", None)
    session.pop("identity_verified_user_id", None)
    session.pop("liveness_confirmed", None)
    session.pop("liveness_verified_user_id", None)
    session.pop("spoof_detected", None)
    session.pop("spoof_detected_user_id", None)
    session.pop("precheck_ear_max", None)
    session.pop("precheck_base_yaw", None)
    session.pop("precheck_base_pitch", None)
