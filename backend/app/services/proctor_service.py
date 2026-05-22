from __future__ import annotations

import json
from typing import Any

import numpy as np
from app.ai_modules import ProctoringEngine
from app.ai_modules.webcam import decode_base64_image, save_frame_screenshot
from app.extensions import db
from app.models import CheatingLog, Exam, Screenshot, User, utc_now
from app.services.audit_service import log_activity
from app.services.exam_service import update_exam_risk

proctor_engine = ProctoringEngine()


def _should_log_event(user_id: int, exam_id: int, event: dict[str, Any]) -> bool:
    if event.get("severity") == "info":
        return False
    return True


def process_proctor_frame(user: User, exam: Exam, payload: dict[str, Any]) -> dict[str, Any]:
    image_data = payload.get("image")
    if not image_data:
        raise ValueError("image is required")

    frame = decode_base64_image(str(image_data))
    reference = user.get_face_encoding()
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
        tab_switch_count=int(payload.get("tab_switch_count", 0)),
        audio_noise_level=float(payload.get("audio_noise_level", 0.0) or 0.0),
        reference_encoding=reference_encoding,
        calibration=calibration,
    )

    logged_events: list[dict[str, Any]] = []
    screenshot_path: str | None = None
    for event in result.get("events", []):
        if not _should_log_event(user.id, exam.id, event):
            continue

        event_screenshot_path = None
        if event.get("severity") in {"high", "critical"}:
            event_screenshot_path = save_frame_screenshot(frame, user.id, exam.id, event.get("event_type", "event"))
            screenshot_path = event_screenshot_path
            db.session.add(
                Screenshot(
                    user_id=user.id,
                    exam_id=exam.id,
                    path=event_screenshot_path,
                    reason=event.get("event_type", "event"),
                    timestamp=utc_now(),
                )
            )

        db.session.add(
            CheatingLog(
                user_id=user.id,
                exam_id=exam.id,
                event_type=event.get("event_type", "unknown"),
                severity=event.get("severity", "low"),
                confidence=float(event.get("confidence", 0.0) or 0.0),
                message=event.get("message", ""),
                timestamp=utc_now(),
                screenshot_path=event_screenshot_path,
                metadata_json=json.dumps(event.get("metadata", {})),
                risk_score=float(result.get("cheating_score", 0.0) or 0.0),
            )
        )
        logged_events.append(event)

    db.session.commit()
    update_exam_risk(
        exam,
        float(result.get("cheating_score", 0.0) or 0.0),
        microphone_noise_score=float(result.get("audio", {}).get("noise_level", 0.0) or 0.0),
    )

    result["logged_events"] = logged_events
    result["screenshot_path"] = screenshot_path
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
    return proctor_engine.get_score(user_id, exam_id)
