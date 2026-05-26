from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

import cv2
import numpy as np
from flask import current_app

from .face_tracker import FaceTracker
from .webcam import decode_base64_image

try:
    import face_recognition
except ImportError:  # pragma: no cover
    face_recognition = None


@dataclass
class FaceValidationResult:
    valid: bool
    message: str
    guidance: str
    confidence: float
    metrics: dict[str, Any]
    face_box: dict[str, float] | None = None
    challenge_passed: bool = False

    def as_dict(self) -> dict[str, Any]:
        return {
            "valid": self.valid,
            "message": self.message,
            "guidance": self.guidance,
            "confidence": round(self.confidence, 2),
            "metrics": self.metrics,
            "face_box": self.face_box,
            "challenge_passed": self.challenge_passed,
        }


class FaceValidationService:
    """Live face quality checks used by enrollment and identity verification."""

    KEY_LANDMARKS = {
        "left_eye": 33,
        "right_eye": 263,
        "nose": 1,
        "mouth": 13,
        "chin": 152,
    }

    def __init__(self) -> None:
        self.face_tracker = FaceTracker(max_faces=3)

    def validate_capture(
        self,
        image_data: str,
        *,
        strict_pose: bool = True,
        challenge: str | None = None,
    ) -> tuple[np.ndarray, FaceValidationResult, dict[str, Any]]:
        frame = decode_base64_image(image_data)
        analysis = self.face_tracker.analyze(frame)
        result = self._validate_frame(frame, analysis, strict_pose=strict_pose, challenge=challenge)
        return frame, result, analysis

    def generate_face_encoding(self, frame: np.ndarray) -> list[float]:
        if face_recognition is None:
            raise ValueError("face_recognition is not installed.")
        rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        boxes = face_recognition.face_locations(rgb, model="hog")
        if len(boxes) != 1:
            raise ValueError("Exactly one face is required for face encoding.")
        encodings = face_recognition.face_encodings(rgb, known_face_locations=boxes)
        if not encodings:
            raise ValueError("Unable to generate a reliable face encoding.")
        return encodings[0].astype(float).tolist()

    def compare_face(self, frame: np.ndarray, reference_encoding: list[float]) -> dict[str, Any]:
        if face_recognition is None:
            return {
                "available": False,
                "matched": False,
                "confidence": 0.0,
                "message": "face_recognition is not installed.",
            }
        rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        boxes = face_recognition.face_locations(rgb, model="hog")
        if len(boxes) != 1:
            return {
                "available": True,
                "matched": False,
                "confidence": 0.0,
                "message": "Exactly one visible face is required.",
            }
        encodings = face_recognition.face_encodings(rgb, known_face_locations=boxes)
        if not encodings:
            return {
                "available": True,
                "matched": False,
                "confidence": 0.0,
                "message": "Unable to generate live face encoding.",
            }
        distance = float(face_recognition.face_distance([np.array(reference_encoding)], encodings[0])[0])
        confidence = max(0.0, min(1.0, 1.0 - distance))
        return {
            "available": True,
            "matched": distance <= 0.48,
            "confidence": round(confidence * 100, 2),
            "distance": round(distance, 4),
            "message": "Identity matched." if distance <= 0.48 else "Face does not match the registered identity.",
        }

    def save_live_face_image(self, frame: np.ndarray, roll_number: str, prefix: str = "live") -> str:
        safe_roll = "".join(ch if ch.isalnum() or ch in ("-", "_") else "_" for ch in roll_number)
        file_name = f"{prefix}_{safe_roll}_{cv2.getTickCount()}.jpg"
        upload_dir = Path(current_app.config["PROFILE_UPLOAD_FOLDER"])
        upload_dir.mkdir(parents=True, exist_ok=True)
        output_path = upload_dir / file_name
        cv2.imwrite(str(output_path), frame, [int(cv2.IMWRITE_JPEG_QUALITY), 88])
        return f"uploads/profiles/{file_name}"

    def _validate_frame(
        self,
        frame: np.ndarray,
        analysis: dict[str, Any],
        *,
        strict_pose: bool,
        challenge: str | None,
    ) -> FaceValidationResult:
        height, width = frame.shape[:2]
        landmarks = analysis.get("landmarks") or []
        face_count = int(analysis.get("face_count", 0) or 0)
        messages: list[str] = []
        guidance = "Hold steady"

        brightness = self._brightness(frame)
        blur_score = self._blur_score(frame)
        metrics: dict[str, Any] = {
            "face_count": face_count,
            "brightness": round(brightness, 2),
            "blur_score": round(blur_score, 2),
            "head_pose": analysis.get("head_pose", {}),
            "head_direction": analysis.get("head_direction", "unknown"),
        }

        if face_count == 0 or not landmarks:
            return FaceValidationResult(False, "No face detected.", "Move into camera view", 0.0, metrics)
        if face_count > 1:
            return FaceValidationResult(False, "Multiple faces detected.", "Only one face allowed", 0.0, metrics)

        face_box = self._landmark_box(landmarks, width, height)
        metrics.update(face_box)
        size_ratio = float(face_box["area_ratio"])
        center_offset = float(face_box["center_offset"])
        visibility = self._landmark_visibility(landmarks)
        keypoints_visible = self._keypoints_visible(landmarks)
        pose_valid = self._pose_valid(analysis.get("head_pose", {}), strict_pose)
        challenge_passed = self._challenge_passed(analysis, landmarks, challenge)

        metrics.update(
            {
                "visibility": round(visibility * 100, 2),
                "keypoints_visible": keypoints_visible,
                "pose_valid": pose_valid,
            }
        )

        if size_ratio < 0.11:
            messages.append("Face is too far from camera.")
            guidance = "Move closer"
        elif size_ratio > 0.48:
            messages.append("Face is too close to camera.")
            guidance = "Move back slightly"

        if center_offset > 0.18:
            messages.append("Face is not centered.")
            guidance = "Center your face"
        if brightness < 55:
            messages.append("Lighting is too low.")
            guidance = "Improve lighting"
        if blur_score < 45:
            messages.append("Image is blurry.")
            guidance = "Hold steady"
        if visibility < 0.88 or not keypoints_visible:
            messages.append("Eyes, nose, and mouth must be clearly visible.")
            guidance = "Remove covering and face camera"
        if not pose_valid:
            messages.append("Face angle is not valid.")
            guidance = "Look straight at the camera"

        quality_scores = [
            min(1.0, brightness / 90),
            min(1.0, blur_score / 90),
            max(0.0, 1 - (center_offset / 0.24)),
            1.0 if 0.11 <= size_ratio <= 0.48 else 0.35,
            visibility,
            1.0 if pose_valid else 0.35,
        ]
        confidence = float(np.mean(quality_scores) * 100)
        valid = not messages and confidence >= 70
        if challenge and not challenge_passed:
            valid = False

        message = "Face capture is valid." if valid else " ".join(messages) or "Complete the live challenge."
        return FaceValidationResult(
            valid=valid,
            message=message,
            guidance=guidance,
            confidence=confidence,
            metrics=metrics,
            face_box={k: face_box[k] for k in ("x", "y", "width", "height")},
            challenge_passed=challenge_passed,
        )

    def _brightness(self, frame: np.ndarray) -> float:
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        return float(np.mean(gray))

    def _blur_score(self, frame: np.ndarray) -> float:
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        return float(cv2.Laplacian(gray, cv2.CV_64F).var())

    def _landmark_box(self, landmarks: list[Any], width: int, height: int) -> dict[str, float]:
        xs = [float(item.x) for item in landmarks if 0 <= float(item.x) <= 1]
        ys = [float(item.y) for item in landmarks if 0 <= float(item.y) <= 1]
        left = min(xs)
        right = max(xs)
        top = min(ys)
        bottom = max(ys)
        box_width = right - left
        box_height = bottom - top
        center_x = left + box_width / 2
        center_y = top + box_height / 2
        return {
            "x": round(left * width, 2),
            "y": round(top * height, 2),
            "width": round(box_width * width, 2),
            "height": round(box_height * height, 2),
            "area_ratio": round(box_width * box_height, 4),
            "center_offset": round(abs(center_x - 0.5) + abs(center_y - 0.48), 4),
        }

    def _landmark_visibility(self, landmarks: list[Any]) -> float:
        visible = sum(1 for item in landmarks if 0.02 <= float(item.x) <= 0.98 and 0.02 <= float(item.y) <= 0.98)
        return visible / max(len(landmarks), 1)

    def _keypoints_visible(self, landmarks: list[Any]) -> bool:
        for index in self.KEY_LANDMARKS.values():
            if index >= len(landmarks):
                return False
            item = landmarks[index]
            if not (0.03 <= float(item.x) <= 0.97 and 0.03 <= float(item.y) <= 0.97):
                return False
        return True

    def _pose_valid(self, head_pose: dict[str, Any], strict_pose: bool) -> bool:
        if not strict_pose:
            return True
        pitch = abs(float(head_pose.get("pitch", 0.0) or 0.0))
        yaw = abs(float(head_pose.get("yaw", 0.0) or 0.0))
        roll = abs(float(head_pose.get("roll", 0.0) or 0.0))
        return pitch <= 16 and yaw <= 18 and roll <= 16

    def _challenge_passed(
        self,
        analysis: dict[str, Any],
        landmarks: list[Any],
        challenge: str | None,
    ) -> bool:
        if not challenge:
            return False
        direction = analysis.get("head_direction")
        if challenge == "turn_left":
            return direction == "looking_left"
        if challenge == "turn_right":
            return direction == "looking_right"
        if challenge == "look_up":
            return direction == "looking_up"
        if challenge == "blink":
            return self._blink_detected(landmarks)
        return False

    def _blink_detected(self, landmarks: list[Any]) -> bool:
        if len(landmarks) <= 386:
            return False
        left_ratio = abs(landmarks[159].y - landmarks[145].y) / max(abs(landmarks[33].x - landmarks[133].x), 1e-6)
        right_ratio = abs(landmarks[386].y - landmarks[374].y) / max(abs(landmarks[362].x - landmarks[263].x), 1e-6)
        return float(np.mean([left_ratio, right_ratio])) < 0.18
