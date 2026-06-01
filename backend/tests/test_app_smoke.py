from __future__ import annotations

import base64

import cv2
import numpy as np

from app import create_app
from app.extensions import db
from app.models import CheatingLog, Exam, User
from config import TestingConfig


def make_app():
    app = create_app(TestingConfig)
    app.config.update(WTF_CSRF_ENABLED=False)
    return app


def mark_exam_ready(client, app):
    with app.app_context():
        user = User.query.filter_by(username="student").first()
        user_id = user.id
        user.verification_status = "verified"
        user.profile_image = "uploads/profiles/test.jpg"
        user.set_face_encoding([0.0] * 128)
        db.session.commit()
    with client.session_transaction() as sess:
        sess["identity_verified"] = True
        sess["identity_verified_user_id"] = user_id
        sess["liveness_confirmed"] = True
        sess["liveness_verified_user_id"] = user_id
        sess["spoof_detected"] = False
        sess["spoof_detected_user_id"] = user_id
        sess["webcam_permission"] = True
        sess["microphone_permission"] = True
        sess["browser_compatible"] = True
        sess["fullscreen_active"] = True
        sess["tab_focused"] = True
        sess["device_check_passed"] = True


def test_student_login_and_dashboard():
    app = make_app()
    client = app.test_client()
    response = client.post(
        "/login",
        data={"username": "student", "password": "student123", "role": "student"},
        follow_redirects=True,
    )
    assert response.status_code == 200
    assert b"Start Exam" in response.data
    assert b"Face Verify" not in response.data
    assert b"Device Check" not in response.data


def test_admin_dashboard_access():
    app = make_app()
    client = app.test_client()
    client.post("/login", data={"username": "admin", "password": "admin-secure-proctor-fallback-2026", "role": "admin"})
    response = client.get("/admin/dashboard")
    assert response.status_code == 200
    assert b"Proctoring Dashboard" in response.data


def test_admin_can_delete_student_account():
    app = make_app()
    client = app.test_client()

    with app.app_context():
        user = User(
            username="delete_test",
            roll_number="delete_test",
            role="student",
            full_name="Delete Test",
            phone_number="0000000000",
            email="delete_test@example.com",
            email_verified=False,
            verification_status="pending",
            warning_count=0,
            status="active",
            created_at="2026-01-01T00:00:00",
        )
        user.set_password("password123")
        db.session.add(user)
        db.session.commit()
        user_id = user.id

    client.post("/login", data={"username": "admin", "password": "admin-secure-proctor-fallback-2026", "role": "admin"})
    response = client.post(f"/admin/students/{user_id}/delete", follow_redirects=True)
    assert response.status_code == 200
    assert b"has been deleted" in response.data

    with app.app_context():
        assert User.query.get(user_id) is None


def test_exam_lifecycle_submit():
    app = make_app()
    client = app.test_client()
    with client:
        client.post("/login", data={"username": "student", "password": "student123", "role": "student"})
        mark_exam_ready(client, app)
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


def test_start_exam_requires_registered_profile_photo():
    app = make_app()
    client = app.test_client()
    with client:
        client.post("/login", data={"username": "student", "password": "student123", "role": "student"})
        response = client.post("/exam/start", headers={"Accept": "application/json"})
        assert response.status_code == 400
        assert response.json["profile_complete"] is False
        assert response.json["message"].startswith("Unable to start exam")


def test_start_exam_allows_pre_exam_verification_without_stored_profile_image():
    app = make_app()
    client = app.test_client()
    with client:
        client.post("/login", data={"username": "student", "password": "student123", "role": "student"})
        with app.app_context():
            user = User.query.filter_by(username="student").first()
            user.profile_image = None
            user.face_encoding_json = None
            user.verification_status = "verified"
            user.set_pre_exam_face_encoding([0.0] * 128)
            db.session.commit()
            user_id = user.id
        with client.session_transaction() as sess:
            sess["identity_verified"] = True
            sess["identity_verified_user_id"] = user_id
            sess["liveness_confirmed"] = True
            sess["liveness_verified_user_id"] = user_id
            sess["spoof_detected"] = False
            sess["spoof_detected_user_id"] = user_id
            sess["webcam_permission"] = True
            sess["microphone_permission"] = True
            sess["browser_compatible"] = True
            sess["fullscreen_active"] = True
            sess["tab_focused"] = True
            sess["device_check_passed"] = True
        response = client.post("/exam/start", follow_redirects=False)
        assert response.status_code == 302
        with app.app_context():
            exam = Exam.query.order_by(Exam.id.desc()).first()
            assert exam is not None
            assert exam.user_id == user_id


def test_proctor_frame_api_no_face_logs():
    app = make_app()
    client = app.test_client()
    with client:
        client.post("/login", data={"username": "student", "password": "student123", "role": "student"})
        mark_exam_ready(client, app)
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


def test_browser_security_event_scores_and_logs():
    app = make_app()
    client = app.test_client()
    with client:
        client.post("/login", data={"username": "student", "password": "student123", "role": "student"})
        mark_exam_ready(client, app)
        client.post("/exam/start")
        with app.app_context():
            user = User.query.filter_by(username="student").first()
            exam = Exam.query.filter_by(user_id=user.id).order_by(Exam.id.desc()).first()

        response = client.post(
            "/api/proctor/browser-event",
            json={
                "exam_id": exam.id,
                "event_type": "tab_switch",
                "fullscreen": False,
                "visibility_state": "hidden",
                "tab_switch_count": 1,
            },
        )

        assert response.status_code == 200
        assert response.json["cheating_score"] >= 10
        with app.app_context():
            log = CheatingLog.query.filter_by(exam_id=exam.id, event_type="tab_switch").first()
            assert log is not None
            assert log.warning_level == 2
            assert log.score_delta == 10


def test_navigation_locked_during_active_exam():
    app = make_app()
    client = app.test_client()
    with client:
        client.post("/login", data={"username": "student", "password": "student123", "role": "student"})
        mark_exam_ready(client, app)
        # Start the exam
        client.post("/exam/start")
        with app.app_context():
            user = User.query.filter_by(username="student").first()
            exam = Exam.query.filter_by(user_id=user.id).order_by(Exam.id.desc()).first()
            assert exam is not None
            assert exam.status == "in_progress"

        # Try navigating to the profile page
        response = client.get("/student/profile", follow_redirects=False)
        # It should redirect (302) to the exam page
        assert response.status_code == 302
        assert response.headers["Location"].endswith(f"/exam/{exam.id}")

        # Try navigating to the student dashboard
        response = client.get("/student/dashboard", follow_redirects=False)
        assert response.status_code == 302
        assert response.headers["Location"].endswith(f"/exam/{exam.id}")

        # Try navigating to the landing page /
        response = client.get("/", follow_redirects=False)
        assert response.status_code == 302
        assert response.headers["Location"].endswith(f"/exam/{exam.id}")

        # Try accessing active exam page - it should be allowed (200)
        response = client.get(f"/exam/{exam.id}")
        assert response.status_code == 200

