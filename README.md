# Smart Exam Proctoring Platform

An upgraded production-style AI exam proctoring platform built with Flask 3, OpenCV, MediaPipe, YOLOv8, face recognition, SQLAlchemy, JWT APIs, secure sessions, Bootstrap 5, and a premium responsive dashboard UI.

## What Is Included

- Modular Flask app factory with Blueprints for auth, student, admin, and REST APIs
- SQLite by default with MySQL support through `DATABASE_URL`
- SQLAlchemy models for users, exam templates, attempts, proctoring logs, screenshots, and audit logs
- Legacy-safe schema migration for the existing `database/proctoring.db`
- Student login, registration, profile image upload, email verification, forgot password, device check, exam history, live exam, and reports
- Admin dashboard, student suspension/activation, exam template management, logs, snapshots, audit trail, analytics charts, and report exports
- AI proctoring for face detection, identity reference learning, multiple-person detection, head pose, eye tracking, mouth movement, YOLO object detection, fullscreen/tab switching, audio noise, screenshots, and risk scoring
- CSRF-protected web forms and browser APIs, JWT token endpoint, secure password hashing, role guards, upload validation, and activity logs

## Project Structure

```text
project/
├── backend/
│   ├── app/
│   │   ├── admin/
│   │   ├── ai_modules/
│   │   ├── api/
│   │   ├── auth/
│   │   ├── models/
│   │   ├── services/
│   │   ├── static/
│   │   │   ├── css/
│   │   │   ├── js/
│   │   │   ├── screenshots/
│   │   │   └── uploads/
│   │   ├── student/
│   │   └── utils/
│   ├── database/
│   ├── logs/
│   ├── scripts/
│   ├── tests/
│   ├── uploads/
│   ├── app.py
│   ├── config.py
│   ├── requirements.txt
│   └── README.md
├── frontend/
│   ├── templates/
│   └── README.md
├── .gitignore
├── .venv/
└── README.md
```

## Setup

```powershell
python -m venv .venv
.\.venv\Scripts\activate
pip install -r requirements.txt
copy .env.example .env
python app.py
```

Open:

```text
http://127.0.0.1:5000
```

Demo accounts:

| Role | Username | Password |
| --- | --- | --- |
| Admin | `admin` | `admin123` |
| Student | `student` | `student123` |

## Configuration

Use `.env` for secrets and deployment values:

```env
SECRET_KEY=change-this-secret-key
JWT_SECRET_KEY=change-this-jwt-secret
DATABASE_URL=sqlite:///database/proctoring.db
MAIL_SERVER=
MAIL_USERNAME=
MAIL_PASSWORD=
```

For root-based deployment, create `.env` in the project root or in `backend/`.
The backend configuration will load a root `.env` first, then fall back to `backend/.env`.

If SMTP is not configured, forgot-password and email-verification links are written to `logs/app.log`.

For MySQL:

```env
DATABASE_URL=mysql+pymysql://user:password@localhost/smart_proctor
```

## Migration

Existing SQLite data is preserved. On startup, the app adds missing professional-upgrade columns to legacy tables and creates new tables such as `exam_templates`.

You can also run migration explicitly:

```powershell
.\.venv\Scripts\python.exe scripts\migrate_legacy.py
```

## Verification

```powershell
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m compileall app tests app.py config.py
```

Current smoke coverage verifies student login, admin dashboard access, exam lifecycle submission, and proctor frame analysis using a synthetic webcam frame.

## Production Notes

- Replace `SECRET_KEY` and `JWT_SECRET_KEY`.
- Use HTTPS for reliable webcam, microphone, and fullscreen permissions outside localhost.
- Configure SMTP for real password reset and verification emails.
- Use MySQL or managed database storage for multi-user deployment.
- Store screenshots/uploads in private object storage for regulated environments.
- Review consent, retention, and privacy rules before recording candidates.
- Run behind Gunicorn or a WSGI platform:

```bash
gunicorn "app:create_app()"
```
- A `Dockerfile` is included for container deployments.- `vercel.json` is included for a Vercel static frontend stub.- `render.yaml` is included for Render.com deployment.

## Project Overview Document

See `PROJECT_OVERVIEW.md` for a full project summary, architecture notes, AI feature details, and interview preparation guidance.

## Deployment Guide

See `DEPLOYMENT_GUIDE.md` for step-by-step local, Docker, Render, and Heroku-style deployment instructions.
