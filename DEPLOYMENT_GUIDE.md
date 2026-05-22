# Deployment Guide

This deployment guide covers the current Smart Exam Proctoring Platform repository structure and how to deploy the backend.
The project is currently organized as:

- `backend/`: Flask backend, API, templates, runtime directories, tests, and support scripts.
- `frontend/`: placeholder for a separate future front-end app.
- root `app.py`: wrapper to run the backend from the repository root.
- root `.env.example`: environment variable template.
- `Dockerfile`, `.dockerignore`, `Procfile`, `render.yaml`, and `runtime.txt`: deployment support files.

---

## 1. Prepare environment variables

Create a `.env` file in the project root with the following values:

```env
SECRET_KEY=change-this-secret-key
JWT_SECRET_KEY=change-this-jwt-secret
DATABASE_URL=sqlite:///backend/database/proctoring.db
SESSION_COOKIE_SECURE=false

# Optional SMTP. If omitted, verification/reset links are written to logs/app.log.
MAIL_SERVER=
MAIL_PORT=587
MAIL_USE_TLS=true
MAIL_USE_SSL=false
MAIL_USERNAME=
MAIL_PASSWORD=
MAIL_DEFAULT_SENDER=no-reply@smartproctor.local

UPLOAD_FOLDER=backend/uploads
PROFILE_UPLOAD_FOLDER=backend/app/static/uploads/profiles
SCREENSHOT_FOLDER=backend/app/static/screenshots
MODEL_FOLDER=backend/models
```

The backend configuration will load `.env` from the repository root first, then fall back to `backend/.env`.

> In production, set `SESSION_COOKIE_SECURE=true` and use HTTPS.

---

## 2. Run locally

Install dependencies and start the app using the root wrapper:

```powershell
cd "C:\Users\HP\IMPACT TRAINNING\Project"
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python app.py
```

Open the app at:

```
http://127.0.0.1:5000
```

You can also run the backend directly from `backend/`:

```powershell
python backend/app.py
```

---

## 3. Docker deployment

Use the provided `Dockerfile` to build and run a container:

```bash
docker build -t smart-exam-proctor .
docker run -p 5000:5000 --env-file .env smart-exam-proctor
```

The container starts the backend with Gunicorn.

### Example Docker build and run

```bash
docker build -t smart-exam-proctor .
docker run -p 5000:5000 --env-file .env smart-exam-proctor
```

---

## 4. Vercel frontend deployment

This repository includes a Vercel static frontend stub in `frontend/index.html` and `vercel.json`.

Steps:

1. Deploy the `frontend/` directory to Vercel as a static site.
2. Update `frontend/index.html` with your backend URL.
3. Add environment variables in Vercel if you use a build process.

Important:

- The Vercel frontend is a static site only.
- The Flask backend should be hosted separately (for example on Render or Heroku).
- Use your backend host to power login and API flows.
- Vercel will ignore `backend/`, `requirements.txt`, `runtime.txt`, and other backend files via `.vercelignore`.

---

## 5. Backend Render deployment

Use `render.yaml` to deploy the Flask backend to Render.

### Prepare the repository

- Keep the repository root as the deployment source.
- The root `app.py` file is the entrypoint and loads the backend package from `backend/`.
- `requirements.txt` at the root points to `backend/requirements.txt`.
- `render.yaml` is already configured to install dependencies and start the app.

### Configure Render service

1. Create a new Web Service on Render.
2. Connect the repository.
3. Choose the `Python` environment.
4. Render will use the settings in `render.yaml`:
   - `buildCommand: pip install -r requirements.txt`
   - `startCommand: gunicorn "app:create_app()" --bind 0.0.0.0:$PORT`

### Set environment variables

In Render, add the same keys as your `.env` file.
Recommended minimum variables:

- `SECRET_KEY`
- `JWT_SECRET_KEY`
- `DATABASE_URL`
- `SESSION_COOKIE_SECURE` (set to `true` in production)
- `UPLOAD_FOLDER` (for example `backend/uploads`)
- `PROFILE_UPLOAD_FOLDER` (for example `backend/app/static/uploads/profiles`)
- `SCREENSHOT_FOLDER` (for example `backend/app/static/screenshots`)
- `MODEL_FOLDER` (for example `backend/models`)
- `MAIL_SERVER`, `MAIL_PORT`, `MAIL_USE_TLS`, `MAIL_USE_SSL`, `MAIL_USERNAME`, `MAIL_PASSWORD`, `MAIL_DEFAULT_SENDER` if email is required

### Rendering notes

- Render uses its own filesystem, but the app will create `backend/uploads`, `backend/logs`, and `backend/database` directories automatically if they do not exist.
- For long-term storage, use external services for uploads and screenshots instead of Render’s ephemeral filesystem.
- If using a managed database, set `DATABASE_URL` to that external database.

### Verify deployment

- Open the Render service URL.
- Confirm the login page loads.
- Check `backend/logs/app.log` for startup errors.
- Test the API endpoints such as `/api/auth/token` and `/api/dashboard/stats`.

---

## 6. Heroku-style deployment

The repo includes `Procfile` and `runtime.txt` for Heroku-like platforms.

Deploy with:

```bash
heroku create
heroku config:set SECRET_KEY="..." JWT_SECRET_KEY="..." DATABASE_URL="sqlite:///backend/database/proctoring.db"
git push heroku main
```

---

## 5. Heroku-style deployment

The repo includes `Procfile` and `runtime.txt` for Heroku-like platforms.

Deploy with:

```bash
heroku create
heroku config:set SECRET_KEY="..." JWT_SECRET_KEY="..." DATABASE_URL="sqlite:///backend/database/proctoring.db"
git push heroku main
```

Note: Heroku's ephemeral filesystem means local database files will not persist across dyno restarts. Use a managed database for production.

---

## 6. Important deployment notes

- `backend/models/yolov8n.pt` must be available for YOLO object detection.
- The backend uses `Flask-JWT-Extended`, `Flask-Login`, and `Flask-Mail`.
- For production, set `DEBUG=false` by using `Config.PRODUCTION` or `ENV=production`.
- The backend loads server-rendered Flask templates from `frontend/templates/` in the current project layout.
- If hosting a separate frontend on Vercel, move client-side UI code into `frontend/` and call the backend API endpoints.

---

## 7. Backend startup entrypoint

From the repository root, the app starts using `app.py`:

```bash
python app.py
```

This wrapper adds `backend/` to the Python path so `from app import create_app` loads the backend package correctly.

---

## 8. What to do after deployment

- Verify the login and admin/student flows.
- Confirm proctoring and webcam APIs are reachable.
- Check `backend/logs/app.log` for any runtime errors.
- Ensure database directory permissions are writable by the app.
