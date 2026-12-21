import asyncio
import base64
import json
import logging
import time
import uuid
from contextlib import asynccontextmanager
from datetime import datetime
from typing import Literal

from dotenv import load_dotenv
from fastapi import (
    Depends,
    FastAPI,
    File,
    Form,
    HTTPException,
    Query,
    Request,
    UploadFile,
    WebSocket,
    WebSocketDisconnect,
)
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy.orm import Session

from google import genai
from google.genai import types
from langgraph.types import Overwrite

load_dotenv()

from app.core.config import settings
from app.services.ai_models import (
    AIProviderNotConfigured,
    InvalidAISelection,
    LIVE_VOICE_MODEL_ID,
    get_model_catalog,
    get_model_context_window_tokens,
    resolve_ai_selection,
)
from app.services.token_usage import TokenUsageCollector
from app.database.connection import (
    connect_database,
    close_database
)
from app.database.dependencies import get_db
from app.routes.student import router as student_router
from app.services.db_function import authenticate_branch
from app.models.chat import Chat, Message
from app.services.chat_service import (
    create_chat,
    delete_chat,
    get_chat_with_messages,
    list_chats_with_messages,
    rename_chat,
    save_assistant_message,
    save_user_message,
)
from app.services.voice_service import (
    _gemini_api_key,
    generate_speech,
    transcribe_audio,
)

logging.basicConfig(level=logging.INFO)

logger = logging.getLogger(__name__)
logger.setLevel(logging.INFO)

MAX_AGENT_HISTORY_MESSAGES = 6


@asynccontextmanager
async def lifespan(app: FastAPI):
    connect_database()
    logger.info(
        "API startup complete; voice_endpoint_registered=%s",
        any(getattr(route, "path", None) == "/api/voice" for route in app.routes),
    )
    try:
        yield
    finally:
        close_database()


app = FastAPI(
    title="EduPilot - School Management AI Agent",
    lifespan=lifespan
)
cors_origins = [
    "https://edupilot-agent.vercel.app",
    "http://localhost:5173",
    "http://127.0.0.1:5173",
]
cors_origins.extend(
    origin.strip()
    for origin in settings.CORS_ALLOWED_ORIGINS.split(",")
    if origin.strip()
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=cors_origins,
    allow_credentials=False,
    allow_methods=["GET", "POST", "PATCH", "DELETE"],
    allow_headers=["Content-Type"],
    expose_headers=["X-Request-ID"],
)
app.include_router(student_router)


@app.middleware("http")
async def trace_voice_http_request(request: Request, call_next):
    if request.url.path != "/api/voice":
        return await call_next(request)

    request_id = uuid.uuid4().hex[:8]
    request.state.request_id = request_id
    started_at = time.perf_counter()
    logger.info(
        "Voice HTTP [%s]: incoming %s %s; content_type=%s content_length=%s",
        request_id,
        request.method,
        request.url.path,
        request.headers.get("content-type", "missing"),
        request.headers.get("content-length", "unknown"),
    )
    try:
        response = await call_next(request)
    except Exception:
        logger.exception(
            "Voice HTTP [%s]: unhandled exception while processing request.",
            request_id,
        )
        raise

    response.headers["X-Request-ID"] = request_id
    logger.info(
        "Voice HTTP [%s]: response sent; status=%d elapsed=%.3fs",
        request_id,
        response.status_code,
        time.perf_counter() - started_at,
    )
    return response


class ConversationMessage(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(min_length=1)


class ChatRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    conversation_id: int = Field(gt=0)
    conversation_history: list[ConversationMessage] = Field(default_factory=list)
    branch_id: int = Field(gt=0)
    provider: Literal["gemini", "groq"] | None = None
    model: str | None = Field(default=None, min_length=1, max_length=100)


class ModelUsageResponse(BaseModel):
    input_tokens: int
    output_tokens: int
    context_tokens: int
    context_limit_tokens: int


class ChatResponse(BaseModel):
    answer: str
    usage: ModelUsageResponse | None = None


class VoiceChatResponse(BaseModel):
    trace_id: str
    transcription: str
    answer: str
    audio_base64: str | None
    audio_mime_type: str = "audio/wav"
    speech_error: str | None = None
    usage: ModelUsageResponse | None = None


class ConversationResponse(BaseModel):
    conversation_id: str
    title: str | None
    created_at: datetime
    updated_at: datetime
    messages: list[ConversationMessage]


class CreateConversationRequest(BaseModel):
    branch_id: int = Field(gt=0)


class RenameConversationRequest(BaseModel):
    branch_id: int = Field(gt=0)
    title: str = Field(min_length=1, max_length=255)

    @field_validator("title")
    @classmethod
    def validate_title(cls, value: str) -> str:
        title = value.strip()
        if not title:
            raise ValueError("The title cannot be blank.")
        if len(title.split()) > 10:
            raise ValueError("The title must be 10 words or fewer.")
        return title


class ConversationTitleResponse(BaseModel):
    conversation_id: str
    title: str


class DeleteConversationResponse(BaseModel):
    deleted: bool


class ConversationListResponse(BaseModel):
    conversations: list[ConversationResponse]


class BranchLoginRequest(BaseModel):
    identifier: str = Field(min_length=1, max_length=255)
    password: str = Field(min_length=1, max_length=255)


class BranchLoginResponse(BaseModel):
    branch_id: int
    branch_name: str
    location: str | None
    outlet_id: int | None
    email: str | None
    mobile_number: str | None
    status: int
    created_at: datetime
    updated_at: datetime


async def run_agent(
    query: str,
    conversation_id: str,
    provider: str,
    model: str,
    conversation_history: list[dict[str, str]],
    branch_id: int,
) -> tuple[str, dict[str, int] | None]:
    from app.agent.graph import agent_graph

    usage_collector = TokenUsageCollector()
    logger.info(
        "Agent trace [%s]: starting; history_messages=%d context_messages=%d",
        conversation_id,
        len(conversation_history),
        min(len(conversation_history), MAX_AGENT_HISTORY_MESSAGES),
    )
    started_at = time.perf_counter()
    recent_history = conversation_history[-MAX_AGENT_HISTORY_MESSAGES:]

    async def invoke_graph(selected_provider: str, selected_model: str):
        return await agent_graph.ainvoke({
            "query": query,
            "source_results": Overwrite([]),
            "conversation_history": recent_history,
            "provider": selected_provider,
            "model": selected_model,
            "conversation_id": conversation_id,
            "branch_id": branch_id,
        }, config={
            "configurable": {"thread_id": str(conversation_id)},
            "callbacks": [usage_collector],
        })

    try:
        result = await invoke_graph(provider, model)
    except Exception as primary_error:
        if provider == "gemini":
            try:
                fallback_provider, fallback_model = resolve_ai_selection(
                    "groq",
                    None,
                )
                logger.warning(
                    "Agent trace [%s]: Gemini failed; retrying once with Groq "
                    "provider=%s model=%s",
                    conversation_id,
                    fallback_provider,
                    fallback_model,
                )
                result = await invoke_graph(
                    fallback_provider,
                    fallback_model,
                )
            except AIProviderNotConfigured:
                raise primary_error
            except Exception:
                raise primary_error
        else:
            raise
    finally:
        logger.info(
            "Agent trace [%s]: graph finished in %.2fs",
            conversation_id,
            time.perf_counter() - started_at,
        )

    classification = result.get("classification")
    logger.info(
        "Agent trace [%s]: completed; intent=%s, sources=%s",
        conversation_id,
        getattr(classification, "intent", None),
        [
            {
                "source": item.get("source"),
                "status": item.get("status"),
                "record_count": len(item.get("data", []))
                if isinstance(item.get("data"), list)
                else None,
            }
            for item in result.get("source_results", [])
        ],
    )
    answer = result.get("final_answer")

    if not isinstance(answer, str) or not answer.strip():
        raise RuntimeError("The agent returned no final answer.")

    return answer, usage_collector.summary()


@app.get("/health", tags=["health"])
async def health() -> dict:
    catalog = get_model_catalog()
    selected_provider = next(
        item
        for item in catalog["providers"]
        if item["id"] == catalog["default_provider"]
    )

    return {
        "status": "ok",
        "ai_provider": selected_provider["name"],
        "ai_model": catalog["default_model"],
        "ai_configured": selected_provider["configured"],
        **catalog,
    }


@app.post(
    "/api/login",
    response_model=BranchLoginResponse,
    tags=["authentication"],
)
async def login_branch(
    request: BranchLoginRequest,
    db: Session = Depends(get_db),
) -> BranchLoginResponse:
    branch = authenticate_branch(
        db,
        identifier=request.identifier,
        password=request.password,
    )
    if branch is None:
        raise HTTPException(
            status_code=401,
            detail="Invalid branch email/mobile number or password.",
        )

    return BranchLoginResponse(
        branch_id=branch.id,
        branch_name=branch.branch_name,
        location=branch.location,
        outlet_id=branch.outlet_id,
        email=branch.email,
        mobile_number=branch.mobile_number,
        status=branch.status,
        created_at=branch.created_at,
        updated_at=branch.updated_at,
    )


@app.post(
    "/api/conversations",
    response_model=ConversationResponse,
    tags=["chat"],
)
async def create_conversation(
    request: CreateConversationRequest,
    db: Session = Depends(get_db),
) -> ConversationResponse:
    chat_record = create_chat(db, request.branch_id)
    if chat_record is None:
        raise HTTPException(status_code=404, detail="Branch not found.")

    logger.info("Created chat [%s] for branch [%s].", chat_record.id, request.branch_id)
    return ConversationResponse(
        conversation_id=str(chat_record.id),
        title=chat_record.title,
        created_at=chat_record.created_at,
        updated_at=chat_record.updated_at,
        messages=[],
    )


def serialize_conversation(
    chat_record: Chat,
    messages: list[Message],
) -> ConversationResponse:
    return ConversationResponse(
        conversation_id=str(chat_record.id),
        title=chat_record.title,
        created_at=chat_record.created_at,
        updated_at=chat_record.updated_at,
        messages=[
            ConversationMessage(role=message.role, content=message.content)
            for message in messages
            if message.role in ("user", "assistant")
        ],
    )


@app.get(
    "/api/conversations",
    response_model=ConversationListResponse,
    tags=["chat"],
)
async def get_conversations(
    branch_id: int = Query(..., gt=0),
    db: Session = Depends(get_db),
) -> ConversationListResponse:
    conversations = list_chats_with_messages(db, branch_id)
    return ConversationListResponse(
        conversations=[
            serialize_conversation(chat_record, messages)
            for chat_record, messages in conversations
        ],
    )


@app.patch(
    "/api/conversations/{conversation_id}",
    response_model=ConversationTitleResponse,
    tags=["chat"],
)
async def update_conversation_title(
    conversation_id: int,
    request: RenameConversationRequest,
    db: Session = Depends(get_db),
) -> ConversationTitleResponse:
    if conversation_id <= 0:
        raise HTTPException(status_code=422, detail="Invalid conversation ID.")

    chat_record = rename_chat(
        db,
        chat_id=conversation_id,
        branch_id=request.branch_id,
        title=request.title,
    )
    if chat_record is None:
        raise HTTPException(status_code=404, detail="Conversation not found.")
    return ConversationTitleResponse(
        conversation_id=str(chat_record.id),
        title=chat_record.title or "",
    )


@app.delete(
    "/api/conversations/{conversation_id}",
    response_model=DeleteConversationResponse,
    tags=["chat"],
)
async def remove_conversation(
    conversation_id: int,
    branch_id: int = Query(..., gt=0),
    db: Session = Depends(get_db),
) -> DeleteConversationResponse:
    if conversation_id <= 0:
        raise HTTPException(status_code=422, detail="Invalid conversation ID.")
    if not delete_chat(db, conversation_id, branch_id):
        raise HTTPException(status_code=404, detail="Conversation not found.")
    return DeleteConversationResponse(deleted=True)


@app.post("/api/chat", response_model=ChatResponse, tags=["chat"])
async def chat(
    request: ChatRequest,
    db: Session = Depends(get_db),
) -> ChatResponse:
    logger.info(
        "Chat trace [%s]: request received; messages=%d",
        request.conversation_id,
        len(request.conversation_history),
    )
    if not request.conversation_history:
        raise HTTPException(
            status_code=422,
            detail="conversation_history must include the current user message.",
        )

    current_message = request.conversation_history[-1]
    if current_message.role != "user":
        raise HTTPException(
            status_code=422,
            detail="The last conversation_history message must be from the user.",
        )

    query = current_message.content.strip()
    if not query or len(query) > 2000:
        raise HTTPException(
            status_code=422,
            detail="The current user message must contain 1-2000 characters.",
        )

    logger.info(
        "Chat trace [%s]: current message validated; chars=%d",
        request.conversation_id,
        len(query),
    )

    chat_with_messages = get_chat_with_messages(
        db,
        chat_id=request.conversation_id,
        branch_id=request.branch_id,
    )
    if chat_with_messages is None:
        raise HTTPException(status_code=404, detail="Conversation not found.")
    chat_record, saved_messages = chat_with_messages
    saved_history = [
        {"role": message.role, "content": message.content}
        for message in saved_messages
        if message.role in ("user", "assistant")
    ]
    current_history = [
        message.model_dump()
        for message in request.conversation_history
    ]
    is_retry_of_pending_message = (
        bool(saved_messages)
        and saved_messages[-1].role == "user"
        and saved_messages[-1].content == query
        and len(current_history) == len(saved_history)
        and current_history == saved_history
    )
    if is_retry_of_pending_message:
        conversation_history = saved_history[:-1]
    else:
        conversation_history = saved_history

    try:
        provider, model = resolve_ai_selection(
            request.provider,
            request.model,
        )
        logger.info(
            "Chat trace [%s]: selected provider=%s model=%s",
            request.conversation_id,
            provider,
            model,
        )
    except InvalidAISelection as error:
        raise HTTPException(status_code=422, detail=str(error)) from error
    except AIProviderNotConfigured as error:
        raise HTTPException(status_code=503, detail=str(error)) from error

    if not is_retry_of_pending_message:
        try:
            save_user_message(db, chat_record.id, query)
        except Exception as error:
            logger.exception(
                "Chat trace [%s]: failed to save the user message.",
                request.conversation_id,
            )
            raise HTTPException(
                status_code=503,
                detail="The user message could not be saved.",
            ) from error

    try:
        answer, usage = await run_agent(
            query,
            str(request.conversation_id),
            provider,
            model,
            conversation_history,
            request.branch_id,
        )
    except Exception as error:
        logger.exception(
            "Chat trace [%s]: agent request failed.",
            request.conversation_id,
        )
        raise HTTPException(
            status_code=503,
            detail="The AI agent is temporarily unavailable.",
        ) from error

    try:
        save_assistant_message(db, chat_record.id, answer)
    except Exception as error:
        logger.exception(
            "Chat trace [%s]: failed to save the conversation exchange.",
            request.conversation_id,
        )
        raise HTTPException(
            status_code=503,
            detail="The conversation could not be saved.",
        ) from error

    logger.info(
        "Chat trace [%s]: response ready; chars=%d",
        request.conversation_id,
        len(answer),
    )
    if usage is None:
        usage_response = None
    else:
        usage_response = ModelUsageResponse(
            **usage,
            context_limit_tokens=get_model_context_window_tokens(provider, model),
        )
    return ChatResponse(answer=answer, usage=usage_response)


MAX_VOICE_UPLOAD_BYTES = 20 * 1024 * 1024
SUPPORTED_VOICE_MIME_TYPES = {
    "audio/wav",
    "audio/x-wav",
    "audio/mpeg",
    "audio/mp4",
    "audio/ogg",
    "audio/webm",
    "audio/flac",
}


@app.post("/api/voice", response_model=VoiceChatResponse, tags=["chat"])
async def voice_chat(
    request: Request,
    audio: UploadFile = File(...),
    conversation_id: int = Form(..., gt=0),
    branch_id: int = Form(..., gt=0),
    provider: Literal["gemini", "groq"] | None = Form(None),
    model: str | None = Form(default=None, min_length=1, max_length=100),
    conversation_history: str = Form(default="[]", max_length=200_000),
    db: Session = Depends(get_db),
) -> VoiceChatResponse:
    trace_id = f"{conversation_id}/{request.state.request_id}"
    request_started_at = time.perf_counter()
    mime_type = (audio.content_type or "").split(";", maxsplit=1)[0].strip().lower()
    logger.info(
        "Voice trace [%s]: request received; content_type=%s",
        trace_id,
        mime_type or "missing",
    )
    if mime_type not in SUPPORTED_VOICE_MIME_TYPES:
        await audio.close()
        logger.warning(
            "Voice trace [%s]: request rejected; unsupported content_type=%s",
            trace_id,
            mime_type or "missing",
        )
        raise HTTPException(
            status_code=415,
            detail="Unsupported audio format. Use WebM, WAV, MP4, OGG, MP3, or FLAC.",
        )

    audio_read_started_at = time.perf_counter()
    try:
        audio_bytes = await audio.read(MAX_VOICE_UPLOAD_BYTES + 1)
    finally:
        await audio.close()
    logger.info(
        "Voice trace [%s]: audio read completed; bytes=%d elapsed=%.3fs",
        trace_id,
        len(audio_bytes),
        time.perf_counter() - audio_read_started_at,
    )

    if not audio_bytes:
        logger.warning("Voice trace [%s]: request rejected; empty audio.", trace_id)
        raise HTTPException(status_code=400, detail="The audio recording is empty.")
    if len(audio_bytes) > MAX_VOICE_UPLOAD_BYTES:
        logger.warning(
            "Voice trace [%s]: request rejected; audio_bytes=%d exceeds limit=%d",
            trace_id,
            len(audio_bytes),
            MAX_VOICE_UPLOAD_BYTES,
        )
        raise HTTPException(
            status_code=413,
            detail="The audio recording exceeds the 20 MB limit.",
        )

    if mime_type == "audio/x-wav":
        mime_type = "audio/wav"

    logger.info(
        "Voice trace [%s]: audio received; bytes=%d mime=%s",
        trace_id,
        len(audio_bytes),
        mime_type,
    )
    transcription_started_at = time.perf_counter()
    try:
        transcription = await asyncio.to_thread(
            transcribe_audio,
            audio_bytes,
            mime_type,
            trace_id,
        )
    except Exception as error:
        logger.exception(
            "Voice trace [%s]: Gemini STT request failed; elapsed=%.3fs",
            trace_id,
            time.perf_counter() - transcription_started_at,
        )
        raise HTTPException(
            status_code=503,
            detail="Speech recognition is temporarily unavailable.",
        ) from error
    logger.info(
        "Voice trace [%s]: speech-to-text completed; transcript_chars=%d "
        "elapsed=%.3fs",
        trace_id,
        len(transcription),
        time.perf_counter() - transcription_started_at,
    )

    if not transcription.strip():
        logger.warning(
            "Voice trace [%s]: no intelligible speech returned by Gemini STT.",
            trace_id,
        )
        raise HTTPException(
            status_code=422,
            detail="No intelligible speech was detected. Please try recording again.",
        )
    if len(transcription) > 2000:
        logger.warning(
            "Voice trace [%s]: transcription rejected; chars=%d exceeds limit=2000",
            trace_id,
            len(transcription),
        )
        raise HTTPException(
            status_code=422,
            detail="The transcribed question exceeds the 2000 character limit.",
        )

    context_started_at = time.perf_counter()
    logger.info(
        "Voice trace [%s]: sending transcription to the chat agent; chars=%d",
        trace_id,
        len(transcription),
    )
    chat_with_messages = get_chat_with_messages(
        db,
        chat_id=conversation_id,
        branch_id=branch_id,
    )
    if chat_with_messages is None:
        raise HTTPException(status_code=404, detail="Conversation not found.")
    chat_record, saved_messages = chat_with_messages
    try:
        selected_provider, selected_model = resolve_ai_selection(provider, model)
    except InvalidAISelection as error:
        raise HTTPException(status_code=422, detail=str(error)) from error
    except AIProviderNotConfigured as error:
        raise HTTPException(status_code=503, detail=str(error)) from error

    saved_history = [
        {"role": message.role, "content": message.content}
        for message in saved_messages
        if message.role in ("user", "assistant")
    ]
    try:
        history_items = json.loads(conversation_history)
        if not isinstance(history_items, list):
            raise ValueError("Conversation history must be a list.")
        conversation_history = [
            ConversationMessage.model_validate(item).model_dump()
            for item in history_items
        ]
    except (json.JSONDecodeError, ValueError, TypeError) as error:
        raise HTTPException(
            status_code=422,
            detail="Conversation history is invalid.",
        ) from error
    if not conversation_history:
        conversation_history = saved_history
    try:
        save_user_message(db, chat_record.id, transcription)
    except Exception as error:
        logger.exception(
            "Voice trace [%s]: failed to save the recognized question.",
            trace_id,
        )
        raise HTTPException(
            status_code=503,
            detail="The recognized question could not be saved.",
        ) from error

    logger.info(
        "Voice trace [%s]: agent context loaded and question saved; "
        "elapsed=%.3fs",
        trace_id,
        time.perf_counter() - context_started_at,
    )
    agent_started_at = time.perf_counter()
    try:
        answer, usage = await run_agent(
            transcription,
            str(conversation_id),
            selected_provider,
            selected_model,
            conversation_history,
            branch_id,
        )
    except Exception as error:
        logger.exception(
            "Voice trace [%s]: chat agent request failed; elapsed=%.3fs",
            trace_id,
            time.perf_counter() - agent_started_at,
        )
        raise HTTPException(
            status_code=503,
            detail="The AI agent is temporarily unavailable.",
        ) from error
    logger.info(
        "Voice trace [%s]: chat agent response received; answer_chars=%d "
        "elapsed=%.3fs",
        trace_id,
        len(answer),
        time.perf_counter() - agent_started_at,
    )

    audio_base64 = None
    speech_error = None
    speech_started_at = time.perf_counter()
    try:
        speech_bytes = await asyncio.to_thread(
            generate_speech,
            answer,
            trace_id,
        )
        base64_started_at = time.perf_counter()
        audio_base64 = base64.b64encode(speech_bytes).decode("ascii")
        logger.info(
            "Voice trace [%s]: speech audio encoded for response; "
            "audio_bytes=%d base64_chars=%d elapsed=%.3fs",
            trace_id,
            len(speech_bytes),
            len(audio_base64),
            time.perf_counter() - base64_started_at,
        )
    except Exception:
        logger.exception(
            "Voice trace [%s]: Gemini TTS request failed; elapsed=%.3fs",
            trace_id,
            time.perf_counter() - speech_started_at,
        )
        speech_error = (
            "The answer is ready, but audio generation is temporarily unavailable."
        )
    else:
        logger.info(
            "Voice trace [%s]: text-to-speech completed; elapsed=%.3fs",
            trace_id,
            time.perf_counter() - speech_started_at,
        )

    logger.info(
        "Voice trace [%s]: returning response to frontend; audio_bytes=%d "
        "base64_chars=%d speech_error=%s total_elapsed=%.3fs",
        trace_id,
        len(speech_bytes) if audio_base64 else 0,
        len(audio_base64) if audio_base64 else 0,
        bool(speech_error),
        time.perf_counter() - request_started_at,
    )
    usage_response = None
    if usage is not None:
        usage_response = ModelUsageResponse(
            **usage,
            context_limit_tokens=get_model_context_window_tokens(
                selected_provider,
                selected_model,
            ),
        )
    return VoiceChatResponse(
        trace_id=trace_id,
        transcription=transcription,
        answer=answer,
        audio_base64=audio_base64,
        audio_mime_type="audio/wav",
        speech_error=speech_error,
        usage=usage_response,
    )


LIVE_VOICE_SYSTEM_INSTRUCTION = """
You are the real-time voice interface for EduPilot, a school-management
assistant. For every user request, call ask_school_agent with the recognized
words before answering. Do not answer from your own knowledge. After receiving
the tool result, speak its answer faithfully without adding claims. Preserve the user's
language, including Hindi-English code-switching.
"""
LIVE_VOICE_OPEN_TIMEOUT_SECONDS = 30


class _LiveHandshakeTimeout(TimeoutError):
    pass


LIVE_VOICE_TOOLS = [{
    "function_declarations": [{
        "name": "ask_school_agent",
        "description": "Get a grounded answer from the EduPilot school assistant.",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "query": {
                    "type": "STRING",
                    "description": "The user's question, transcribed from speech.",
                },
            },
            "required": ["query"],
        },
    }],
}]
LIVE_VOICE_CONFIG = {
    "response_modalities": ["AUDIO"],
    "system_instruction": LIVE_VOICE_SYSTEM_INSTRUCTION,
    "input_audio_transcription": {},
    "output_audio_transcription": {},
    "tools": LIVE_VOICE_TOOLS,
    "speech_config": {
        "voice_config": {
            "prebuilt_voice_config": {"voice_name": "Kore"},
        },
    },
}


@app.websocket("/api/voice/live")
async def live_voice_chat(
    websocket: WebSocket,
    conversation_id: int,
    branch_id: int,
    provider: Literal["gemini", "groq"] | None = None,
    model: str | None = None,
    db: Session = Depends(get_db),
) -> None:
    await websocket.accept()
    try:
        selected_provider, selected_model = resolve_ai_selection(provider, model)
        chat_with_messages = get_chat_with_messages(
            db,
            chat_id=conversation_id,
            branch_id=branch_id,
        )
        if chat_with_messages is None:
            await websocket.send_json({
                "type": "error",
                "message": "Conversation not found.",
            })
            await websocket.close(code=1008)
            return
        _, saved_messages = chat_with_messages
        history = [
            {"role": message.role, "content": message.content}
            for message in saved_messages
            if message.role in ("user", "assistant")
        ]
    except (InvalidAISelection, AIProviderNotConfigured, ValueError) as error:
        await websocket.send_json({"type": "error", "message": str(error)})
        await websocket.close(code=1008)
        return

    try:
        api_key = _gemini_api_key()
    except RuntimeError as error:
        await websocket.send_json({"type": "error", "message": str(error)})
        await websocket.close(code=1011)
        return

    client = genai.Client(
        api_key=api_key,
        http_options={
            "api_version": "v1beta",
            "async_client_args": {
                "open_timeout": LIVE_VOICE_OPEN_TIMEOUT_SECONDS,
            },
        },
    )
    session_send_lock = asyncio.Lock()

    async def send_audio_to_model(session) -> None:
        while True:
            message = await websocket.receive()
            if message["type"] == "websocket.disconnect":
                return
            if message.get("bytes"):
                async with session_send_lock:
                    await session.send_realtime_input(
                        audio=types.Blob(
                            data=message["bytes"],
                            mime_type="audio/pcm;rate=16000",
                        )
                    )
                continue
            control = message.get("text")
            if control:
                try:
                    event = json.loads(control)
                except ValueError:
                    logger.warning("Live voice received an invalid control message.")
                    continue
                if isinstance(event, dict) and event.get("type") == "close":
                    return
                if isinstance(event, dict) and event.get("type") == "send_turn":
                    async with session_send_lock:
                        await session.send_realtime_input(audio_stream_end=True)

    async def send_model_response(session) -> None:
        async for response in session.receive():
            tool_call = response.tool_call
            content = response.server_content
            if content:
                input_transcription = content.input_transcription
                if input_transcription and input_transcription.text:
                    await websocket.send_json({
                        "type": "input_transcription",
                        "text": input_transcription.text,
                    })
                output_transcription = content.output_transcription
                if (
                    not tool_call
                    and output_transcription
                    and output_transcription.text
                ):
                    await websocket.send_json({
                        "type": "output_transcription",
                        "text": output_transcription.text,
                    })
                model_turn = content.model_turn
                if model_turn:
                    for part in model_turn.parts:
                        if part.inline_data and part.inline_data.data:
                            audio_bytes = part.inline_data.data
                            if isinstance(audio_bytes, str):
                                audio_bytes = base64.b64decode(audio_bytes)
                            await websocket.send_json({
                                "type": "audio",
                                "data": base64.b64encode(audio_bytes).decode("ascii"),
                                "mime_type": part.inline_data.mime_type,
                            })
                if content.turn_complete and not tool_call:
                    await websocket.send_json({"type": "turn_complete"})

            if not tool_call:
                continue
            function_responses = []
            for function_call in tool_call.function_calls:
                if function_call.name != "ask_school_agent":
                    continue
                arguments = function_call.args
                query = arguments.get("query") if isinstance(arguments, dict) else None
                if not isinstance(query, str) or not query.strip() or len(query) > 2000:
                    function_responses.append(types.FunctionResponse(
                        name=function_call.name,
                        id=function_call.id,
                        response={"error": "The question must contain 1-2000 characters."},
                    ))
                    continue

                query = query.strip()
                await websocket.send_json({"type": "agent_status"})
                try:
                    answer, usage = await run_agent(
                        query,
                        str(conversation_id),
                        selected_provider,
                        selected_model,
                        history,
                        branch_id,
                    )
                    save_user_message(db, conversation_id, query)
                except Exception:
                    db.rollback()
                    logger.exception(
                        "Live voice agent request failed; conversation_id=%s",
                        conversation_id,
                    )
                    function_responses.append(types.FunctionResponse(
                        name=function_call.name,
                        id=function_call.id,
                        response={"error": "The school assistant is temporarily unavailable."},
                    ))
                    await websocket.send_json({
                        "type": "error",
                        "message": "The school assistant is temporarily unavailable.",
                    })
                    continue

                history.extend([
                    {"role": "user", "content": query},
                    {"role": "assistant", "content": answer},
                ])
                usage_response = None
                if usage is not None:
                    try:
                        usage_response = ModelUsageResponse(
                            **usage,
                            context_limit_tokens=get_model_context_window_tokens(
                                selected_provider,
                                selected_model,
                            ),
                        ).model_dump()
                    except InvalidAISelection:
                        logger.warning(
                            "Live voice usage omitted because model context size "
                            "is not configured; model=%s",
                            selected_model,
                        )
                await websocket.send_json({
                    "type": "exchange",
                    "query": query,
                    "answer": answer,
                    "usage": usage_response,
                    "provider": selected_provider,
                    "model": selected_model,
                })
                function_responses.append(types.FunctionResponse(
                    name=function_call.name,
                    id=function_call.id,
                    response={"answer": answer},
                ))

            if function_responses:
                async with session_send_lock:
                    await session.send_tool_response(
                        function_responses=function_responses,
                    )

    @asynccontextmanager
    async def open_live_session():
        connection = client.aio.live.connect(
            model=LIVE_VOICE_MODEL_ID,
            config=LIVE_VOICE_CONFIG,
        )
        try:
            session = await connection.__aenter__()
        except TimeoutError as error:
            raise _LiveHandshakeTimeout from error

        try:
            yield session
        except BaseException as error:
            if not await connection.__aexit__(
                type(error),
                error,
                error.__traceback__,
            ):
                raise
        else:
            await connection.__aexit__(None, None, None)

    try:
        async with open_live_session() as session:
            await websocket.send_json({
                "type": "ready",
                "model": LIVE_VOICE_MODEL_ID,
            })
            input_task = asyncio.create_task(send_audio_to_model(session))
            output_task = asyncio.create_task(send_model_response(session))
            done, pending = await asyncio.wait(
                (input_task, output_task),
                return_when=asyncio.FIRST_COMPLETED,
            )
            for task in pending:
                task.cancel()
            await asyncio.gather(*pending, return_exceptions=True)
            for task in done:
                task.result()
    except WebSocketDisconnect:
        logger.info("Live voice client disconnected; conversation_id=%s", conversation_id)
    except _LiveHandshakeTimeout:
        logger.warning(
            "Gemini Live connection timed out; conversation_id=%s",
            conversation_id,
        )
        try:
            await websocket.send_json({
                "type": "error",
                "message": (
                    "Gemini Live took too long to connect. Check the server's "
                    "network connection and try again."
                ),
            })
            await websocket.close(code=1013)
        except WebSocketDisconnect:
            pass
    except Exception:
        logger.exception("Gemini Live session failed; conversation_id=%s", conversation_id)
        try:
            await websocket.send_json({
                "type": "error",
                "message": "The live voice service is temporarily unavailable.",
            })
            await websocket.close(code=1011)
        except WebSocketDisconnect:
            pass
    finally:
        try:
            await client.aio.aclose()
        finally:
            client.close()
