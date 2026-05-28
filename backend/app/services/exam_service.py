from __future__ import annotations

import json
from typing import Any, Optional

import pandas as pd

from app.extensions import db
from app.models import ActivityLog, CheatingLog, Exam, ExamTemplate, User, utc_now
from app.services.schema_service import DEFAULT_QUESTIONS

try:
    from docx import Document
except Exception:
    Document = None


def get_active_template() -> ExamTemplate:
    template = ExamTemplate.query.filter_by(is_active=True).order_by(ExamTemplate.id.desc()).first()
    if template:
        return template
    template = ExamTemplate(
        title="AI Proctored Aptitude Assessment",
        description="Default assessment",
        duration_seconds=30 * 60,
        questions_json=json.dumps(DEFAULT_QUESTIONS),
        is_active=True,
        created_at=utc_now(),
    )
    db.session.add(template)
    db.session.commit()
    return template


def public_questions(template: ExamTemplate | None = None) -> list[dict[str, Any]]:
    template = template or get_active_template()
    return [
        {"id": item["id"], "text": item["text"], "options": item["options"]}
        for item in template.questions()
    ]


def parse_questions_from_text(text: str) -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = []
    if not text:
        return items

    blocks = [b.strip() for b in text.split('\n\n') if b.strip()]
    qid = 1
    for block in blocks:
        lines = [l.strip() for l in block.splitlines() if l.strip()]
        if not lines:
            continue

        qtext = lines[0]
        options: list[str] = []
        for opt in lines[1:]:
            clean = opt.lstrip('*').strip()
            if len(clean) > 2 and (clean[1] == ')' or clean[1] == '.'):
                clean = clean[2:].strip()
            options.append(clean)

        if not options:
            continue

        items.append({"id": f"q{qid}", "text": qtext, "options": options})
        qid += 1

    return items


def parse_questions_from_docx(uploaded) -> list[dict[str, Any]]:
    if Document is None:
        raise RuntimeError("DOCX parsing is unavailable (missing python-docx).")
    doc = Document(uploaded)
    text = "\n\n".join([p.text for p in doc.paragraphs if p.text and p.text.strip()])
    return parse_questions_from_text(text)


def parse_exam_questions(
    questions_text: str | None = None,
    questions_json: str | None = None,
    uploaded=None,
) -> list[dict[str, Any]]:
    questions: list[dict[str, Any]] = []
    if uploaded and getattr(uploaded, "filename", ""):
        questions = parse_questions_from_docx(uploaded)

    if not questions and questions_text:
        questions = parse_questions_from_text(questions_text)

    if not questions and questions_json is not None:
        try:
            questions = json.loads(questions_json)
            if not isinstance(questions, list):
                raise ValueError
        except ValueError as exc:
            raise ValueError("Questions must be valid JSON array data.") from exc

    return questions


def parse_exam_template_form(
    form: dict[str, Any],
    files: dict[str, Any],
    default_questions_json: str | None = None,
) -> tuple[str, str, int, list[dict[str, Any]], bool]:
    title = str(form.get("title", "")).strip()
    description = str(form.get("description", "")).strip()
    duration_minutes = int(form.get("duration_minutes") or 30)
    questions_json = default_questions_json or form.get("questions_json", "[]")

    questions = parse_exam_questions(
        questions_text=str(form.get("questions_text", "")).strip(),
        questions_json=questions_json,
        uploaded=files.get("docx_file"),
    )

    if not title:
        raise ValueError("Exam title is required.")
    if not questions:
        raise ValueError("Exam template must include at least one question.")

    return title, description, duration_minutes, questions, bool(form.get("is_active"))


def questions_to_text(questions: list[dict[str, Any]]) -> str:
    lines: list[str] = []
    for question in questions:
        lines.append(str(question.get("text", "")))
        for option in question.get("options", []):
            lines.append(str(option))
        lines.append("")
    return "\n".join(lines).strip()


def prepare_exam_template_values(template: ExamTemplate) -> dict[str, Any]:
    return {
        "title": template.title,
        "description": template.description or "",
        "duration_minutes": template.duration_seconds // 60,
        "questions_text": questions_to_text(template.questions()),
        "questions_json": template.questions_json,
        "is_active": template.is_active,
    }


def get_all_exam_templates() -> list[ExamTemplate]:
    return ExamTemplate.query.order_by(ExamTemplate.created_at.desc()).all()


def get_exam_template_by_id(template_id: int) -> Optional[ExamTemplate]:
    return db.session.get(ExamTemplate, template_id)


def get_exam_by_id(exam_id: int) -> Optional[Exam]:
    return db.session.get(Exam, exam_id)


def get_exam_for_student(exam_id: int, user_id: int) -> Optional[Exam]:
    exam = get_exam_by_id(exam_id)
    return exam if exam and exam.user_id == user_id else None


def set_active_exam_template(template: ExamTemplate) -> ExamTemplate:
    ExamTemplate.query.update({ExamTemplate.is_active: False})
    template.is_active = True
    template.updated_at = utc_now()
    db.session.commit()
    return template


def delete_exam_template(template: ExamTemplate) -> None:
    db.session.delete(template)
    db.session.commit()


def create_exam_template(
    title: str,
    description: str,
    duration_minutes: int,
    questions: list[dict[str, Any]],
    is_active: bool = False,
) -> ExamTemplate:
    if is_active:
        ExamTemplate.query.update({ExamTemplate.is_active: False})

    template = ExamTemplate(
        title=title,
        description=description,
        duration_seconds=max(1, duration_minutes) * 60,
        questions_json=json.dumps(questions),
        is_active=is_active,
        created_at=utc_now(),
    )
    db.session.add(template)
    db.session.commit()
    return template


def update_exam_template(
    template: ExamTemplate,
    title: str,
    description: str,
    duration_minutes: int,
    questions: list[dict[str, Any]],
    is_active: bool = False,
) -> ExamTemplate:
    if is_active:
        ExamTemplate.query.update({ExamTemplate.is_active: False})

    template.title = title
    template.description = description
    template.duration_seconds = max(1, duration_minutes) * 60
    template.set_questions(questions)
    template.is_active = is_active
    template.updated_at = utc_now()
    db.session.commit()
    return template


def create_exam(
    student: User,
    browser_info: str | None = None,
    device_check_passed: bool = False,
) -> Exam:
    template = get_active_template()
    questions = template.questions()
    exam = Exam(
        user_id=student.id,
        template_id=template.id,
        title=template.title,
        started_at=utc_now(),
        duration_seconds=template.duration_seconds,
        total_questions=len(questions),
        status="in_progress",
        device_check_passed=device_check_passed,
        browser_info=browser_info,
    )
    db.session.add(exam)
    db.session.commit()
    return exam


def questions_for_exam(exam: Exam) -> list[dict[str, Any]]:
    if exam.template:
        return exam.template.questions()
    return DEFAULT_QUESTIONS


def grade_answers(exam: Exam, answers: dict[str, str]) -> dict[str, Any]:
    questions = questions_for_exam(exam)
    detail = []
    correct = 0
    for question in questions:
        selected = answers.get(question["id"], "")
        is_correct = selected == question["correct_answer"]
        correct += int(is_correct)
        detail.append(
            {
                "id": question["id"],
                "question": question["text"],
                "selected": selected or "Not answered",
                "correct_answer": question["correct_answer"],
                "is_correct": is_correct,
            }
        )
    total = max(len(questions), 1)
    return {
        "correct_answers": correct,
        "total_questions": len(questions),
        "score_percent": round((correct / total) * 100, 2),
        "detail": detail,
    }


def submit_exam(exam: Exam, answers: dict[str, str], cheating_score: float) -> dict[str, Any]:
    grade = grade_answers(exam, answers)
    exam.set_answers(answers)
    exam.correct_answers = grade["correct_answers"]
    exam.score_percent = grade["score_percent"]
    exam.cheating_score = max(float(exam.cheating_score or 0), float(cheating_score or 0))
    exam.submitted_at = utc_now()
    exam.status = "submitted"
    db.session.commit()
    return grade


def update_exam_risk(exam: Exam, risk_score: float, microphone_noise_score: float | None = None) -> None:
    exam.cheating_score = max(float(exam.cheating_score or 0), float(risk_score or 0))
    if microphone_noise_score is not None:
        exam.microphone_noise_score = max(
            float(exam.microphone_noise_score or 0),
            float(microphone_noise_score or 0),
        )
    db.session.commit()


def integrity_result(score: float, logs: list[CheatingLog]) -> str:
    severity_counts = {severity: 0 for severity in ("low", "medium", "high", "critical")}
    for log in logs:
        severity_counts[str(log.severity or "low").lower()] = severity_counts.get(str(log.severity or "low").lower(), 0) + 1

    if severity_counts.get("critical", 0) or score >= 75:
        return "Critical"
    if severity_counts.get("high", 0) >= 2 or score >= 45:
        return "Suspicious"
    if logs or score >= 15:
        return "Warning"
    return "Clean"


def report_summary(exam: Exam, logs: list[CheatingLog]) -> dict[str, Any]:
    start_log = (
        ActivityLog.query.filter_by(exam_id=exam.id, activity="exam_started")
        .order_by(ActivityLog.timestamp.desc())
        .first()
    )
    metadata = start_log.metadata_dict() if start_log else {}
    return {
        "total_violations": len(logs),
        "suspicion_score": round(float(exam.cheating_score or 0), 2),
        "identity_verification": metadata.get("identity_verification", "passed" if exam.student.verification_status == "verified" else "not confirmed"),
        "liveness_verification": metadata.get("liveness_verification", "not confirmed"),
        "spoof_detection": metadata.get("spoof_detection", "not confirmed"),
        "final_integrity_result": integrity_result(float(exam.cheating_score or 0), logs),
    }


def report_dataframe(exam: Exam, logs: list[CheatingLog]) -> pd.DataFrame:
    grade = grade_answers(exam, exam.answers())
    summary = report_summary(exam, logs)
    rows = [
        {
            "section": "Exam Summary",
            "item": "Candidate",
            "value": exam.student.full_name,
            "timestamp": exam.started_at,
        },
        {
            "section": "Exam Summary",
            "item": "Score",
            "value": f"{exam.score_percent}%",
            "timestamp": exam.submitted_at or "",
        },
        {
            "section": "Exam Summary",
            "item": "AI Risk Score",
            "value": f"{exam.cheating_score}%",
            "timestamp": exam.submitted_at or "",
        },
        {
            "section": "Exam Summary",
            "item": "Total Violations",
            "value": summary["total_violations"],
            "timestamp": exam.submitted_at or "",
        },
        {
            "section": "Exam Summary",
            "item": "Final Integrity Result",
            "value": summary["final_integrity_result"],
            "timestamp": exam.submitted_at or "",
        },
        {
            "section": "Verification",
            "item": "Identity",
            "value": summary["identity_verification"],
            "timestamp": exam.started_at,
        },
        {
            "section": "Verification",
            "item": "Liveness",
            "value": summary["liveness_verification"],
            "timestamp": exam.started_at,
        },
        {
            "section": "Verification",
            "item": "Spoof Detection",
            "value": summary["spoof_detection"],
            "timestamp": exam.started_at,
        },
    ]
    for item in grade["detail"]:
        rows.append(
            {
                "section": "Answers",
                "item": item["question"],
                "value": f"Selected: {item['selected']} | Correct: {item['correct_answer']}",
                "timestamp": exam.submitted_at or "",
            }
        )
    for log in logs:
        rows.append(
            {
                "section": "Proctoring Log",
                "item": log.event_type,
                "value": log.message,
                "timestamp": log.timestamp,
            }
        )
    return pd.DataFrame(rows)
