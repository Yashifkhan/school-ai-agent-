import logging
import time
from typing import Literal
from uuid import UUID, uuid4

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, ConfigDict, Field

from langgraph.types import Overwrite

from app.services.ai_models import (
    AIProviderNotConfigured,
    InvalidAISelection,
    get_model_catalog,
    resolve_ai_selection,
)


# db config 
from contextlib import asynccontextmanager
from fastapi import FastAPI
from app.database.connection import (
    connect_database,
    close_database
)


from app.routes.student import router as student_router

load_dotenv()
logging.basicConfig(level=logging.INFO)

logger = logging.getLogger(__name__)

app = FastAPI(
    title="School SaaS AI Agent API",
    description="API for the school management SaaS AI assistant.",
    version="0.1.0",
)

app.include_router(student_router)

@asynccontextmanager
async def lifespan(app: FastAPI):

    connect_database()

    yield

    close_database()


app = FastAPI(
    title="School SaaS AI Agent",
    lifespan=lifespan
)


class ConversationMessage(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(min_length=1)


class ChatRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    conversation_id: UUID
    conversation_history: list[ConversationMessage] = Field(default_factory=list)
    provider: Literal["gemini", "groq"] | None = None
    model: str | None = Field(default=None, min_length=1, max_length=100)


class ChatResponse(BaseModel):
    answer: str


class ConversationResponse(BaseModel):
    conversation_id: UUID


async def run_agent(
    query: str,
    conversation_id: UUID,
    provider: str,
    model: str,
    conversation_history: list[dict[str, str]],
) -> str:
    from app.agent.graph import agent_graph

    started_at = time.perf_counter()
    try:
        result = await agent_graph.ainvoke({
            "query": query,
            "source_results": Overwrite([]),
            "conversation_history": conversation_history,
            "provider": provider,
            "model": model,
        }, config={"configurable": {"thread_id": str(conversation_id)}})
    finally:
        logger.info(
            "Agent graph execution took %.2fs",
            time.perf_counter() - started_at,
        )
    answer = result.get("final_answer")

    if not isinstance(answer, str) or not answer.strip():
        raise RuntimeError("The agent returned no final answer.")

    return answer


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
    "/api/conversations",
    response_model=ConversationResponse,
    tags=["chat"],
)
async def create_conversation() -> ConversationResponse:
    conversation_id = uuid4()
    logger.info("Created conversation UUID: %s", conversation_id)
    return ConversationResponse(conversation_id=conversation_id)


@app.post("/api/chat", response_model=ChatResponse, tags=["chat"])
async def chat(request: ChatRequest) -> ChatResponse:
    logger.info(
        "Chats object: %s",
        request.model_dump_json(
            include={"conversation_id", "conversation_history"},
        ),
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

    try:
        provider, model = resolve_ai_selection(
            request.provider,
            request.model,
        )
    except InvalidAISelection as error:
        raise HTTPException(status_code=422, detail=str(error)) from error
    except AIProviderNotConfigured as error:
        raise HTTPException(status_code=503, detail=str(error)) from error

    try:
        answer = await run_agent(
            query,
            request.conversation_id,
            provider,
            model,
            [
                message.model_dump()
                for message in request.conversation_history[:-1]
            ],
        )
    except Exception as error:
        logger.exception("AI agent request failed.")
        raise HTTPException(
            status_code=503,
            detail="The AI agent is temporarily unavailable.",
        ) from error

    return ChatResponse(answer=answer)
