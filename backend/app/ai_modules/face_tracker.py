from __future__ import annotations

from typing import Any

import cv2
import numpy as np

try:
    import mediapipe as mp
except ImportError:  # pragma: no cover
    mp = None

try:
    import face_recognition
except ImportError:  # pragma: no cover
    face_recognition = None


class FaceTracker:
    """Face presence, head pose, mouth movement, and identity checks."""

    def __init__(self, max_faces: int = 2, static_image_mode: bool = False) -> None:
        self.available = mp is not None
        self.face_mesh = None
        if self.available:
            self.face_mesh = mp.solutions.face_mesh.FaceMesh(
                static_image_mode=static_image_mode,
                max_num_faces=max_faces,
                refine_landmarks=True,
                min_detection_confidence=0.55,
                min_tracking_confidence=0.55,
            )

    def analyze(self, frame: np.ndarray) -> dict[str, Any]:
        if not self.available or self.face_mesh is None:
            return {
                "available": False,
                "face_present": False,
                "face_count": 0,
                "head_direction": "unknown",
                "head_pose": {"pitch": 0.0, "yaw": 0.0, "roll": 0.0},
                "mouth_open": False,
                "landmarks": [],
                "events": [],
                "message": "MediaPipe is not installed.",
            }

        # Scale down for fast processing
        h, w = frame.shape[:2]
        max_dim = 480
        if w > max_dim or h > max_dim:
            scale = max_dim / max(h, w)
            frame = cv2.resize(frame, (0, 0), fx=scale, fy=scale, interpolation=cv2.INTER_AREA)

        rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        results = self.face_mesh.process(rgb)
        faces = results.multi_face_landmarks or []
        events: list[dict[str, Any]] = []

        if not faces:
            events.append(
                {
                    "event_type": "no_face",
                    "severity": "high",
                    "confidence": 0.92,
                    "message": "No face detected in the webcam frame.",
                }
            )
            return {
                "available": True,
                "face_present": False,
                "face_count": 0,
                "head_direction": "unknown",
                "head_pose": {"pitch": 0.0, "yaw": 0.0, "roll": 0.0},
                "mouth_open": False,
                "landmarks": [],
                "events": events,
            }

        if len(faces) > 1:
            events.append(
                {
                    "event_type": "multiple_person",
                    "severity": "critical",
                    "confidence": 0.9,
                    "message": "More than one face is visible.",
                }
            )

        landmarks = faces[0].landmark
        head_pose = self._estimate_head_pose(landmarks, frame.shape)
        direction = self._classify_head_direction(head_pose)
        if direction != "center":
            events.append(
                {
                    "event_type": f"head_{direction}",
                    "severity": "medium",
                    "confidence": 0.74,
                    "message": f"Candidate head movement detected: {direction.replace('_', ' ')}.",
                }
            )

        mouth_open = self._is_mouth_open(landmarks)
        if mouth_open:
            events.append(
                {
                    "event_type": "talking_detected",
                    "severity": "medium",
                    "confidence": 0.68,
                    "message": "Mouth movement suggests possible talking.",
                }
            )

        return {
            "available": True,
            "face_present": True,
            "face_count": len(faces),
            "head_direction": direction,
            "head_pose": head_pose,
            "mouth_open": mouth_open,
            "landmarks": landmarks,
            "events": events,
        }

    def verify_identity(
        self,
        frame: np.ndarray,
        reference_encoding: np.ndarray | None,
        tolerance: float = 0.48,
    ) -> dict[str, Any]:
        if face_recognition is None:
            return {
                "available": False,
                "verified": None,
                "confidence": 0.0,
                "message": "face_recognition is not installed.",
            }
        if reference_encoding is None:
            return {
                "available": True,
                "verified": None,
                "confidence": 0.0,
                "message": "No reference face encoding was provided.",
            }
        
        # Scale down for fast processing
        h, w = frame.shape[:2]
        max_dim = 480
        if w > max_dim or h > max_dim:
            scale = max_dim / max(h, w)
            frame = cv2.resize(frame, (0, 0), fx=scale, fy=scale, interpolation=cv2.INTER_AREA)

        rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        encodings = face_recognition.face_encodings(rgb)
        if not encodings:
            return {
                "available": True,
                "verified": False,
                "confidence": 0.0,
                "message": "No face available for identity verification.",
            }
        distance = float(face_recognition.face_distance([reference_encoding], encodings[0])[0])
        verified = bool(distance <= tolerance)
        confidence = max(0.0, min(1.0, 1.0 - distance))
        return {
            "available": True,
            "verified": verified,
            "confidence": round(confidence, 4),
            "message": "Identity verified." if verified else "Candidate identity mismatch.",
        }

    def generate_face_encoding(self, frame: np.ndarray) -> list[float] | None:
        if face_recognition is None:
            return None

        # Scale down for fast processing
        h, w = frame.shape[:2]
        max_dim = 480
        if w > max_dim or h > max_dim:
            scale = max_dim / max(h, w)
            frame = cv2.resize(frame, (0, 0), fx=scale, fy=scale, interpolation=cv2.INTER_AREA)

        rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        encodings = face_recognition.face_encodings(rgb)
        if not encodings:
            return None
        return encodings[0].astype(float).tolist()

    def _estimate_head_pose(
        self, landmarks: list[Any], frame_shape: tuple[int, int, int]
    ) -> dict[str, float]:
        height, width = frame_shape[:2]
        landmark_indexes = [1, 152, 33, 263, 61, 291]
        image_points = np.array(
            [(landmarks[index].x * width, landmarks[index].y * height) for index in landmark_indexes],
            dtype=np.float64,
        )
        model_points = np.array(
            [
                (0.0, 0.0, 0.0),
                (0.0, -63.6, -12.5),
                (-43.3, 32.7, -26.0),
                (43.3, 32.7, -26.0),
                (-28.9, -28.9, -24.1),
                (28.9, -28.9, -24.1),
            ],
            dtype=np.float64,
        )
        focal_length = width
        camera_matrix = np.array(
            [[focal_length, 0, width / 2], [0, focal_length, height / 2], [0, 0, 1]],
            dtype=np.float64,
        )
        distortion = np.zeros((4, 1))
        success, rotation_vector, _ = cv2.solvePnP(
            model_points,
            image_points,
            camera_matrix,
            distortion,
            flags=cv2.SOLVEPNP_ITERATIVE,
        )
        if not success:
            return {"pitch": 0.0, "yaw": 0.0, "roll": 0.0}
        rotation_matrix, _ = cv2.Rodrigues(rotation_vector)
        angles, _, _, _, _, _ = cv2.RQDecomp3x3(rotation_matrix)
        pitch, yaw, roll = [float(angle) for angle in angles]
        return {"pitch": round(pitch, 2), "yaw": round(yaw, 2), "roll": round(roll, 2)}

    def _classify_head_direction(self, head_pose: dict[str, float]) -> str:
        pitch = head_pose["pitch"]
        yaw = head_pose["yaw"]
        if yaw > 32:
            return "looking_right"
        if yaw < -32:
            return "looking_left"
        if pitch > 26:
            return "looking_down"
        if pitch < -24:
            return "looking_up"
        return "center"

    def _is_mouth_open(self, landmarks: list[Any]) -> bool:
        upper_lip = landmarks[13]
        lower_lip = landmarks[14]
        left_mouth = landmarks[61]
        right_mouth = landmarks[291]
        mouth_height = abs(upper_lip.y - lower_lip.y)
        mouth_width = abs(left_mouth.x - right_mouth.x)
        return mouth_height / max(mouth_width, 1e-6) > 0.42
