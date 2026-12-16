from __future__ import annotations

from sqlalchemy import desc, func

from app.extensions import db
from app.models import ActivityLog, CheatingLog, Exam, Screenshot, User


def dashboard_metrics() -> dict:
    totals = {
        "candidates": User.query.filter_by(role="student").count(),
        "admins": User.query.filter_by(role="admin").count(),
        "exams": Exam.query.count(),
        "warnings": CheatingLog.query.count(),
        "screenshots": Screenshot.query.count(),
        "avg_risk": float(db.session.query(func.coalesce(func.avg(Exam.cheating_score), 0)).scalar() or 0),
    }
    severity = [
        {"severity": row[0] or "unknown", "count": int(row[1])}
        for row in db.session.query(CheatingLog.severity, func.count(CheatingLog.id))
        .group_by(CheatingLog.severity)
        .all()
    ]
    events = [
        {"event_type": row[0] or "unknown", "count": int(row[1])}
        for row in db.session.query(CheatingLog.event_type, func.count(CheatingLog.id))
        .group_by(CheatingLog.event_type)
        .order_by(desc(func.count(CheatingLog.id)))
        .limit(8)
        .all()
    ]
    score_rows = (
        Exam.query.order_by(Exam.started_at.desc())
        .limit(12)
        .with_entities(Exam.started_at, Exam.score_percent, Exam.cheating_score)
        .all()
    )
    scores = [
        {
            "started_at": row.started_at,
            "score_percent": float(row.score_percent or 0),
            "cheating_score": float(row.cheating_score or 0),
        }
        for row in reversed(score_rows)
    ]
    return {"totals": totals, "severity": severity, "events": events, "scores": scores}


def candidate_summary() -> list[dict]:
    rows = (
        db.session.query(
            User,
            func.count(Exam.id).label("exams_taken"),
            func.coalesce(func.avg(Exam.score_percent), 0).label("avg_score"),
            func.coalesce(func.max(Exam.cheating_score), 0).label("max_cheating_score"),
            func.max(Exam.started_at).label("last_exam_at"),
        )
        .outerjoin(Exam, Exam.user_id == User.id)
        .filter(User.role == "student")
        .group_by(User.id)
        .order_by(User.full_name.asc())
        .all()
    )
    return [
        {
            "user": user,
            "exams_taken": int(exams_taken or 0),
            "avg_score": float(avg_score or 0),
            "max_cheating_score": float(max_cheating_score or 0),
            "last_exam_at": last_exam_at,
            "verification_status": user.verification_status,
            "warning_count": int(user.warning_count or 0),
            "roll_number": user.roll_number or user.username,
        }
        for user, exams_taken, avg_score, max_cheating_score, last_exam_at in rows
    ]


def recent_logs(limit: int = 25) -> list[CheatingLog]:
    return CheatingLog.query.order_by(CheatingLog.timestamp.desc()).limit(limit).all()


def recent_exams(limit: int = 20) -> list[Exam]:
    return Exam.query.order_by(Exam.started_at.desc()).limit(limit).all()


def recent_activity(limit: int = 20) -> list[ActivityLog]:
    return ActivityLog.query.order_by(ActivityLog.timestamp.desc()).limit(limit).all()


def recent_screenshots(limit: int = 200) -> list[Screenshot]:
    return Screenshot.query.order_by(Screenshot.timestamp.desc()).limit(limit).all()


def serialize_log(log: CheatingLog) -> dict:
    return {
        "id": log.id,
        "user_id": log.user_id,
        "event_type": log.event_type,
        "severity": log.severity,
        "confidence": log.confidence,
        "message": log.message,
        "timestamp": log.timestamp,
        "full_name": log.user.full_name if log.user else "",
        "exam_id": log.exam_id,
        "warning_level": log.warning_level,
        "score_delta": log.score_delta,
        "risk_score": log.risk_score,
    }


def serialize_activity(item: ActivityLog) -> dict:
    return {
        "id": item.id,
        "user_id": item.user_id,
        "activity": item.activity,
        "timestamp": item.timestamp,
        "full_name": item.user.full_name if item.user else "",
        "exam_id": item.exam_id,
        "confidence_score": item.confidence_score,
        "remarks": item.remarks or "",
    }
