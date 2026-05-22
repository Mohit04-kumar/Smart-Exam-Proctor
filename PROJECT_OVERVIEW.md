# Project Overview & Interview Prep

## Project Summary

Smart Exam Proctoring Platform is a modular Flask application designed for secure remote exams.
It integrates user authentication, admin controls, student exam workflows, AI-based proctoring, and audit logging.

The repository was restructured into a clear backend/frontend separation:
- `backend/` contains the Flask app, API, services, templates, static assets, runtime scripts, tests, and data directories.
- `frontend/` is a placeholder for a future client-side frontend that can be hosted separately on Vercel or Render.

## Key Components

### Backend Architecture

- `backend/app.py` and `backend/app/__init__.py` implement the Flask app factory pattern.
- `backend/app/extensions.py` initializes shared Flask extensions:
  - SQLAlchemy, Flask-Login, JWT, Flask-Mail, CSRF, Bcrypt.
- Blueprints:
  - `auth` for login, registration, password reset, email verification, and theme selection.
  - `student` for student dashboard, profile, device check, exam start, live exam, report download.
  - `admin` for admin dashboard, student activation/suspension, exam template management, logs, snapshots, video feed.
  - `api` for REST endpoints used by the frontend or external clients.

### Data and Persistence

- Default database: SQLite at `backend/database/proctoring.db`.
- Optional MySQL support through `DATABASE_URL`.
- Runtime directories created automatically: `backend/database/`, `backend/logs/`, `backend/uploads/`.
- Main data models include:
  - `User` for students and admins
  - `ExamTemplate` for exam definitions
  - `ExamAttempt`/`Exam` records for active and completed exams
  - `ActivityLog`, `CheatingLog`, screenshot storage, and audit records

### AI Proctoring

AI modules live under `backend/app/ai_modules/`:
- `webcam.py` for camera stream processing
- `face_tracker.py` for face detection and recognition
- `eye_tracker.py` for gaze and eye movement analysis
- `proctoring_engine.py` for exam proctoring logic and risk scoring
- `yolo_detector.py` for object detection in exam frames

### APIs

Important REST endpoints from `backend/app/api/routes.py`:
- `POST /api/auth/token` - issues JWT access token for student/admin login
- `POST /api/proctor/frame` - submits camera frame data for real-time proctoring analysis
- `POST /api/exam/submit` - sends exam answers, records grade and cheating score
- `POST /api/activity` - logs client-side events and activity metadata
- `POST /api/proctor/calibrate` - processes gaze calibration images
- `POST /api/proctor/calibrate/save` - stores gaze calibration for a student
- `GET /api/dashboard/stats` - admin dashboard stats and recent logs

### User Flows

Student:
- Register, verify email, login, complete device check
- View active exam template and start exam
- Take live exam with proctoring support
- View reports and download CSV exports

Admin:
- Login to admin dashboard
- Manage students: suspend and reactivate
- Create, edit, activate, deactivate exam templates
- Review logs, screenshots, activity and proctor feed

## Setup & Run

### Local development

```powershell
cd C:\Users\HP\IMPACT TRAINNING\Project
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
copy .env.example .env
python app.py
```

Open `http://127.0.0.1:5000`.

### Alternative backend run

```powershell
python backend/app.py
```

### Testing

```powershell
python -m pytest -q
```

## Deployment Notes

- Root `app.py` supports running the backend from project root using the `backend/` package.
- Use `gunicorn "app:create_app()"` for production WSGI deployment.
- A `Dockerfile` is included for container deployment.
- `render.yaml` is provided for Render.com deployment.
- For separate frontend hosting on Vercel or Render, keep `backend/` as the API server and move UI code to `frontend/`.

## Interview Preparation

### Architecture talking points

- Explain the Flask app factory pattern and why it improves testing and configuration.
- Describe how Blueprints separate routes by feature area.
- Clarify why a backend/frontend split is useful for modern deployment.
- Highlight the use of `backend/app/__init__.py` to register extensions, blueprint routes, error handlers, and runtime directories.

### Security and reliability

- CSRF protection via Flask-WTF and explicit API exemptions for token generation.
- Role-based access control using `admin_required` and `student_required` decorators.
- Login session protection with Flask-Login and JWT for API authentication.
- Email verification and password reset flows with secure tokens.
- File upload validation for profile images and exam assets.

### Data and persistence

- Mention default SQLite and optional MySQL support through `DATABASE_URL`.
- Note the schema migration and legacy-safe upgrade logic in `backend/app/services/schema_service.py`.
- Point out activity and audit logging for exam events and proctoring actions.

### AI and proctoring

- Camera data is processed in real time by AI modules in `backend/app/ai_modules/`.
- Proctoring uses face detection, identity matching, gaze calibration, and YOLO object detection.
- The API records frame-level analysis and combines it into a cheating/risk score.

### Improvements to mention

- Separate frontend SPA under `frontend/` for Vercel deployment.
- Convert templated UI into React/Vue and use backend API endpoints only.
- Add cloud storage for uploads/screenshots and managed DB for scaling.
- Add a proper CI/CD pipeline and containerization for production.
- Harden security with HTTPS, secure cookie flags, and rate limiting.

## What to say in an interview

- "This project is a Flask-based proctoring platform with admin and student roles, built around secure exam delivery and AI monitoring."
- "I restructured the repo into `backend/` for server code and `frontend/` as a placeholder for future client-side deployment."
- "The app supports both server-rendered HTML and a REST API for token-based clients."
- "The proctoring system integrates computer vision modules for face tracking, gaze calibration, and object detection."
- "I would deploy the backend on Render/Gunicorn and host the frontend on Vercel as a static or React app."

## Current repository status

- Backend is fully implemented in `backend/`.
- Frontend is currently server-rendered from Flask templates in `frontend/templates/`, while backend static assets remain under `backend/app/static/`.
- Root-level wrappers and configs allow the repository to run from the top-level folder.
- `frontend/` is ready to receive a separate client-side application if desired.
