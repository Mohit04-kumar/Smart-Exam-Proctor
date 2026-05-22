from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import pandas as pd


@dataclass(frozen=True)
class Question:
    id: str
    text: str
    options: list[str]
    correct_answer: str


class ExamSystem:
    """Small reusable MCQ engine used by the Flask routes and reports."""

    def __init__(self) -> None:
        self.title = "AI Proctored Aptitude Assessment"
        self.duration_seconds = 30 * 60
        self._questions = [
            Question(
                id="q1",
                text="Which Python library is primarily used for real-time computer vision?",
                options=["Pandas", "OpenCV", "Flask", "SQLite"],
                correct_answer="OpenCV",
            ),
            Question(
                id="q2",
                text="What does a high cheating probability score indicate?",
                options=[
                    "Excellent network speed",
                    "Higher likelihood of suspicious proctoring events",
                    "More questions answered correctly",
                    "Lower webcam resolution",
                ],
                correct_answer="Higher likelihood of suspicious proctoring events",
            ),
            Question(
                id="q3",
                text="Which HTTP method is most suitable for submitting exam answers?",
                options=["GET", "POST", "TRACE", "OPTIONS"],
                correct_answer="POST",
            ),
            Question(
                id="q4",
                text="Which database is used in this project for local persistence?",
                options=["MongoDB", "SQLite", "Redis", "Cassandra"],
                correct_answer="SQLite",
            ),
            Question(
                id="q5",
                text="YOLOv8 is commonly used for which AI task?",
                options=[
                    "Object detection",
                    "Password hashing",
                    "SQL migrations",
                    "CSS compilation",
                ],
                correct_answer="Object detection",
            ),
            Question(
                id="q6",
                text="What browser event often indicates a candidate left the exam tab?",
                options=["visibilitychange", "mouseover", "DOMContentLoaded", "resize"],
                correct_answer="visibilitychange",
            ),
            Question(
                id="q7",
                text="MediaPipe Face Mesh is useful for detecting which behavior?",
                options=[
                    "Head pose and facial landmarks",
                    "Database backups",
                    "Email delivery",
                    "Payment processing",
                ],
                correct_answer="Head pose and facial landmarks",
            ),
            Question(
                id="q8",
                text="Why are screenshots stored during suspicious events?",
                options=[
                    "To replace answer sheets",
                    "To provide audit evidence for review",
                    "To speed up Flask routing",
                    "To train Bootstrap components",
                ],
                correct_answer="To provide audit evidence for review",
            ),
        ]

    @property
    def total_questions(self) -> int:
        return len(self._questions)

    def get_public_questions(self) -> list[dict[str, Any]]:
        return [
            {"id": q.id, "text": q.text, "options": q.options}
            for q in self._questions
        ]

    def grade(self, answers: dict[str, str]) -> dict[str, Any]:
        detail = []
        correct = 0
        for question in self._questions:
            selected = answers.get(question.id, "")
            is_correct = selected == question.correct_answer
            correct += int(is_correct)
            detail.append(
                {
                    "id": question.id,
                    "question": question.text,
                    "selected": selected or "Not answered",
                    "correct_answer": question.correct_answer,
                    "is_correct": is_correct,
                }
            )
        score_percent = round((correct / len(self._questions)) * 100, 2)
        return {
            "correct_answers": correct,
            "total_questions": len(self._questions),
            "score_percent": score_percent,
            "detail": detail,
        }

    def report_dataframe(
        self,
        exam: dict[str, Any],
        logs: list[dict[str, Any]],
        answers: dict[str, str],
    ) -> pd.DataFrame:
        grade = self.grade(answers)
        rows = [
            {
                "section": "Exam Summary",
                "item": "Candidate",
                "value": exam.get("full_name", ""),
                "timestamp": exam.get("started_at", ""),
            },
            {
                "section": "Exam Summary",
                "item": "Score",
                "value": f"{exam.get('score_percent', 0)}%",
                "timestamp": exam.get("submitted_at", ""),
            },
            {
                "section": "Exam Summary",
                "item": "Cheating Score",
                "value": f"{exam.get('cheating_score', 0)}%",
                "timestamp": exam.get("submitted_at", ""),
            },
        ]
        for item in grade["detail"]:
            rows.append(
                {
                    "section": "Answers",
                    "item": item["question"],
                    "value": f"Selected: {item['selected']} | Correct: {item['correct_answer']}",
                    "timestamp": exam.get("submitted_at", ""),
                }
            )
        for log in logs:
            rows.append(
                {
                    "section": "Proctoring Log",
                    "item": log["event_type"],
                    "value": log["message"],
                    "timestamp": log["timestamp"],
                }
            )
        return pd.DataFrame(rows)
