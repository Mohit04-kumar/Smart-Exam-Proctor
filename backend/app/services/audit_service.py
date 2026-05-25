from __future__ import annotations

import json
from typing import Any

from app.extensions import db
from app.models import ActivityLog, utc_now


def log_activity(
    user_id: int,
    activity: str,
    exam_id: int | None = None,
    metadata: dict[str, Any] | None = None,
    confidence_score: float | None = None,
    remarks: str | None = None,
) -> ActivityLog:
    entry = ActivityLog(
        user_id=user_id,
        exam_id=exam_id,
        activity=activity,
        timestamp=utc_now(),
        metadata_json=json.dumps(metadata or {}),
        confidence_score=float(confidence_score or 0.0),
        remarks=remarks,
    )
    db.session.add(entry)
    db.session.commit()
    return entry
