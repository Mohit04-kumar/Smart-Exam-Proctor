from __future__ import annotations

import base64
from datetime import datetime
from pathlib import Path
from typing import Generator

import cv2
import numpy as np
from flask import current_app


def decode_base64_image(image_data: str) -> np.ndarray:
    if "," in image_data:
        image_data = image_data.split(",", 1)[1]
    raw = base64.b64decode(image_data)
    array = np.frombuffer(raw, dtype=np.uint8)
    frame = cv2.imdecode(array, cv2.IMREAD_COLOR)
    if frame is None:
        raise ValueError("Unable to decode webcam frame")
    
    # Downscale high-resolution images to prevent Out-Of-Memory on 512MB RAM instances
    max_dim = 800
    h, w = frame.shape[:2]
    if max(h, w) > max_dim:
        scale = max_dim / max(h, w)
        frame = cv2.resize(frame, (int(w * scale), int(h * scale)), interpolation=cv2.INTER_AREA)
        
    return frame


def encode_jpeg(frame: np.ndarray) -> bytes:
    ok, buffer = cv2.imencode(".jpg", frame)
    if not ok:
        raise ValueError("Unable to encode frame")
    return buffer.tobytes()


def save_frame_screenshot(frame: np.ndarray, user_id: int, exam_id: int | None, reason: str) -> str:
    safe_reason = "".join(ch if ch.isalnum() or ch in ("-", "_") else "_" for ch in reason)
    timestamp = datetime.utcnow().strftime("%Y%m%d_%H%M%S_%f")
    file_name = f"user{user_id}_exam{exam_id or 'none'}_{safe_reason}_{timestamp}.jpg"
    
    # Try Cloudinary upload if configured
    try:
        from app.utils.security import upload_to_cloudinary_if_active
        ok, jpeg_buf = cv2.imencode(".jpg", frame)
        if ok:
            cloud_url = upload_to_cloudinary_if_active(jpeg_buf.tobytes(), "screenshots", file_name)
            if cloud_url:
                return cloud_url
    except Exception:
        pass
        
    # Local fallback
    directory = Path(current_app.config["SCREENSHOT_FOLDER"])
    directory.mkdir(parents=True, exist_ok=True)
    output_path = directory / file_name
    cv2.imwrite(str(output_path), frame)
    return f"screenshots/{file_name}"


def local_camera_stream(camera_index: int = 0) -> Generator[bytes, None, None]:
    capture = cv2.VideoCapture(camera_index)
    try:
        while capture.isOpened():
            success, frame = capture.read()
            if not success:
                break
            jpeg = encode_jpeg(frame)
            yield b"--frame\r\nContent-Type: image/jpeg\r\n\r\n" + jpeg + b"\r\n"
    finally:
        capture.release()
