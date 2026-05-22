from __future__ import annotations

import base64
from datetime import datetime
from pathlib import Path
from typing import Generator

import cv2
import numpy as np


BASE_DIR = Path(__file__).resolve().parent
SCREENSHOT_DIR = BASE_DIR / "static" / "screenshots"


def decode_base64_image(image_data: str) -> np.ndarray:
    """Convert a browser canvas data URL into an OpenCV BGR frame."""
    if "," in image_data:
        image_data = image_data.split(",", 1)[1]
    raw = base64.b64decode(image_data)
    array = np.frombuffer(raw, dtype=np.uint8)
    frame = cv2.imdecode(array, cv2.IMREAD_COLOR)
    if frame is None:
        raise ValueError("Unable to decode webcam frame")
    return frame


def encode_jpeg(frame: np.ndarray) -> bytes:
    ok, buffer = cv2.imencode(".jpg", frame)
    if not ok:
        raise ValueError("Unable to encode frame")
    return buffer.tobytes()


def save_frame_screenshot(
    frame: np.ndarray,
    user_id: int,
    exam_id: int | None,
    reason: str,
    directory: Path = SCREENSHOT_DIR,
) -> str:
    directory.mkdir(parents=True, exist_ok=True)
    safe_reason = "".join(ch if ch.isalnum() or ch in ("-", "_") else "_" for ch in reason)
    timestamp = datetime.utcnow().strftime("%Y%m%d_%H%M%S_%f")
    file_name = f"user{user_id}_exam{exam_id or 'none'}_{safe_reason}_{timestamp}.jpg"
    output_path = directory / file_name
    cv2.imwrite(str(output_path), frame)
    return f"static/screenshots/{file_name}"


def local_camera_stream(camera_index: int = 0) -> Generator[bytes, None, None]:
    """Optional MJPEG stream for a server-attached webcam."""
    capture = cv2.VideoCapture(camera_index)
    try:
        while capture.isOpened():
            success, frame = capture.read()
            if not success:
                break
            jpeg = encode_jpeg(frame)
            yield (
                b"--frame\r\n"
                b"Content-Type: image/jpeg\r\n\r\n" + jpeg + b"\r\n"
            )
    finally:
        capture.release()
