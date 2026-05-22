# Frontend

This repository currently uses a server-rendered Flask backend and also includes a Vercel-ready static frontend stub in `frontend/index.html`.

To deploy a separate frontend on Vercel, keep the backend running separately and update `frontend/index.html` with your backend host.

Possible approaches:
- Replace this placeholder with a React, Vue, or static frontend app in `frontend/`.
- Use `backend/` only as an API server and render the UI client-side from Vercel.
- Keep `frontend/templates/` as a reference for the current Flask-based UI design.
- Note: runtime static assets are still served from `backend/app/static` in the current setup.
