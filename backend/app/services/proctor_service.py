from __future__ import annotations

import json
from typing import Any

import numpy as np
from flask import current_app
from app.ai_modules import ProctoringEngine
from app.ai_modules.webcam import decode_base64_image, save_frame_screenshot
from app.extensions import db
from app.models import CheatingLog, Exam, Screenshot, User, utc_now
from app.services.audit_service import log_activity
from app.services.exam_service import update_exam_risk

proctor_engine = ProctoringEngine()


def _sync_engine_config() -> None:
    proctor_engine.cooldown_seconds = max(
        4,
        int(current_app.config.get("PROCTOR_EVENT_COOLDOWN_SECONDS", proctor_engine.cooldown_seconds)),
    )


def _should_log_event(user_id: int, exam_id: int, event: dict[str, Any]) -> bool:
    if event.get("severity") == "info":
        return False
    if int(event.get("warning_level", 1) or 1) < 1:
        return False
    return True


def _persist_proctor_events(
    user: User,
    exam: Exam,
    events: list[dict[str, Any]],
    risk_score: float,
    frame: np.ndarray | None = None,
) -> tuple[list[dict[str, Any]], str | None]:
    logged_events: list[dict[str, Any]] = []
    screenshot_path: str | None = None

    for event in events:
        if not _should_log_event(user.id, exam.id, event):
            continue

        warning_level = int(event.get("warning_level", 1) or 1)
        event_type = str(event.get("event_type", "unknown"))
        severity = str(event.get("severity", "low")).lower()
        confidence = float(event.get("confidence", 0.0) or 0.0)
        timestamp = utc_now()
        event_screenshot_path = None
        if frame is not None and (
            warning_level >= 2
            or severity in {"medium", "high", "critical"}
            or event_type in {
                "no_face",
                "multiple_person",
                "mobile_phone",
                "book_detected",
                "paper_detected",
                "electronic_device",
                "identity_mismatch",
            }
        ):
            event_screenshot_path = save_frame_screenshot(frame, user.id, exam.id, event_type)
            screenshot_path = event_screenshot_path
            db.session.add(
                Screenshot(
                    user_id=user.id,
                    exam_id=exam.id,
                    path=event_screenshot_path,
                    reason=event_type,
                    timestamp=timestamp,
                )
            )

        db.session.add(
            CheatingLog(
                user_id=user.id,
                exam_id=exam.id,
                event_type=event_type,
                severity=severity,
                confidence=confidence,
                message=event.get("message", ""),
                timestamp=timestamp,
                screenshot_path=event_screenshot_path,
                metadata_json=json.dumps(event.get("metadata", {})),
                risk_score=float(risk_score or 0.0),
                warning_level=warning_level,
                score_delta=float(event.get("score_delta", 0.0) or 0.0),
            )
        )
        log_activity(
            user.id,
            f"proctor_{event_type}",
            exam_id=exam.id,
            metadata={
                "severity": severity,
                "warning_level": warning_level,
                "score_delta": event.get("score_delta", 0.0),
                "risk_score": risk_score,
            },
        )
        logged_events.append(
            {
                **event,
                "event_type": event_type,
                "event": event_type,
                "severity": severity,
                "severity_label": severity.title(),
                "confidence": confidence,
                "confidence_score": round(confidence * 100, 2),
                "description": event.get("message", ""),
                "timestamp": timestamp,
            }
        )

    if logged_events:
        user.warning_count = int(user.warning_count or 0) + sum(
            1 for event in logged_events if int(event.get("warning_level", 1) or 1) >= 2
        )
        user.updated_at = utc_now()

    db.session.commit()
    return logged_events, screenshot_path


def process_proctor_frame(user: User, exam: Exam, payload: dict[str, Any]) -> dict[str, Any]:
    _sync_engine_config()
    proctor_engine.hydrate_score(user.id, exam.id, float(exam.cheating_score or 0.0))
    image_data = payload.get("image")
    if not image_data:
        raise ValueError("image is required")

    try:
        tab_switch_count = int(payload.get("tab_switch_count", 0) or 0)
        audio_noise_level = float(payload.get("audio_noise_level", 0.0) or 0.0)
    except (TypeError, ValueError) as exc:
        raise ValueError("Invalid numeric proctor telemetry value.") from exc

    frame = decode_base64_image(str(image_data))
    reference = user.get_pre_exam_face_encoding() or user.get_face_encoding()
    reference_encoding = np.array(reference) if reference else None

    if reference_encoding is None:
        generated = proctor_engine.face_tracker.generate_face_encoding(frame)
        if generated:
            user.set_face_encoding(generated)
            db.session.commit()
            log_activity(user.id, "identity_reference_saved", exam_id=exam.id)

    calibration = user.get_gaze_calibration()
    result = proctor_engine.process_frame(
        frame=frame,
        user_id=user.id,
        exam_id=exam.id,
        fullscreen=bool(payload.get("fullscreen", True)),
        visibility_state=str(payload.get("visibility_state", "visible")),
        tab_switch_count=tab_switch_count,
        audio_noise_level=audio_noise_level,
        reference_encoding=reference_encoding,
        calibration=calibration,
    )

    logged_events, screenshot_path = _persist_proctor_events(
        user,
        exam,
        result.get("events", []),
        float(result.get("cheating_score", 0.0) or 0.0),
        frame=frame,
    )
    update_exam_risk(
        exam,
        float(result.get("cheating_score", 0.0) or 0.0),
        microphone_noise_score=float(result.get("audio", {}).get("noise_level", 0.0) or 0.0),
    )

    result["logged_events"] = logged_events
    result["screenshot_path"] = screenshot_path
    return result


def record_browser_proctor_event(user: User, exam: Exam, payload: dict[str, Any]) -> dict[str, Any]:
    _sync_engine_config()
    proctor_engine.hydrate_score(user.id, exam.id, float(exam.cheating_score or 0.0))
    event_type = str(payload.get("event_type", "")).strip()
    metadata = payload.get("metadata") if isinstance(payload.get("metadata"), dict) else {}
    try:
        tab_switch_count = int(payload.get("tab_switch_count", 0) or 0)
    except (TypeError, ValueError) as exc:
        raise ValueError("Invalid tab_switch_count value.") from exc
    metadata = {
        **metadata,
        "fullscreen": bool(payload.get("fullscreen", False)),
        "visibility_state": str(payload.get("visibility_state", "")),
        "tab_switch_count": tab_switch_count,
    }
    result = proctor_engine.record_browser_event(user.id, exam.id, event_type, metadata)
    logged_events, _screenshot_path = _persist_proctor_events(
        user,
        exam,
        result.get("events", []),
        float(result.get("cheating_score", 0.0) or 0.0),
    )
    update_exam_risk(exam, float(result.get("cheating_score", 0.0) or 0.0))
    result["logged_events"] = logged_events
    return result


def analyze_gaze_calibration(image_data: str) -> dict[str, Any]:
    frame = decode_base64_image(str(image_data))
    face_result = proctor_engine.face_tracker.analyze(frame)
    landmarks = face_result.get("landmarks")
    if not landmarks or len(landmarks) <= max(proctor_engine.eye_tracker.RIGHT_IRIS):
        raise ValueError(
            "No face mesh detected. Adjust lighting and ensure your face is fully visible."
        )

    left_ratio = proctor_engine.eye_tracker._iris_horizontal_ratio(
        landmarks,
        proctor_engine.eye_tracker.LEFT_IRIS,
        proctor_engine.eye_tracker.LEFT_EYE_OUTER,
        proctor_engine.eye_tracker.LEFT_EYE_INNER,
    )
    right_ratio = proctor_engine.eye_tracker._iris_horizontal_ratio(
        landmarks,
        proctor_engine.eye_tracker.RIGHT_IRIS,
        proctor_engine.eye_tracker.RIGHT_EYE_INNER,
        proctor_engine.eye_tracker.RIGHT_EYE_OUTER,
    )
    horizontal = float(np.mean([left_ratio, right_ratio]))
    vertical_ratio = proctor_engine.eye_tracker._iris_vertical_ratio(
        landmarks,
        proctor_engine.eye_tracker.LEFT_IRIS,
    )
    return {
        "success": True,
        "horizontal": horizontal,
        "vertical": vertical_ratio,
    }


def save_gaze_calibration(user: User, calibration: dict[str, Any]) -> None:
    if not calibration or not isinstance(calibration, dict):
        raise ValueError("calibration data is required")
    user.set_gaze_calibration(calibration)
    db.session.commit()
    log_activity(user.id, "gaze_calibration_saved")


def get_proctor_score(user_id: int, exam_id: int) -> float:
    exam = db.session.get(Exam, exam_id)
    persisted = float(exam.cheating_score or 0.0) if exam and exam.user_id == user_id else 0.0
    return max(proctor_engine.get_score(user_id, exam_id), persisted)
