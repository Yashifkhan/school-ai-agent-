# EduPilot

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
backend URL. Keep `VITE_API_BASE_URL` unset during local development so
requests use this proxy and appear in the local backend terminal. The
production frontend uses its configured API URL; its backend logs are available
in the Render service logs, not the local terminal.

Production builds use `VITE_API_BASE_URL` from `.env.production`; override it
at build time if the API has a different origin. Otherwise, serve the frontend
and API behind the same origin or a reverse proxy. Do not put credentials in
`VITE_*` variables; they are embedded in client-side assets.

## Chat behavior

The client loads a branch's saved chats from `GET /api/conversations` and
creates new chats through `POST /api/conversations`. It sends the current user
message last to `POST /api/chat`; prior history is restored from PostgreSQL.
The sidebar search filters loaded chats by title and message contents.
The composer shows cumulative provider-reported input/output tokens for the
selected model across chats in the current branch, compared with that model's
per-request context size. Context size applies independently to each request;
the cumulative comparison is not a shared provider quota or remaining-context
measure. Usage is stored in this browser's local storage; cumulative totals
begin tracking new requests with this feature and are retained when a chat is
deleted. Older per-chat readings cannot reconstruct past cumulative totals, and
usage does not sync across browsers.
The login accepts a branch email/mobile number and password; its direct
database comparison is temporary and does not issue a server-side
session/token. The branch ID is stored in `sessionStorage`, so this is not an
authorization boundary. Use only for local development until proper
authentication is implemented. The server validates empty input, reports API
errors, and supports retry. The sidebar's Branch profile modal shows the
branch details returned at login, excluding the password.

Selecting the microphone starts a turn-based voice session. The client records
each question and sends it to the server, where Gemini 3.5 Transcribe converts
it to text, the selected school-agent model prepares an answer, and Gemini 3.8
Flash TTS returns spoken audio. The answer is spoken rather than shown as chat
text; recognized questions are saved in the current chat. This pipeline uses
HTTP uploads rather than the Gemini Live WebSocket handshake.
