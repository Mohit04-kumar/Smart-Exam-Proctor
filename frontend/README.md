# Frontend

This repository currently uses a server-rendered Flask frontend under `backend/app/`. 

To host a separate frontend on Vercel or Render, move or rewrite the UI into `frontend/` and consume the backend API from `backend/`.

Possible approaches:
- Build a React, Vue, or static site in `frontend/`.
- Use `backend/` only as an API server and render the UI client-side.
- Keep `backend/app/templates/` as a reference for UI design while separating the frontend code.
