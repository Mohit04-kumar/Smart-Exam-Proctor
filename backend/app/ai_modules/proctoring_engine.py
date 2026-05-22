from __future__ import annotations

from collections import Counter, defaultdict, deque
from datetime import datetime
from typing import Any

import numpy as np

from .eye_tracker import EyeTracker
from .face_tracker import FaceTracker
from .yolo_detector import YOLODetector


class ProctoringEngine:
    """Combines face, eye, object, audio, and browser signals into a risk score."""

    EVENT_WEIGHTS = {
        "no_face": 12,
        "multiple_person": 28,
        "head_looking_left": 7,
        "head_looking_right": 7,
        "head_looking_up": 8,
        "head_looking_down": 7,
        "eye_away": 6,
        "frequent_eye_away": 14,
        "mobile_phone": 32,
        "book_detected": 22,
        "paper_detected": 20,
        "electronic_device": 16,
        "talking_detected": 10,
        "audio_noise": 16,
        "fullscreen_exit": 18,
        "tab_switch": 24,
        "page_hidden": 20,
        "identity_mismatch": 34,
    }

    def __init__(self) -> None:
        self.face_tracker = FaceTracker()
        self.eye_tracker = EyeTracker()
        self.yolo_detector = YOLODetector()
        self.state: defaultdict[str, dict[str, Any]] = defaultdict(self._new_state)

    def process_frame(
        self,
        frame: np.ndarray,
        user_id: int,
        exam_id: int | None,
        fullscreen: bool = True,
        visibility_state: str = "visible",
        tab_switch_count: int = 0,
        audio_noise_level: float = 0.0,
        reference_encoding: np.ndarray | None = None,
        calibration: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        key = f"{user_id}:{exam_id or 'none'}"
        state = self.state[key]
        events: list[dict[str, Any]] = []

        face_result = self.face_tracker.analyze(frame)
        events.extend(face_result.get("events", []))

        eye_result = {
            "gaze_direction": "unknown",
            "away_probability": 0.0,
            "blink_detected": False,
            "events": [],
        }
        if face_result.get("landmarks"):
            eye_result = self.eye_tracker.analyze(
                face_result["landmarks"], frame.shape, calibration=calibration
            )
            events.extend(eye_result["events"])

        identity_result = self._identity_check(frame, reference_encoding, state)
        if identity_result.get("event"):
            events.append(identity_result["event"])

        object_result = self.yolo_detector.analyze(frame)
        events.extend(object_result.get("events", []))
        events.extend(self._browser_events(fullscreen, visibility_state, tab_switch_count, state))
        events.extend(self._audio_events(audio_noise_level))

        normalized_events = [self._normalize_event(event) for event in events]
        for event in normalized_events:
            state["counts"][event["event_type"]] += 1
            state["recent_events"].append(
                {
                    "event_type": event["event_type"],
                    "severity": event["severity"],
                    "timestamp": datetime.utcnow().isoformat(timespec="seconds"),
                }
            )

        frame_risk = self._score_events(normalized_events)
        historical_risk = min(
            55.0,
            sum(self.EVENT_WEIGHTS.get(k, 5) * min(v, 6) for k, v in state["counts"].items()) * 0.18,
        )
        state["score"] = round(min(100.0, max(state["score"] * 0.96, frame_risk + historical_risk)), 2)

        return {
            "events": normalized_events,
            "cheating_score": state["score"],
            "warning_counts": dict(state["counts"]),
            "face": {
                "available": face_result.get("available", False),
                "present": face_result.get("face_present", False),
                "count": face_result.get("face_count", 0),
                "head_direction": face_result.get("head_direction", "unknown"),
                "head_pose": face_result.get("head_pose", {}),
                "mouth_open": face_result.get("mouth_open", False),
            },
            "eyes": eye_result,
            "objects": object_result.get("objects", []),
            "detectors": {
                "mediapipe": face_result.get("available", False),
                "yolo": object_result.get("available", False),
                "yolo_message": object_result.get("message", ""),
                "face_recognition": identity_result.get("available", False),
            },
            "identity": identity_result,
            "audio": {"noise_level": round(float(audio_noise_level or 0), 4)},
            "recent_events": list(state["recent_events"]),
        }

    def get_score(self, user_id: int, exam_id: int | None) -> float:
        key = f"{user_id}:{exam_id or 'none'}"
        return float(self.state[key]["score"])

    def reset_exam(self, user_id: int, exam_id: int | None) -> None:
        key = f"{user_id}:{exam_id or 'none'}"
        self.state.pop(key, None)

    def _browser_events(
        self,
        fullscreen: bool,
        visibility_state: str,
        tab_switch_count: int,
        state: dict[str, Any],
    ) -> list[dict[str, Any]]:
        events = []
        if not fullscreen:
            events.append(
                {
                    "event_type": "fullscreen_exit",
                    "severity": "high",
                    "confidence": 0.94,
                    "message": "Candidate exited fullscreen mode.",
                }
            )
        if visibility_state != "visible":
            events.append(
                {
                    "event_type": "page_hidden",
                    "severity": "high",
                    "confidence": 0.95,
                    "message": "Exam tab is no longer visible.",
                }
            )
        previous_count = state.get("tab_switch_count", 0)
        if tab_switch_count > previous_count:
            state["tab_switch_count"] = tab_switch_count
            events.append(
                {
                    "event_type": "tab_switch",
                    "severity": "critical",
                    "confidence": 0.98,
                    "message": "Tab switch or window focus loss detected.",
                }
            )
        return events

    def _audio_events(self, audio_noise_level: float) -> list[dict[str, Any]]:
        if float(audio_noise_level or 0) < 0.38:
            return []
        return [
            {
                "event_type": "audio_noise",
                "severity": "high",
                "confidence": min(0.98, max(0.55, float(audio_noise_level))),
                "message": "Elevated microphone noise detected during the exam.",
                "metadata": {"noise_level": round(float(audio_noise_level), 4)},
            }
        ]

    def _normalize_event(self, event: dict[str, Any]) -> dict[str, Any]:
        confidence = float(event.get("confidence", 0.0))
        return {
            "event_type": event.get("event_type", "unknown"),
            "severity": event.get("severity", "medium"),
            "confidence": round(max(0.0, min(confidence, 1.0)), 4),
            "message": event.get("message", "Suspicious event detected."),
            "metadata": event.get("metadata", {}),
        }

    def _score_events(self, events: list[dict[str, Any]]) -> float:
        score = 0.0
        for event in events:
            weight = self.EVENT_WEIGHTS.get(event["event_type"], 5)
            score += weight * max(event["confidence"], 0.4)
        return min(100.0, round(score, 2))

    def _identity_check(
        self,
        frame: np.ndarray,
        reference_encoding: np.ndarray | None,
        state: dict[str, Any],
    ) -> dict[str, Any]:
        if reference_encoding is None:
            return {"available": False, "verified": None, "event": None}
        now = datetime.utcnow().timestamp()
        if now - state.get("last_identity_check", 0.0) < 5:
            cached = dict(state.get("identity_result", {"available": True, "verified": None, "event": None}))
            cached["event"] = None
            return cached
        state["last_identity_check"] = now
        result = self.face_tracker.verify_identity(frame, reference_encoding)
        event = None
        if result.get("available") and result.get("verified") is False:
            event = {
                "event_type": "identity_mismatch",
                "severity": "critical",
                "confidence": max(0.75, 1 - float(result.get("confidence", 0.0))),
                "message": "Candidate face does not match the stored identity reference.",
            }
        result["event"] = event
        state["identity_result"] = result
        return result

    def _new_state(self) -> dict[str, Any]:
        return {
            "counts": Counter(),
            "recent_events": deque(maxlen=30),
            "score": 0.0,
            "tab_switch_count": 0,
            "last_identity_check": 0.0,
            "identity_result": {"available": False, "verified": None, "event": None},
        }
