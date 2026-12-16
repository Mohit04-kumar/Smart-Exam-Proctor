from __future__ import annotations

from collections import deque
from typing import Any

import numpy as np


class EyeTracker:
    """Estimates gaze direction from MediaPipe Face Mesh landmarks."""

    LEFT_EYE_OUTER = 33
    LEFT_EYE_INNER = 133
    LEFT_EYE_TOP = 159
    LEFT_EYE_BOTTOM = 145
    RIGHT_EYE_OUTER = 362
    RIGHT_EYE_INNER = 263
    RIGHT_EYE_TOP = 386
    RIGHT_EYE_BOTTOM = 374
    LEFT_IRIS = [468, 469, 470, 471]
    RIGHT_IRIS = [473, 474, 475, 476]

    def __init__(self, history_size: int = 20) -> None:
        self.history: deque[str] = deque(maxlen=history_size)

    def analyze(
        self,
        landmarks: list[Any],
        frame_shape: tuple[int, int, int],
        calibration: dict[str, Any] | None = None,
        history: deque[str] | None = None,
    ) -> dict[str, Any]:
        if not landmarks:
            return {
                "gaze_direction": "unknown",
                "away_probability": 0.0,
                "blink_detected": False,
                "events": [],
            }
        if len(landmarks) <= max(self.RIGHT_IRIS):
            return self._fallback_eye_analysis(landmarks)

        left_ratio = self._iris_horizontal_ratio(
            landmarks, self.LEFT_IRIS, self.LEFT_EYE_OUTER, self.LEFT_EYE_INNER
        )
        right_ratio = self._iris_horizontal_ratio(
            landmarks, self.RIGHT_IRIS, self.RIGHT_EYE_INNER, self.RIGHT_EYE_OUTER
        )
        vertical_ratio = self._iris_vertical_ratio(landmarks, self.LEFT_IRIS)
        horizontal = float(np.mean([left_ratio, right_ratio]))
        blink = self._eye_aspect_ratio(landmarks) < 0.18

        left_thresh = 0.20
        right_thresh = 0.80
        up_thresh = 0.16
        down_thresh = 0.84

        if calibration:
            left_thresh = calibration.get("left_limit", left_thresh)
            right_thresh = calibration.get("right_limit", right_thresh)
            up_thresh = calibration.get("up_limit", up_thresh)
            down_thresh = calibration.get("down_limit", down_thresh)

        if horizontal < left_thresh:
            direction = "looking_left"
        elif horizontal > right_thresh:
            direction = "looking_right"
        elif vertical_ratio < up_thresh:
            direction = "looking_up"
        elif vertical_ratio > down_thresh:
            direction = "looking_down"
        else:
            direction = "center"

        active_history = history if history is not None else self.history
        active_history.append(direction)
        away_count = sum(1 for value in active_history if value != "center")
        away_probability = round((away_count / max(len(active_history), 1)) * 100, 2)
        events = []
        if direction != "center" and not blink:
            events.append(
                {
                    "event_type": "eye_away",
                    "severity": "medium",
                    "confidence": min(0.95, max(0.55, away_probability / 100)),
                    "message": f"Candidate gaze appears {direction.replace('_', ' ')}.",
                }
            )
        if away_probability >= 55 and len(active_history) >= 10:
            events.append(
                {
                    "event_type": "frequent_eye_away",
                    "severity": "high",
                    "confidence": min(0.98, away_probability / 100),
                    "message": "Candidate frequently looks away from the screen.",
                }
            )
        return {
            "gaze_direction": direction,
            "away_probability": away_probability,
            "blink_detected": blink,
            "events": events,
        }

    def _fallback_eye_analysis(self, landmarks: list[Any]) -> dict[str, Any]:
        blink = self._eye_aspect_ratio(landmarks) < 0.18
        return {
            "gaze_direction": "center",
            "away_probability": 0.0,
            "blink_detected": blink,
            "events": [],
        }

    def _iris_horizontal_ratio(
        self,
        landmarks: list[Any],
        iris_indexes: list[int],
        left_corner: int,
        right_corner: int,
    ) -> float:
        iris_x = float(np.mean([landmarks[index].x for index in iris_indexes]))
        left_x = landmarks[left_corner].x
        right_x = landmarks[right_corner].x
        width = max(abs(right_x - left_x), 1e-6)
        return (iris_x - min(left_x, right_x)) / width

    def _iris_vertical_ratio(self, landmarks: list[Any], iris_indexes: list[int]) -> float:
        iris_y = float(np.mean([landmarks[index].y for index in iris_indexes]))
        top_y = landmarks[self.LEFT_EYE_TOP].y
        bottom_y = landmarks[self.LEFT_EYE_BOTTOM].y
        height = max(abs(bottom_y - top_y), 1e-6)
        return (iris_y - min(top_y, bottom_y)) / height

    def _eye_aspect_ratio(self, landmarks: list[Any]) -> float:
        left_vertical = abs(landmarks[self.LEFT_EYE_TOP].y - landmarks[self.LEFT_EYE_BOTTOM].y)
        left_horizontal = abs(
            landmarks[self.LEFT_EYE_OUTER].x - landmarks[self.LEFT_EYE_INNER].x
        )
        right_vertical = abs(
            landmarks[self.RIGHT_EYE_TOP].y - landmarks[self.RIGHT_EYE_BOTTOM].y
        )
        right_horizontal = abs(
            landmarks[self.RIGHT_EYE_OUTER].x - landmarks[self.RIGHT_EYE_INNER].x
        )
        left_ratio = left_vertical / max(left_horizontal, 1e-6)
        right_ratio = right_vertical / max(right_horizontal, 1e-6)
        return float(np.mean([left_ratio, right_ratio]))
