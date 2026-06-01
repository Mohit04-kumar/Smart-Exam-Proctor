from __future__ import annotations

import os
from pathlib import Path
from typing import Any

import numpy as np

# Detect if we should disable YOLO to prevent PyTorch loading in memory-constrained environments
_disable_yolo = os.getenv("DISABLE_YOLO", "false").lower() in ("true", "1", "yes")
if "RENDER" in os.environ and os.getenv("ENABLE_YOLO", "false").lower() not in ("true", "1", "yes"):
    _disable_yolo = True

YOLO = None
if not _disable_yolo:
    try:
        from ultralytics import YOLO
    except ImportError:  # pragma: no cover - handled at runtime
        YOLO = None


class YOLODetector:
    """YOLOv8 object detector for prohibited exam items."""

    SUSPICIOUS_LABELS = {
        "cell phone": ("mobile_phone", "critical", "Mobile phone detected."),
        "mobile phone": ("mobile_phone", "critical", "Mobile phone detected."),
        "book": ("book_detected", "high", "Book detected near candidate."),
        "notebook": ("book_detected", "high", "Notebook detected near candidate."),
        "paper": ("paper_detected", "high", "Paper detected near candidate."),
        "laptop": ("electronic_device", "high", "Extra laptop detected."),
        "keyboard": ("electronic_device", "medium", "External keyboard detected."),
        "mouse": ("electronic_device", "medium", "External mouse detected."),
        "remote": ("electronic_device", "medium", "Electronic remote detected."),
        "tv": ("electronic_device", "high", "External screen detected."),
    }

    def __init__(self, model_path: str | None = None, confidence_threshold: float = 0.25) -> None:
        self.model_path = model_path or self._default_model_path()
        self.confidence_threshold = confidence_threshold
        self.model = None
        self.available = YOLO is not None
        self.load_error: str | None = None
        if self.available:
            self._load_model()


    def analyze(self, frame: np.ndarray) -> dict[str, Any]:
        if not self.available:
            msg = "YOLOv8 disabled in memory-constrained environment." if _disable_yolo else "ultralytics is not installed."
            return {
                "available": False,
                "objects": [],
                "events": [],
                "message": msg,
            }
        if self.model is None and not self._load_model():
            return {
                "available": False,
                "objects": [],
                "events": [],
                "message": self.load_error or "YOLO model could not be loaded.",
            }

        results = self.model.predict(frame, conf=self.confidence_threshold, verbose=False)
        objects: list[dict[str, Any]] = []
        events: list[dict[str, Any]] = []
        for result in results:
            names = result.names
            for box in result.boxes:
                class_id = int(box.cls[0])
                label = names.get(class_id, str(class_id))
                confidence = float(box.conf[0])
                xyxy = [round(float(value), 2) for value in box.xyxy[0].tolist()]
                detected = {
                    "label": label,
                    "confidence": round(confidence, 4),
                    "box": xyxy,
                }
                objects.append(detected)
                if label in self.SUSPICIOUS_LABELS:
                    event_type, severity, message = self.SUSPICIOUS_LABELS[label]
                    events.append(
                        {
                            "event_type": event_type,
                            "severity": severity,
                            "confidence": confidence,
                            "message": message,
                            "metadata": detected,
                        }
                    )
        return {
            "available": True,
            "objects": objects,
            "events": events,
            "message": "YOLOv8 object detection active.",
        }

    def _load_model(self) -> bool:
        try:
            self.model = YOLO(self.model_path)
            return True
        except Exception as exc:  # pragma: no cover - depends on local ML setup
            self.load_error = str(exc)
            self.model = None
            return False

    def _default_model_path(self) -> str:
        local_model = Path(__file__).resolve().parent / "models" / "yolov8n.pt"
        if local_model.exists():
            return str(local_model)
        return "yolov8n.pt"
