from __future__ import annotations

import base64

import cv2
import numpy as np

from app import create_app
from app.extensions import db
from app.models import Exam, User
from config import TestingConfig


def make_app():
    app = create_app(TestingConfig)
    app.config.update(WTF_CSRF_ENABLED=False)
    return app


def test_student_login_and_dashboard():
    app = make_app()
    client = app.test_client()
    response = client.post(
        "/login",
        data={"username": "student", "password": "student123", "role": "student"},
        follow_redirects=True,
    )
    assert response.status_code == 200
    assert b"Candidate Portal" in response.data


def test_admin_dashboard_access():
    app = make_app()
    client = app.test_client()
    client.post("/login", data={"username": "admin", "password": "admin123", "role": "admin"})
    response = client.get("/admin/dashboard")
    assert response.status_code == 200
    assert b"Proctoring Dashboard" in response.data


def test_exam_lifecycle_submit():
    app = make_app()
    client = app.test_client()
    with client:
        client.post("/login", data={"username": "student", "password": "student123", "role": "student"})
        client.post("/student/device-check/complete", follow_redirects=True)
        start = client.post("/exam/start", follow_redirects=False)
        assert start.status_code == 302
        with app.app_context():
            exam = Exam.query.order_by(Exam.id.desc()).first()
            assert exam is not None
        response = client.post(
            "/api/exam/submit",
            json={"exam_id": exam.id, "answers": {"q1": "OpenCV"}},
        )
        assert response.status_code == 200
        assert response.json["redirect"].startswith("/report/")


def test_proctor_frame_api_no_face_logs():
    app = make_app()
    client = app.test_client()
    with client:
        client.post("/login", data={"username": "student", "password": "student123", "role": "student"})
        client.post("/student/device-check/complete")
        client.post("/exam/start")
        with app.app_context():
            user = User.query.filter_by(username="student").first()
            exam = Exam.query.filter_by(user_id=user.id).order_by(Exam.id.desc()).first()
        frame = np.zeros((120, 160, 3), dtype=np.uint8)
        ok, jpeg = cv2.imencode(".jpg", frame)
        assert ok
        image = "data:image/jpeg;base64," + base64.b64encode(jpeg.tobytes()).decode("ascii")
        response = client.post(
            "/api/proctor/frame",
            json={
                "exam_id": exam.id,
                "image": image,
                "fullscreen": True,
                "visibility_state": "visible",
                "tab_switch_count": 0,
            },
        )
        assert response.status_code == 200
        assert "cheating_score" in response.json
