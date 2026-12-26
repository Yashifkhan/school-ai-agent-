# EduPilot API

FastAPI exposes the existing LangGraph agent to the client. The graph classifies
each question, routes it to the relevant knowledge source(s), and generates a
final answer.

## Run locally

From the `server/` directory:

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env_example .env
```

Add the API keys for the sources you want to use to `.env`, then start the API:

```bash
uvicorn app.main:app --reload
```

Interactive API documentation is available at `http://127.0.0.1:8000/docs`.

## Deploy on Render

Use `server/` as the service root directory, with this build command:

```bash
pip install -r requirements.txt
```

Set the start command to bind to Render's assigned port:

```bash
uvicorn app.main:app --host 0.0.0.0 --port $PORT
```

The repository's `.python-version` selects Python 3.13. Configure API keys and
database credentials as Render environment variables; do not commit `.env`.
The deployed Vercel frontend and local Vite origins (`localhost:5173` and
`127.0.0.1:5173`) are always allowed. Set `CORS_ALLOWED_ORIGINS` to a
comma-separated list of any additional origins (scheme and hostname, without
trailing slashes) in Render.
For chat and student-data endpoints, set `IS_DB_CONNECT=true` and provide
`DB_HOST`, `DB_PORT`, `DB_NAME`, `DB_USER`, and `SUPABASE_PASSWORD`.

## Endpoints

- `GET /health` — reports API liveness and available provider/model choices.
- `POST /api/login` — checks a branch email/mobile number and password, then
  returns the branch's non-password profile fields.
- `POST /api/conversations` — creates a branch-scoped chat in the database.
- `GET /api/conversations?branch_id=<id>` — lists that branch's chats and
  their messages, newest activity first.
- `PATCH /api/conversations/{conversation_id}` — renames a branch chat (up to
  10 words).
- `DELETE /api/conversations/{conversation_id}?branch_id=<id>` — deletes a
  branch chat and its messages.
- `POST /api/chat` — runs a question through the agent.
- `WS /api/voice/live` — streams microphone audio to Gemini 3.8 Live and
  streams spoken responses back. This direct Live API path is retained for
  future use and is not used by the current client. Supply `conversation_id`,
  `branch_id`, and optional text-agent `provider` and `model` as query fields.
- `POST /api/voice` — transcribes an audio recording, sends the transcription
  with `GEMINI_TRANSCRIBE_MODEL` (default `gemini-3.5-transcribe`), routes it
  through the selected school agent, then generates spoken output with
  `GEMINI_TTS_MODEL` (default `gemini-3.8-flash-tts`). It saves the recognized
  question and returns the answer as audio without storing it as chat text.

The chat composer uses the turn-based `POST /api/voice` pipeline: the browser
records 16 kHz PCM, wraps it as WAV, and uploads it after the user selects
**Send question**. The modal shows listening, processing, and speaking states.
Microphone access requires HTTPS (or localhost).

The voice pipeline requires the server-side `GEMINI_API_KEY` in addition to a
configured text-agent provider. `POST /api/voice` accepts multipart form fields
`audio`, `conversation_id`, `branch_id`, and optional `provider` and `model`;
it may also accept a JSON-encoded `conversation_history`; it returns
`transcription`, `answer`, optional `usage`, and WAV `audio_base64`. Configure
the transcription and speech models with `GEMINI_TRANSCRIBE_MODEL` and
`GEMINI_TTS_MODEL`. The separate-model client path does not open a Gemini Live
WebSocket; the retained `WS /api/voice/live` endpoint has a 30-second handshake
timeout.

Uploaded audio is processed for the request and is not stored. Voice turns
save recognized user questions, keep prior answers in the active client-side
conversation context, and return answers as speech without saving them as chat
messages. Voice logs use the request trace ID and report elapsed time for audio
upload reading, speech-to-text, agent context/database work, the agent response,
text-to-speech, audio encoding, and the complete HTTP request. The browser
console reports recording/encoding, request/response parsing, audio decoding,
and playback durations using that same trace ID.

The `chats` and `messages` tables must exist in PostgreSQL using the supplied
schema. Creating a chat requires a `branch_id`; its database-generated numeric
ID is returned as `conversation_id` and used to scope all subsequent requests.
The server saves the user message before calling the agent and saves the
assistant response when available. It assigns increasing sequence numbers per
chat and sets the chat title to the first user query (truncated to 255
characters). Chat history survives server restarts.

`POST /api/conversations` request:

```json
{"branch_id": 2}
```

`POST /api/chat` still requires the current user message last in
`conversation_history`. The server loads prior messages from the database, so
the submitted history is not used as the persisted source of truth.
`provider` and `model` remain optional AI selection fields.

Example request:

```json
{
  "conversation_id": "42",
  "branch_id": 2,
  "conversation_history": [
    {"role": "user", "content": "I need help with student registration."},
    {"role": "assistant", "content": "I can help with that."},
    {"role": "user", "content": "How do I add a student?"}
  ],
  "provider": "gemini",
  "model": "gemini-3.5-flash-lite"
}
```

Example response:

```json
{
  "answer": "...",
  "usage": {
    "input_tokens": 420,
    "output_tokens": 80,
    "context_tokens": 500,
    "context_limit_tokens": 1048576
  }
}
```

`usage.context_tokens` is the peak input-plus-output context size reported by
the provider for an individual model call during this agent run.
`input_tokens` and `output_tokens` total the provider-reported usage across
the agent's model calls. The agent caps each model response at 2,048 output
tokens.

The health response includes `ai_provider`, `ai_model`, and `ai_configured`
for the default selection, along with a `providers` catalog. Providers without
server-side API keys are marked unconfigured. Chat requests may select a
provider and model from this catalog; the API validates the selection against
an allowlist. API keys are never sent to the client. The health endpoint
reports local configuration only; it does not test provider availability.

Queries must contain 1–2000 non-whitespace characters.

## AI model and request timing

The agent supports Google Gemini and Groq. Configure `GEMINI_API_KEY` and/or
`GROQ_API_KEY` on the server. `GEMINI_MODEL` and `GROQ_MODEL` set each
provider's default model; only the models in the health catalog are accepted.
Audio transcription and safety-classification models are listed for reference
but disabled for chat until their dedicated workflows are implemented.
Each model call uses a 20-second timeout and one retry. Backend logs report the
classifier, generation, and total graph durations. A single-source
general-knowledge answer is returned directly instead of being sent through a
second generation call. Chat, routing, database retrieval, and response logs
share the conversation ID; database exceptions include tracebacks, while
student records themselves are not written to logs.

## Single-school student database test

The agent gets branch details with `get_branch_by_id`, retrieves that
branch's classes with `get_all_classes_by_branch`, and filters roster queries
through `student_branch_mapping` using the request's `branch_id`. For
class-specific queries, it resolves the requested class within the active
branch, then uses `get_students_by_class` or `get_student_count_by_class`
through the `student_classes` mapping.
Configure `IS_DB_CONNECT=true` and a working PostgreSQL connection.
When enabled, API startup logs the connection attempt and success; a
connection failure is logged and prevents the API from starting.

The temporary `POST /api/login` endpoint checks the supplied email/mobile
number and password directly against the `branches` table. It does not hash
passwords or issue a server-side session/token, and the client-provided branch
ID is not an authorization boundary. Use only for local development; replace
it with proper password hashing and server-verified authentication before
deploying or using a shared database.
