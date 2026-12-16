from __future__ import annotations

import os
from pathlib import Path
from typing import Any

import numpy as np
from flask import current_app, has_app_context

# Detect if we should disable YOLO to prevent PyTorch loading in memory-constrained environments
_disable_yolo = os.getenv("DISABLE_YOLO", "false").lower() in ("true", "1", "yes")
if "RENDER" in os.environ and os.getenv("ENABLE_YOLO", "false").lower() not in ("true", "1", "yes"):
    _disable_yolo = True

YOLO = None
if not _disable_yolo:
    try:
        from ultralytics import YOLO
    except ImportError:  # pragma: no cover
        YOLO = None


class YOLODetector:
    """YOLOv8 object detector for prohibited exam items."""

    SUSPICIOUS_LABELS = {
        "cell phone": ("mobile_phone", "high", "Mobile phone detected."),
        "mobile phone": ("mobile_phone", "high", "Mobile phone detected."),
        "book": ("book_detected", "high", "Book detected near candidate."),
        "notebook": ("book_detected", "high", "Notebook detected near candidate."),
        "paper": ("paper_detected", "high", "Paper detected near candidate."),
        "laptop": ("electronic_device", "high", "Extra laptop detected."),
        "keyboard": ("electronic_device", "medium", "External keyboard detected."),
        "mouse": ("electronic_device", "medium", "External mouse detected."),
        "remote": ("electronic_device", "medium", "Electronic remote detected."),
        "tv": ("electronic_device", "high", "External screen detected."),
    }

    def __init__(self, model_path: str | None = None, confidence_threshold: float = 0.22) -> None:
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
            return {"available": False, "objects": [], "events": [], "message": msg}
        if self.model is None and not self._load_model():
            return {
                "available": False,
                "objects": [],
                "events": [],
                "message": self.load_error or "YOLO model could not be loaded.",
            }

        results = self.model.predict(frame, imgsz=640, conf=self.confidence_threshold, verbose=False)
        objects: list[dict[str, Any]] = []
        events: list[dict[str, Any]] = []
        for result in results:
            names = result.names
            for box in result.boxes:
                class_id = int(box.cls[0])
                raw_label = names.get(class_id, str(class_id))
                label = str(raw_label).strip().lower()
                confidence = float(box.conf[0])
                xyxy = [round(float(value), 2) for value in box.xyxy[0].tolist()]
                detected = {"label": label, "confidence": round(confidence, 4), "box": xyxy}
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
                    if has_app_context():
                        current_app.logger.debug(
                            "suspicious_yolo_object detected=%s confidence=%s box=%s",
                            label,
                            confidence,
                            xyxy,
                        )
        return {"available": True, "objects": objects, "events": events, "message": "YOLOv8 active."}

    def _load_model(self) -> bool:
        try:
            self.model = YOLO(self.model_path)
            return True
        except Exception as exc:  # pragma: no cover
            self.load_error = str(exc)
            self.model = None
            if has_app_context():
                current_app.logger.error("YOLO model load error: %s", self.load_error)
            return False

    def _default_model_path(self) -> str:
        root = Path(__file__).resolve().parents[2]
        for candidate in (root / "models" / "yolov8n.pt", root / "yolov8n.pt"):
            if candidate.exists():
                return str(candidate)
        return "yolov8n.pt"
