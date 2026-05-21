from __future__ import annotations

from collections import Counter
from typing import Any

from app.models import CheatingLog, Exam
from app.services.exam_service import grade_answers


def get_student_exams(user_id: int, limit: int = 15) -> list[Exam]:
    return (
        Exam.query.filter_by(user_id=user_id)
        .order_by(Exam.started_at.desc())
        .limit(limit)
        .all()
    )


def get_student_logs(user_id: int, limit: int = 20) -> list[CheatingLog]:
    return (
        CheatingLog.query.filter_by(user_id=user_id)
        .order_by(CheatingLog.timestamp.desc())
        .limit(limit)
        .all()
    )


def get_exam_logs(exam_id: int, limit: int = 300) -> list[CheatingLog]:
    return (
        CheatingLog.query.filter_by(exam_id=exam_id)
        .order_by(CheatingLog.timestamp.desc())
        .limit(limit)
        .all()
    )


def prepare_student_analytics(exams: list[Exam], logs: list[CheatingLog]) -> dict[str, Any]:
    exam_series = [
        {
            "started_at": exam.started_at,
            "score_percent": float(exam.score_percent or 0),
            "cheating_score": float(exam.cheating_score or 0),
        }
        for exam in reversed(exams)
    ]
    severity_counts = dict(Counter(log.severity for log in logs))
    event_counts = dict(Counter(log.event_type.replace("_", " ") for log in logs))
    return {
        "exam_series": exam_series,
        "severity_counts": severity_counts,
        "event_counts": event_counts,
        "log_count": len(logs),
    }


def get_student_dashboard_context(user_id: int, device_ready: bool = False) -> dict[str, Any]:
    exams = get_student_exams(user_id)
    logs = get_student_logs(user_id)
    return {
        "exams": exams,
        "logs": logs,
        "student_metrics": prepare_student_analytics(exams, logs),
        "device_ready": device_ready,
    }


def get_student_report_context(exam_id: int, limit: int = 300) -> dict[str, Any]:
    logs = get_exam_logs(exam_id, limit=limit)
    return {
        "logs": logs,
        "grade": lambda exam: grade_answers(exam, exam.answers()),
    }
