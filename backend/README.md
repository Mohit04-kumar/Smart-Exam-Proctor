# Backend

This directory contains the Flask backend for the Smart Exam Proctoring Platform.

Run from repository root:

```powershell
python app.py
```

Or run directly from backend:

```powershell
python backend/app.py
```

Use `backend/requirements.txt` to install dependencies and `backend/tests/` for tests.

Note: server-rendered template files have been moved to `frontend/templates/`.

## Deployment

- `Procfile` and `runtime.txt` are configured for Heroku-style deployment.
- `Dockerfile` is provided to build a container:

```bash
docker build -t smart-exam-proctor .
docker run -p 5000:5000 smart-exam-proctor
```

- `render.yaml` is included for Render.com deployment.
- Create `.env` at the repository root or in `backend/` before deploying.
