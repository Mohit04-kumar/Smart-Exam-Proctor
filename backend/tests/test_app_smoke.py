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


def test_admin_exam_creation_preserves_correct_answer_and_grades():
    app = make_app()
    client = app.test_client()
    client.post("/login", data={"username": "admin", "password": "admin-secure-proctor-fallback-2026", "role": "admin"})
    response = client.post(
        "/admin/exams",
        data={
            "title": "Math & Logic <Quiz>",
            "description": "Basic checks",
            "duration_minutes": "15",
            "questions_text": "What is 2+2?\nA) 3\n*B) 4\nC) 5",
            "is_active": "on",
        },
        follow_redirects=True,
    )
    assert response.status_code == 200

    with app.app_context():
        from app.models import ExamTemplate
        from app.services.exam_service import grade_answers, questions_to_text

        template = ExamTemplate.query.filter_by(title="Math & Logic <Quiz>").first()
        assert template is not None
        qs = template.questions()
        assert len(qs) == 1
        assert qs[0]["correct_answer"] == "4"
        assert "*4" in questions_to_text(qs)

        user = User.query.filter_by(username="student").first()
        exam = Exam(
            user_id=user.id,
            template_id=template.id,
            title=template.title,
            duration_seconds=900,
            total_questions=1,
            status="submitted",
        )
        db.session.add(exam)
        db.session.commit()
        grade = grade_answers(exam, {"q1": "4"})
        assert grade["correct_answers"] == 1
        assert grade["score_percent"] == 100.0


def test_download_report_pdf_handles_iso_timestamps_and_xml_chars():
    app = make_app()
    client = app.test_client()
    with client:
        client.post("/login", data={"username": "student", "password": "student123", "role": "student"})
        mark_exam_ready(client, app)
        client.post("/exam/start")
        with app.app_context():
            user = User.query.filter_by(username="student").first()
            exam = Exam.query.filter_by(user_id=user.id).order_by(Exam.id.desc()).first()
            exam.title = "Security & Compliance <Test>"
            db.session.add(
                CheatingLog(
                    user_id=user.id,
                    exam_id=exam.id,
                    event_type="tab_switch",
                    severity="medium",
                    confidence=0.95,
                    message="Tab switched <outside> & lost focus",
                    risk_score=10.0,
                    warning_level=2,
                    score_delta=10.0,
                )
            )
            db.session.commit()
            exam_id = exam.id

        submit_resp = client.post("/api/exam/submit", json={"exam_id": exam_id, "answers": {"q1": "OpenCV"}})
        assert submit_resp.status_code == 200

        response = client.get(f"/download/report/{exam_id}")
        assert response.status_code == 200
        assert response.mimetype == "application/pdf"
        assert response.data.startswith(b"%PDF")


def test_admin_can_delete_student_with_exams_and_logs():
    app = make_app()
    client = app.test_client()
    with app.app_context():
        user = User(
            username="delete_with_exam",
            roll_number="delete_with_exam",
            role="student",
            full_name="Delete With Exam",
            phone_number="0000000000",
            email="delete_with_exam@example.com",
            email_verified=False,
            verification_status="verified",
            warning_count=1,
            status="active",
            created_at="2026-01-01T00:00:00",
        )
        user.set_password("password123")
        db.session.add(user)
        db.session.commit()
        exam = Exam(
            user_id=user.id,
            title="Cascade Check",
            duration_seconds=600,
            total_questions=1,
            status="submitted",
        )
        db.session.add(exam)
        db.session.commit()
        db.session.add(
            CheatingLog(
                user_id=user.id,
                exam_id=exam.id,
                event_type="no_face",
                severity="high",
                confidence=0.9,
                message="No face",
            )
        )
        db.session.commit()
        user_id = user.id

    client.post("/login", data={"username": "admin", "password": "admin-secure-proctor-fallback-2026", "role": "admin"})
    response = client.post(f"/admin/students/{user_id}/delete", follow_redirects=True)
    assert response.status_code == 200
    assert b"has been deleted" in response.data

    with app.app_context():
        assert db.session.get(User, user_id) is None
        assert Exam.query.filter_by(user_id=user_id).count() == 0

    for route in ("/admin/dashboard", "/admin/students", "/admin/exams", "/admin/logs", "/admin/snapshots", "/admin/activity"):
        page = client.get(route)
        assert page.status_code == 200


def test_api_validation_and_session_csrf():
    app = make_app()
    client = app.test_client()
    client.post("/login", data={"username": "student", "password": "student123", "role": "student"})

    bad_frame = client.post("/api/proctor/frame", json={"exam_id": "abc", "image": "data:image/jpeg;base64,AA=="})
    assert bad_frame.status_code == 400

    bad_submit = client.post("/api/exam/submit", json={"exam_id": "not-an-int", "answers": {}})
    assert bad_submit.status_code == 400

    app.config["WTF_CSRF_ENABLED"] = True
    no_csrf = client.post("/api/activity", json={"activity": "ping"})
    assert no_csrf.status_code == 400


def test_snapshots_template_preserves_external_urls():
    app = make_app()
    client = app.test_client()
    with app.app_context():
        from app.models import Screenshot

        user = User.query.filter_by(username="student").first()
        db.session.add(
            Screenshot(
                user_id=user.id,
                path="https://res.cloudinary.com/demo/image/upload/sample.jpg",
                reason="no_face",
            )
        )
        db.session.commit()

    client.post("/login", data={"username": "admin", "password": "admin-secure-proctor-fallback-2026", "role": "admin"})
    response = client.get("/admin/snapshots")
    assert response.status_code == 200
    assert b"https://res.cloudinary.com/demo/image/upload/sample.jpg" in response.data
    assert b"/static/https://" not in response.data


def test_landing_page_renders_full_sections():
    app = make_app()
    client = app.test_client()
    response = client.get("/")
    assert response.status_code == 200
    for marker in (b"landingNav", b"Intelligent Online Exam Proctoring", b"capabilities", b"pipeline", b"roles", b"workflow"):
        assert marker in response.data


def test_auth_pages_render_pro_theme():
    app = make_app()
    client = app.test_client()
    for path in ("/login", "/register", "/forgot-password"):
        resp = client.get(path)
        assert resp.status_code == 200
        assert b"landingNav" in resp.data
        assert b"pro-auth-card" in resp.data


def test_identity_liveness_requires_blink_or_motion_across_frames(monkeypatch):
    from types import SimpleNamespace
    from app.services import identity_service

    app = make_app()
    frames = iter([
        SimpleNamespace(
            valid=False,
            message="Complete the live challenge.",
            guidance="Hold steady",
            confidence=85.0,
            metrics={"eye_aspect_ratio": 0.34, "head_pose": {"yaw": 0.0, "pitch": 0.0}},
            challenge_passed=False,
            spoof=False,
            as_dict=lambda: {"challenge_passed": False},
        ),
        SimpleNamespace(
            valid=False,
            message="Complete the live challenge.",
            guidance="Hold steady",
            confidence=85.0,
            metrics={"eye_aspect_ratio": 0.34, "head_pose": {"yaw": 0.0, "pitch": 0.0}},
            challenge_passed=False,
            spoof=False,
            as_dict=lambda: {"challenge_passed": False},
        ),
        SimpleNamespace(
            valid=False,
            message="Complete the live challenge.",
            guidance="Hold steady",
            confidence=85.0,
            metrics={"eye_aspect_ratio": 0.29, "head_pose": {"yaw": 0.5, "pitch": 0.0}},
            challenge_passed=False,
            spoof=False,
            as_dict=lambda: {"challenge_passed": False},
        ),
    ])

    monkeypatch.setattr(
        identity_service.face_validation_service,
        "validate_capture",
        lambda *_args, **_kwargs: (np.zeros((10, 10, 3), dtype=np.uint8), next(frames), {}),
    )
    monkeypatch.setattr(
        identity_service.face_validation_service,
        "compare_face",
        lambda *_args, **_kwargs: {"available": True, "matched": True, "confidence": 92.0, "message": "Identity matched."},
    )

    with app.app_context():
        user = User.query.filter_by(username="student").first()
        user.set_face_encoding([0.0] * 128)
        db.session.commit()

        with app.test_request_context("/api/identity/verify", method="POST"):
            r1 = identity_service.verify_live_identity(user, "dummy", challenge="blink", finalize=False)
            r2 = identity_service.verify_live_identity(user, "dummy", challenge="blink", finalize=False)
            r3 = identity_service.verify_live_identity(user, "dummy", challenge="blink", finalize=False)
            assert r1["liveness_confirmed"] is False
            assert r2["liveness_confirmed"] is False
            assert r3["liveness_confirmed"] is True


def test_student_category_pages_and_data_analysis_schedule():
    from datetime import datetime, timezone
    from app.models import ExamTemplate

    app = make_app()
    client = app.test_client()
    with client:
        client.post("/login", data={"username": "student", "password": "student123", "role": "student"})
        for route in ("/student/dashboard", "/student/exams", "/student/reports", "/student/analytics", "/student/profile"):
            resp = client.get(route)
            assert resp.status_code == 200

        with app.app_context():
            templates = ExamTemplate.query.all()
            assert len(templates) >= 4
            sql_tpl = ExamTemplate.query.filter_by(title="SQL, Joins & Data Warehousing").first()
            assert sql_tpl is not None
            assert sql_tpl.scheduled_at is not None
            parsed = datetime.fromisoformat(sql_tpl.scheduled_at.replace("Z", "+00:00"))
            assert parsed > datetime.now(timezone.utc)
            sql_id = sql_tpl.id

        mark_exam_ready(client, app)
        start = client.post("/exam/start", json={"template_id": sql_id})
        assert start.status_code == 200
        with app.app_context():
            exam = db.session.get(Exam, start.json["exam_id"])
            assert exam is not None
            assert exam.template_id == sql_id
            assert exam.title == "SQL, Joins & Data Warehousing"


def test_instant_screenshot_and_prohibited_object_detection(monkeypatch):
    from app.models import Screenshot
    from app.services import proctor_service

    app = make_app()
    client = app.test_client()
    with client:
        client.post("/login", data={"username": "student", "password": "student123", "role": "student"})
        mark_exam_ready(client, app)
        client.post("/exam/start")
        with app.app_context():
            user = User.query.filter_by(username="student").first()
            exam = Exam.query.filter_by(user_id=user.id).order_by(Exam.id.desc()).first()
            exam_id = exam.id

        monkeypatch.setattr(
            proctor_service.proctor_engine.yolo_detector,
            "analyze",
            lambda _frame: {
                "available": True,
                "objects": [
                    {"label": "person", "confidence": 0.91, "box": [0, 0, 50, 50]},
                    {"label": "cell phone", "confidence": 0.42, "box": [10, 10, 30, 30]},
                ],
                "events": [
                    {
                        "event_type": "mobile_phone",
                        "severity": "high",
                        "confidence": 0.42,
                        "message": "Mobile phone detected.",
                        "metadata": {"label": "cell phone"},
                    }
                ],
                "message": "YOLOv8 active.",
            },
        )

        frame = np.zeros((120, 160, 3), dtype=np.uint8)
        ok, jpeg = cv2.imencode(".jpg", frame)
        assert ok
        image = "data:image/jpeg;base64," + base64.b64encode(jpeg.tobytes()).decode("ascii")

        resp = client.post(
            "/api/proctor/frame",
            json={"exam_id": exam_id, "image": image, "fullscreen": True, "visibility_state": "visible"},
        )
        assert resp.status_code == 200
        assert len(resp.json["prohibited_objects"]) == 1
        assert resp.json["prohibited_objects"][0]["label"] == "cell phone"
        assert resp.json["screenshot_path"] is not None
        event_types = {ev["event_type"] for ev in resp.json["logged_events"]}
        assert "mobile_phone" in event_types
        assert "no_face" in event_types

        with app.app_context():
            assert Screenshot.query.filter_by(exam_id=exam_id).count() >= 1


def test_admin_student_detail_dossier_route():
    app = make_app()
    client = app.test_client()
    with app.app_context():
        student = User.query.filter_by(username="student").first()
        student_id = student.id

    client.post("/login", data={"username": "admin", "password": "admin-secure-proctor-fallback-2026", "role": "admin"})
    students_page = client.get("/admin/students")
    assert students_page.status_code == 200
    assert f"/admin/students/{student_id}".encode() in students_page.data

    dossier = client.get(f"/admin/students/{student_id}")
    assert dossier.status_code == 200
    assert f"Student ID #{student_id}".encode() in dossier.data
    assert b"Captured Evidence Proofs" in dossier.data
    assert b"Full Activity Audit Trail" in dossier.data

