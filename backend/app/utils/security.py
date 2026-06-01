from __future__ import annotations

import hashlib
import secrets
from functools import wraps
from pathlib import Path
from typing import Callable

from flask import abort, current_app, flash, redirect, request, url_for
from flask_login import current_user, login_required
from werkzeug.datastructures import FileStorage
from werkzeug.utils import secure_filename


IMAGE_EXTENSIONS = {"jpg", "jpeg", "png", "webp"}


def role_required(role: str) -> Callable:
    def decorator(view: Callable) -> Callable:
        @wraps(view)
        @login_required
        def wrapped(*args, **kwargs):
            if not current_user.is_authenticated or current_user.role != role:
                abort(403)
            if current_user.status != "active":
                flash("Your account is not active. Contact the exam administrator.", "danger")
                return redirect(url_for("auth.login"))
            return view(*args, **kwargs)

        return wrapped

    return decorator


def admin_required(view: Callable) -> Callable:
    return role_required("admin")(view)


def student_required(view: Callable) -> Callable:
    return role_required("student")(view)


def generate_token() -> str:
    return secrets.token_urlsafe(32)


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def token_matches(token: str, token_hash: str | None) -> bool:
    if not token_hash:
        return False
    return secrets.compare_digest(hash_token(token), token_hash)


def upload_to_cloudinary_if_active(file_bytes_or_path: bytes | str, folder: str, filename: str) -> str | None:
    cloud_name = current_app.config.get("CLOUDINARY_CLOUD_NAME")
    api_key = current_app.config.get("CLOUDINARY_API_KEY")
    secret = current_app.config.get("CLOUDINARY_SECRET")
    
    if not (cloud_name and api_key and secret):
        return None
        
    try:
        import cloudinary
        import cloudinary.uploader
        
        cloudinary.config(
            cloud_name=cloud_name,
            api_key=api_key,
            api_secret=secret,
            secure=True
        )
        
        public_id = filename.rsplit(".", 1)[0]
        res = cloudinary.uploader.upload(
            file_bytes_or_path,
            folder=f"smartproctor/{folder}",
            public_id=public_id,
            resource_type="auto"
        )
        return res.get("secure_url")
    except Exception as exc:
        current_app.logger.error("Cloudinary upload failed: %s", exc)
        return None


def save_profile_image(file: FileStorage) -> str:
    if not file or not file.filename:
        raise ValueError("No image file was selected.")
    extension = file.filename.rsplit(".", 1)[-1].lower() if "." in file.filename else ""
    if extension not in IMAGE_EXTENSIONS:
        raise ValueError("Profile picture must be JPG, PNG, or WebP.")
    
    safe_name = secure_filename(file.filename)
    unique_name = f"{secrets.token_hex(8)}_{safe_name}"
    
    # Try Cloudinary upload if configured
    try:
        file_bytes = file.read()
        file.seek(0) # reset file pointer
        cloud_url = upload_to_cloudinary_if_active(file_bytes, "profiles", unique_name)
        if cloud_url:
            return cloud_url
    except Exception:
        pass
        
    # Local fallback
    upload_dir = Path(current_app.config["PROFILE_UPLOAD_FOLDER"])
    upload_dir.mkdir(parents=True, exist_ok=True)
    output_path = upload_dir / unique_name
    file.save(output_path)
    return f"uploads/profiles/{unique_name}"


def request_ip() -> str:
    forwarded = request.headers.get("X-Forwarded-For", "")
    if forwarded:
        return forwarded.split(",", 1)[0].strip()
    return request.remote_addr or "unknown"
