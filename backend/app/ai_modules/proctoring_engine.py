from __future__ import annotations

from collections import Counter, defaultdict, deque
from datetime import datetime
from typing import Any

import numpy as np

from .eye_tracker import EyeTracker
from .face_tracker import FaceTracker
from .yolo_detector import YOLODetector


class ProctoringEngine:
    """Combines face, eye, object, audio, and browser signals into a risk score.

    The engine treats detector output as behavioral signals first. Normal human
    movement has to persist for a short window before it becomes an alert.
    Browser/security violations and high-confidence prohibited objects are scored
    immediately.
    """

    HEAD_EVENTS = {
        "head_looking_left",
        "head_looking_right",
        "head_looking_up",
        "head_looking_down",
    }
    GAZE_EVENTS = {"eye_away", "frequent_eye_away"}
    OBJECT_EVENTS = {"mobile_phone", "book_detected", "paper_detected", "electronic_device"}
    BROWSER_EVENTS = {"fullscreen_exit", "tab_switch", "page_hidden"}

    SCORE_POINTS = {
        "no_face": 6,
        "multiple_person": 22,
        "sustained_head_away": 3,
        "sustained_gaze_away": 3,
        "mobile_phone": 18,
        "book_detected": 12,
        "paper_detected": 9,
        "electronic_device": 8,
        "talking_detected": 5,
        "audio_noise": 6,
        "fullscreen_exit": 8,
        "tab_switch": 10,
        "page_hidden": 10,
        "identity_mismatch": 25,
        "multi_factor_suspicion": 18,
    }
    WARNING_LEVELS = {
        "no_face": 2,
        "multiple_person": 3,
        "sustained_head_away": 1,
        "sustained_gaze_away": 1,
        "mobile_phone": 2,
        "book_detected": 2,
        "paper_detected": 2,
        "electronic_device": 2,
        "talking_detected": 1,
        "audio_noise": 2,
        "fullscreen_exit": 2,
        "tab_switch": 2,
        "page_hidden": 2,
        "identity_mismatch": 3,
        "multi_factor_suspicion": 3,
    }
    CONFIDENCE_FLOORS = {
        "sustained_head_away": 0.65,
        "sustained_gaze_away": 0.65,
        "talking_detected": 0.70,
        "audio_noise": 0.70,
        "mobile_phone": 0.25,
        "book_detected": 0.28,
        "paper_detected": 0.28,
        "electronic_device": 0.30,
        "multiple_person": 0.75,
        "identity_mismatch": 0.70,
    }
    TIME_THRESHOLDS = {
        "no_face": 0.0,
        "multiple_person": 0.0,
        "sustained_head_away": 3.0,
        "sustained_gaze_away": 3.0,
        "talking_detected": 3.0,
        "audio_noise": 2.5,
        "mobile_phone": 0.0,
        "book_detected": 0.0,
        "paper_detected": 0.0,
        "electronic_device": 0.0,
        "fullscreen_exit": 0.0,
        "tab_switch": 0.0,
        "page_hidden": 0.0,
        "identity_mismatch": 2.0,
        "multi_factor_suspicion": 0.0,
    }
    SIGNAL_STALE_SECONDS = 1.8

    def __init__(self, cooldown_seconds: int = 12) -> None:
        self.face_tracker = FaceTracker(static_image_mode=True)
        self.eye_tracker = EyeTracker()
        self.yolo_detector = YOLODetector()
        self.state: defaultdict[str, dict[str, Any]] = defaultdict(self._new_state)
        self.cooldown_seconds = max(4, int(cooldown_seconds or 12))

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
        raw_events: list[dict[str, Any]] = []

        face_result = self.face_tracker.analyze(frame)
        raw_events.extend(face_result.get("events", []))

        eye_result = {
            "gaze_direction": "unknown",
            "away_probability": 0.0,
            "blink_detected": False,
            "events": [],
        }
        if face_result.get("landmarks"):
            eye_result = self.eye_tracker.analyze(
                face_result["landmarks"],
                frame.shape,
                calibration=calibration,
                history=state["eye_history"],
            )
            raw_events.extend(eye_result["events"])

        identity_result = self._identity_check(frame, reference_encoding, state)
        if identity_result.get("event"):
            raw_events.append(identity_result["event"])

        object_result = self.yolo_detector.analyze(frame)
        raw_events.extend(object_result.get("events", []))
        raw_events.extend(self._browser_events(fullscreen, visibility_state, tab_switch_count, state))
        raw_events.extend(self._audio_events(audio_noise_level))

        scored_events, score_delta = self._evaluate_behavior(raw_events, state)
        for event in scored_events:
            state["counts"][event["event_type"]] += 1
            state["recent_events"].append(
                {
                    "event_type": event["event_type"],
                    "severity": event["severity"],
                    "warning_level": event.get("warning_level", 1),
                    "score_delta": event.get("score_delta", 0),
                    "timestamp": datetime.utcnow().isoformat(timespec="seconds"),
                }
            )

        state["score"] = round(min(100.0, state["score"] + score_delta), 2)

        return {
            "events": scored_events,
            "cheating_score": state["score"],
            "score_delta": round(score_delta, 2),
            "warning_counts": dict(state["counts"]),
            "behavior": self._behavior_snapshot(state),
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
            "prohibited_objects": [
                obj for obj in object_result.get("objects", [])
                if obj.get("label") in self.yolo_detector.SUSPICIOUS_LABELS
            ],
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

    def record_browser_event(
        self,
        user_id: int,
        exam_id: int | None,
        event_type: str,
        metadata: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        key = f"{user_id}:{exam_id or 'none'}"
        state = self.state[key]
        metadata = metadata or {}
        browser_event = self._manual_browser_event(event_type, metadata, state)
        scored_events, score_delta = self._evaluate_behavior([browser_event], state)
        for event in scored_events:
            state["counts"][event["event_type"]] += 1
            state["recent_events"].append(
                {
                    "event_type": event["event_type"],
                    "severity": event["severity"],
                    "warning_level": event.get("warning_level", 1),
                    "score_delta": event.get("score_delta", 0),
                    "timestamp": datetime.utcnow().isoformat(timespec="seconds"),
                }
            )
        state["score"] = round(min(100.0, state["score"] + score_delta), 2)
        return {
            "events": scored_events,
            "cheating_score": state["score"],
            "score_delta": round(score_delta, 2),
            "warning_counts": dict(state["counts"]),
            "behavior": self._behavior_snapshot(state),
        }

    def get_score(self, user_id: int, exam_id: int | None) -> float:
        key = f"{user_id}:{exam_id or 'none'}"
        return float(self.state[key]["score"])

    def hydrate_score(self, user_id: int, exam_id: int | None, existing_score: float) -> None:
        key = f"{user_id}:{exam_id or 'none'}"
        state = self.state[key]
        state["score"] = max(float(state["score"]), float(existing_score or 0.0))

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
                    "severity": "medium",
                    "confidence": 0.94,
                    "message": "Fullscreen was exited during the exam.",
                    "metadata": {"source": "frame_state"},
                }
            )
        if visibility_state != "visible":
            events.append(
                {
                    "event_type": "page_hidden",
                    "severity": "medium",
                    "confidence": 0.95,
                    "message": "Exam tab was not visible.",
                    "metadata": {"visibility_state": visibility_state, "source": "frame_state"},
                }
            )
        previous_count = state.get("tab_switch_count", 0)
        if tab_switch_count > previous_count:
            state["tab_switch_count"] = tab_switch_count
            events.append(
                {
                    "event_type": "tab_switch",
                    "severity": "medium",
                    "confidence": 0.98,
                    "message": "Tab switch or window focus loss detected.",
                    "metadata": {"tab_switch_count": tab_switch_count, "source": "frame_state"},
                }
            )
        return events

    def _manual_browser_event(
        self,
        event_type: str,
        metadata: dict[str, Any],
        state: dict[str, Any],
    ) -> dict[str, Any]:
        if event_type not in self.BROWSER_EVENTS and event_type != "window_blur":
            raise ValueError("unsupported browser security event")
        normalized_type = "tab_switch" if event_type == "window_blur" else event_type
        if normalized_type == "tab_switch":
            incoming_count = int(metadata.get("tab_switch_count") or 0)
            state["tab_switch_count"] = max(state.get("tab_switch_count", 0), incoming_count)
        messages = {
            "fullscreen_exit": "Fullscreen was exited during the exam.",
            "page_hidden": "Exam tab was not visible.",
            "tab_switch": "Tab switch or window focus loss detected.",
        }
        severities = {"fullscreen_exit": "medium", "page_hidden": "medium", "tab_switch": "medium"}
        confidence = {"fullscreen_exit": 0.96, "page_hidden": 0.96, "tab_switch": 0.98}
        return {
            "event_type": normalized_type,
            "severity": severities[normalized_type],
            "confidence": confidence[normalized_type],
            "message": messages[normalized_type],
            "metadata": {**metadata, "source": "browser_event"},
        }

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

    def _evaluate_behavior(
        self,
        raw_events: list[dict[str, Any]],
        state: dict[str, Any],
    ) -> tuple[list[dict[str, Any]], float]:
        now = datetime.utcnow().timestamp()
        normalized_events = [self._normalize_event(event) for event in raw_events]
        scored_events: list[dict[str, Any]] = []
        active_signals: set[str] = set()

        for event in normalized_events:
            scored_event = self._evaluate_single_event(event, state, now, active_signals)
            if scored_event:
                scored_events.append(scored_event)

        multi_factor_event = self._multi_factor_event(normalized_events, state, now)
        if multi_factor_event:
            scored_event = self._evaluate_single_event(multi_factor_event, state, now, active_signals)
            if scored_event:
                scored_events.append(scored_event)

        self._retire_inactive_signals(state, active_signals, now)
        score_delta = sum(float(event.get("score_delta", 0.0) or 0.0) for event in scored_events)
        return scored_events, score_delta

    def _evaluate_single_event(
        self,
        event: dict[str, Any],
        state: dict[str, Any],
        now: float,
        active_signals: set[str],
    ) -> dict[str, Any] | None:
        policy = self._policy_for(event)
        if policy is None:
            return None

        output_type = policy["event_type"]
        confidence_floor = self.CONFIDENCE_FLOORS.get(output_type, 0.55)
        if float(event["confidence"]) < confidence_floor:
            return None

        signal_key = policy["signal"]
        active_signals.add(signal_key)
        duration = self._touch_signal(state, signal_key, now)
        threshold = self.TIME_THRESHOLDS.get(output_type, 0.0)
        if duration < threshold:
            return None

        cooldown_remaining = self._cooldown_remaining(state, output_type, now)
        if cooldown_remaining > 0:
            return None

        state["last_warning_at"][output_type] = now
        score_delta = float(self.SCORE_POINTS.get(output_type, 4))
        warning_level = int(self.WARNING_LEVELS.get(output_type, 1))
        severity = policy.get("severity", event["severity"])
        if warning_level >= 3:
            severity = "critical"

        metadata = dict(event.get("metadata", {}))
        metadata.update(
            {
                "duration_seconds": round(duration, 2),
                "threshold_seconds": threshold,
                "signal": signal_key,
                "source_event_type": event["event_type"],
            }
        )
        return {
            "event_type": output_type,
            "severity": severity,
            "confidence": event["confidence"],
            "message": policy.get("message") or self._message_for(output_type, event),
            "warning_level": warning_level,
            "score_delta": score_delta,
            "cooldown_seconds": self.cooldown_seconds,
            "metadata": metadata,
        }

    def _policy_for(self, event: dict[str, Any]) -> dict[str, Any] | None:
        event_type = str(event.get("event_type", "unknown"))
        if event_type in self.HEAD_EVENTS:
            return {
                "event_type": "sustained_head_away",
                "signal": "head_away",
                "severity": "medium",
                "message": "Candidate has kept their head away from the screen.",
            }
        if event_type in self.GAZE_EVENTS:
            return {
                "event_type": "sustained_gaze_away",
                "signal": "gaze_away",
                "severity": "medium",
                "message": "Candidate has looked away from the screen continuously.",
            }
        if event_type in self.SCORE_POINTS:
            return {
                "event_type": event_type,
                "signal": event_type,
                "severity": event.get("severity", "medium"),
                "message": event.get("message"),
            }
        return None

    def _touch_signal(self, state: dict[str, Any], signal_key: str, now: float) -> float:
        started_at = state["signal_started_at"].get(signal_key)
        if started_at is None:
            started_at = now
            state["signal_started_at"][signal_key] = started_at
        state["signal_last_seen_at"][signal_key] = now
        return max(0.0, now - started_at)

    def _retire_inactive_signals(
        self,
        state: dict[str, Any],
        active_signals: set[str],
        now: float,
    ) -> None:
        for signal_key, last_seen_at in list(state["signal_last_seen_at"].items()):
            if signal_key in active_signals:
                continue
            if now - float(last_seen_at) >= self.SIGNAL_STALE_SECONDS:
                state["signal_last_seen_at"].pop(signal_key, None)
                state["signal_started_at"].pop(signal_key, None)

    def _cooldown_remaining(self, state: dict[str, Any], event_type: str, now: float) -> float:
        last_warning_at = float(state["last_warning_at"].get(event_type, 0.0) or 0.0)
        if last_warning_at <= 0:
            return 0.0
        return max(0.0, self.cooldown_seconds - (now - last_warning_at))

    def _multi_factor_event(
        self,
        events: list[dict[str, Any]],
        state: dict[str, Any],
        now: float,
    ) -> dict[str, Any] | None:
        head_duration = self._signal_duration(state, "head_away", now)
        gaze_duration = self._signal_duration(state, "gaze_away", now)
        object_events = [
            event
            for event in events
            if event["event_type"] in self.OBJECT_EVENTS
            and event["confidence"] >= self.CONFIDENCE_FLOORS.get(event["event_type"], 0.60)
        ]
        if head_duration < 1.5 or gaze_duration < 1.5 or not object_events:
            return None
        confidence = max(event["confidence"] for event in object_events)
        labels = [event["event_type"] for event in object_events]
        return {
            "event_type": "multi_factor_suspicion",
            "severity": "critical",
            "confidence": min(0.99, max(0.82, confidence)),
            "message": "Multiple suspicious indicators occurred together.",
            "metadata": {
                "head_away_seconds": round(head_duration, 2),
                "gaze_away_seconds": round(gaze_duration, 2),
                "object_events": labels,
            },
        }

    def _signal_duration(self, state: dict[str, Any], signal_key: str, now: float) -> float:
        last_seen_at = state["signal_last_seen_at"].get(signal_key)
        started_at = state["signal_started_at"].get(signal_key)
        if started_at is None or last_seen_at is None:
            return 0.0
        if now - float(last_seen_at) >= self.SIGNAL_STALE_SECONDS:
            return 0.0
        return max(0.0, now - float(started_at))

    def _message_for(self, event_type: str, event: dict[str, Any]) -> str:
        messages = {
            "no_face": "No face has been visible for the allowed threshold.",
            "multiple_person": "More than one person has remained visible.",
            "mobile_phone": "Mobile phone detected near the candidate.",
            "book_detected": "Book or notebook detected near the candidate.",
            "paper_detected": "Paper detected near the candidate.",
            "electronic_device": "Additional electronic device detected.",
            "talking_detected": "Sustained mouth movement suggests possible talking.",
            "audio_noise": "Elevated microphone noise persisted during the exam.",
            "fullscreen_exit": "Fullscreen was exited during the exam.",
            "tab_switch": "Tab switch or window focus loss detected.",
            "page_hidden": "Exam tab was not visible.",
            "identity_mismatch": "Candidate face does not match the stored identity reference.",
            "multi_factor_suspicion": "Multiple suspicious indicators occurred together.",
        }
        return messages.get(event_type, event.get("message", "Suspicious event detected."))

    def _behavior_snapshot(self, state: dict[str, Any]) -> dict[str, Any]:
        now = datetime.utcnow().timestamp()
        active = {
            signal: round(self._signal_duration(state, signal, now), 2)
            for signal in state["signal_started_at"]
            if self._signal_duration(state, signal, now) > 0
        }
        cooldowns = {
            event_type: round(remaining, 2)
            for event_type in self.SCORE_POINTS
            if (remaining := self._cooldown_remaining(state, event_type, now)) > 0
        }
        return {"active_signals": active, "cooldowns": cooldowns}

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
            "eye_history": deque(maxlen=20),
            "score": 0.0,
            "tab_switch_count": 0,
            "signal_started_at": {},
            "signal_last_seen_at": {},
            "last_warning_at": {},
            "last_identity_check": 0.0,
            "identity_result": {"available": False, "verified": None, "event": None},
        }
