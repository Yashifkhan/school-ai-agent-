# School SaaS AI Agent API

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

## Endpoints

- `GET /health` — reports API liveness and available provider/model choices.
- `POST /api/conversations` — creates an in-memory conversation UUID.
- `POST /api/chat` — runs a question through the agent.

Each chat request includes the `conversation_id` returned when a conversation
is created. LangGraph uses this ID as its `thread_id`, with an in-memory
checkpointer; conversation state is not stored in a database and is cleared
when the server process restarts.

`POST /api/chat` uses `conversation_id` and `conversation_history` as its
conversation state. Put the current user message last; the API derives the
query from that message. After receiving the answer, append it as an assistant
message before sending the next turn. `provider` and `model` remain optional
AI selection fields.

Example request:

```json
{
  "conversation_id": "f1a8b86c-f129-4f3e-b9e0-625f1157e94f",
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
  "answer": "..."
}
```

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

The agent calls `student_service.get_all_students` directly and reads every
row from the connected `students` table without tenant or branch context.
Configure `IS_DB_CONNECT=true` and a working PostgreSQL connection. The SQL
`Student` model has no tenant or branch columns, so use only a database
dedicated to one test school. Other school-data operations are not connected in
this single-table test setup. Add tenant/branch authorization before using a
shared or production database.
