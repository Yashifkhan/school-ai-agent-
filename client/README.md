# School AI Assistant

React, Vite, and Tailwind CSS frontend for the FastAPI chat endpoint.

## Run locally

Start the backend from `server/`:

```bash
uvicorn app.main:app --reload
```

Then start the frontend from `client/`:

```bash
npm install
npm run dev
```

The Vite development server proxies `/api` and `/health` to
`http://127.0.0.1:8000`. Set `VITE_API_PROXY_TARGET` to use a different local
backend URL.

For deployments where the API is on a different origin, set
`VITE_API_BASE_URL` at build time. Otherwise, serve the frontend and API behind
the same origin or a reverse proxy. Do not put credentials in `VITE_*`
variables; they are embedded in client-side assets.

## Chat behavior

The client creates conversations through `POST /api/conversations` and keeps
each history as `{ conversation_id, conversation_history }`, where history
entries contain only `role` and `content`. It sends that state to
`POST /api/chat`, with the current user message last and the branch ID returned
by `POST /api/login`. The login accepts a branch email/mobile number and
password; its direct database comparison is temporary and does not issue a
server-side session/token. The branch ID is stored in `sessionStorage`, so
this is not an authorization boundary. Use only for local development until
proper authentication is implemented. The server logs each received chat
object at INFO level for local debugging. It validates empty input, reports
API errors, and supports retry. The sidebar's Branch profile modal shows the
branch details returned at login, excluding the password.
