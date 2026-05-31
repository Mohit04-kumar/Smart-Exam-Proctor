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


def generate_report_docx(exam: Exam, logs: list[CheatingLog]) -> io.BytesIO:
    import io
    from docx import Document
    from docx.shared import Inches, Pt, RGBColor
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    from docx.oxml import parse_xml
    from docx.oxml.ns import nsdecls

    if Document is None:
        raise RuntimeError("Word report generation is unavailable (missing python-docx).")

    doc = Document()

    # Set up professional page margins (1 inch on all sides)
    for section in doc.sections:
        section.top_margin = Inches(1)
        section.bottom_margin = Inches(1)
        section.left_margin = Inches(1)
        section.right_margin = Inches(1)

    # Style definitions
    style_normal = doc.styles['Normal']
    font = style_normal.font
    font.name = 'Arial'
    font.size = Pt(10.5)
    font.color.rgb = RGBColor(15, 23, 42) # Charcoal

    # Document Header Title
    title_p = doc.add_paragraph()
    title_p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    title_p.paragraph_format.space_before = Pt(12)
    title_p.paragraph_format.space_after = Pt(4)
    title_run = title_p.add_run("SMART EXAM PROCTOR")
    title_run.bold = True
    title_run.font.size = Pt(22)
    title_run.font.color.rgb = RGBColor(37, 99, 235) # Elegant Corporate Blue

    subtitle_p = doc.add_paragraph()
    subtitle_p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    subtitle_p.paragraph_format.space_after = Pt(24)
    subtitle_run = subtitle_p.add_run("Official Candidate Assessment & Integrity Verification Report")
    subtitle_run.italic = True
    subtitle_run.font.size = Pt(12)
    subtitle_run.font.color.rgb = RGBColor(100, 116, 139) # Cool Slate Gray

    # Section 1: Candidate & Assessment Details
    h1 = doc.add_paragraph()
    h1.paragraph_format.space_before = Pt(14)
    h1.paragraph_format.space_after = Pt(8)
    h1_run = h1.add_run("1. Candidate & Assessment Information")
    h1_run.bold = True
    h1_run.font.size = Pt(13)
    h1_run.font.color.rgb = RGBColor(30, 41, 59)

    table_info = doc.add_table(rows=6, cols=2)
    table_info.autofit = False
    
    info_data = [
        ("Candidate Name", exam.student.full_name),
        ("Enrollment Number", exam.student.roll_number or exam.student.username),
        ("Email Address", exam.student.email or "N/A"),
        ("Phone Number", exam.student.phone_number or "N/A"),
        ("Assessment Title", exam.title),
        ("Date & Time (UTC)", exam.started_at.strftime("%Y-%m-%d %H:%M:%S") if exam.started_at else "N/A"),
    ]
    
    for idx, (label, val) in enumerate(info_data):
        row = table_info.rows[idx]
        cell_lbl = row.cells[0]
        cell_lbl.text = label
        cell_lbl.paragraphs[0].runs[0].bold = True
        cell_val = row.cells[1]
        cell_val.text = str(val)
        
    doc.add_paragraph().paragraph_format.space_after = Pt(16)

    # Section 2: Performance & Integrity Summary
    h2 = doc.add_paragraph()
    h2.paragraph_format.space_before = Pt(14)
    h2.paragraph_format.space_after = Pt(8)
    h2_run = h2.add_run("2. Performance & Integrity Summary")
    h2_run.bold = True
    h2_run.font.size = Pt(13)
    h2_run.font.color.rgb = RGBColor(30, 41, 59)

    summary = report_summary(exam, logs)
    
    table_summary = doc.add_table(rows=8, cols=2)
    table_summary.autofit = False
    
    summary_data = [
        ("Academic Score", f"{exam.score_percent:.1f}%"),
        ("Correct Answers", f"{exam.correct_answers} / {exam.total_questions}"),
        ("AI Proctoring Risk Index", f"{summary['suspicion_score']:.1f}%"),
        ("Total Recorded Violations", str(summary['total_violations'])),
        ("Face Verification Status", str(summary['identity_verification']).title()),
        ("Liveness Check Status", str(summary['liveness_verification']).title()),
        ("Anti-Spoof Check", str(summary['spoof_detection']).title()),
        ("Overall Integrity Verdict", str(summary['final_integrity_result']).upper()),
    ]
    
    for idx, (label, val) in enumerate(summary_data):
        row = table_summary.rows[idx]
        cell_lbl = row.cells[0]
        cell_lbl.text = label
        cell_lbl.paragraphs[0].runs[0].bold = True
        
        cell_val = row.cells[1]
        cell_val.text = str(val)
        if label == "Overall Integrity Verdict":
            verdict_run = cell_val.paragraphs[0].runs[0]
            verdict_run.bold = True
            if val == "CLEAN":
                verdict_run.font.color.rgb = RGBColor(16, 185, 129) # Emerald Green
            elif val == "WARNING":
                verdict_run.font.color.rgb = RGBColor(245, 158, 11) # Amber
            else:
                verdict_run.font.color.rgb = RGBColor(239, 68, 68) # Red

    doc.add_paragraph().paragraph_format.space_after = Pt(16)

    # Section 3: Answer Breakdown
    h3 = doc.add_paragraph()
    h3.paragraph_format.space_before = Pt(14)
    h3.paragraph_format.space_after = Pt(8)
    h3_run = h3.add_run("3. Detailed Answer Breakdown")
    h3_run.bold = True
    h3_run.font.size = Pt(13)
    h3_run.font.color.rgb = RGBColor(30, 41, 59)

    grade = grade_answers(exam, exam.answers())
    
    table_answers = doc.add_table(rows=1, cols=4)
    table_answers.autofit = False
    
    hdr_cells = table_answers.rows[0].cells
    hdr_cells[0].text = 'Question'
    hdr_cells[1].text = 'Selected Answer'
    hdr_cells[2].text = 'Correct Answer'
    hdr_cells[3].text = 'Result'
    
    for cell in hdr_cells:
        cell.paragraphs[0].runs[0].bold = True
        shading_elm = parse_xml(r'<w:shd {} w:fill="F1F5F9"/>'.format(nsdecls('w')))
        cell._tc.get_or_add_tcPr().append(shading_elm)
        
    for item in grade["detail"]:
        row_cells = table_answers.add_row().cells
        row_cells[0].text = str(item["question"])
        row_cells[1].text = str(item["selected"])
        row_cells[2].text = str(item["correct_answer"])
        row_cells[3].text = "Correct" if item["is_correct"] else "Incorrect"
        
        res_run = row_cells[3].paragraphs[0].runs[0]
        res_run.bold = True
        if item["is_correct"]:
            res_run.font.color.rgb = RGBColor(16, 185, 129)
        else:
            res_run.font.color.rgb = RGBColor(239, 68, 68)

    doc.add_paragraph().paragraph_format.space_after = Pt(16)

    # Section 4: Proctoring Logs
    h4 = doc.add_paragraph()
    h4.paragraph_format.space_before = Pt(14)
    h4.paragraph_format.space_after = Pt(8)
    h4_run = h4.add_run("4. Integrity & Proctoring Incident Log")
    h4_run.bold = True
    h4_run.font.size = Pt(13)
    h4_run.font.color.rgb = RGBColor(30, 41, 59)

    if logs:
        table_logs = doc.add_table(rows=1, cols=4)
        table_logs.autofit = False
        
        hdr_log_cells = table_logs.rows[0].cells
        hdr_log_cells[0].text = 'Timestamp'
        hdr_log_cells[1].text = 'Incident Category'
        hdr_log_cells[2].text = 'Severity'
        hdr_log_cells[3].text = 'Description / Details'
        
        for cell in hdr_log_cells:
            cell.paragraphs[0].runs[0].bold = True
            shading_elm = parse_xml(r'<w:shd {} w:fill="F1F5F9"/>'.format(nsdecls('w')))
            cell._tc.get_or_add_tcPr().append(shading_elm)
            
        for log in logs:
            row_cells = table_logs.add_row().cells
            row_cells[0].text = log.timestamp.strftime("%H:%M:%S") if log.timestamp else "N/A"
            row_cells[1].text = log.event_type.replace("_", " ").title()
            row_cells[2].text = log.severity.upper()
            row_cells[3].text = log.message
            
            sev_run = row_cells[2].paragraphs[0].runs[0]
            sev_run.bold = True
            if log.severity == "critical":
                sev_run.font.color.rgb = RGBColor(239, 68, 68)
            elif log.severity == "high":
                sev_run.font.color.rgb = RGBColor(245, 158, 11)
            elif log.severity == "medium":
                sev_run.font.color.rgb = RGBColor(59, 130, 246)
            else:
                sev_run.font.color.rgb = RGBColor(100, 116, 139)
    else:
        p_empty = doc.add_paragraph()
        p_empty.add_run("No suspicious incidents or proctoring warnings were recorded during this assessment. Integrity index is 100% clean.")
        p_empty.paragraph_format.space_before = Pt(4)

    doc.add_paragraph().paragraph_format.space_after = Pt(28)

    # Footer confidential note
    footer_p = doc.add_paragraph()
    footer_p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    footer_run = footer_p.add_run("CONFIDENTIAL - AUTOMATICALLY COMPILED BY SMART EXAM PROCTOR INTEGRITY SERVICE")
    footer_run.font.size = Pt(8.5)
    footer_run.font.color.rgb = RGBColor(148, 163, 184)

    buffer = io.BytesIO()
    doc.save(buffer)
    buffer.seek(0)
    return buffer
