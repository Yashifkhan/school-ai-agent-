import logging
import time
from contextlib import asynccontextmanager
from datetime import datetime
from typing import Literal
from uuid import UUID, uuid4

from dotenv import load_dotenv
from fastapi import Depends, FastAPI, HTTPException
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session

from langgraph.types import Overwrite

load_dotenv()

from app.core.config import settings
from app.services.ai_models import (
    AIProviderNotConfigured,
    InvalidAISelection,
    get_model_catalog,
    resolve_ai_selection,
)
from app.database.connection import (
    connect_database,
    close_database
)
from app.database.dependencies import get_db
from app.routes.student import router as student_router
from app.services.db_function import authenticate_branch

logging.basicConfig(level=logging.INFO)

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    connect_database()
    try:
        yield
    finally:
        close_database()


app = FastAPI(
    title="School SaaS AI Agent",
    lifespan=lifespan
)
app.include_router(student_router)


class ConversationMessage(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(min_length=1)


class ChatRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    conversation_id: UUID
    conversation_history: list[ConversationMessage] = Field(default_factory=list)
    branch_id: int = Field(gt=0)
    provider: Literal["gemini", "groq"] | None = None
    model: str | None = Field(default=None, min_length=1, max_length=100)


class ChatResponse(BaseModel):
    answer: str


class ConversationResponse(BaseModel):
    conversation_id: UUID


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
    conversation_id: UUID,
    provider: str,
    model: str,
    conversation_history: list[dict[str, str]],
    branch_id: int,
) -> str:
    from app.agent.graph import agent_graph

    logger.info(
        "Agent trace [%s]: starting; history_messages=%d",
        conversation_id,
        len(conversation_history),
    )
    started_at = time.perf_counter()
    try:
        result = await agent_graph.ainvoke({
            "query": query,
            "source_results": Overwrite([]),
            "conversation_history": conversation_history,
            "provider": provider,
            "model": model,
            "conversation_id": str(conversation_id),
            "branch_id": branch_id,
        }, config={"configurable": {"thread_id": str(conversation_id)}})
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
    finally:
        logger.info(
            "Agent trace [%s]: graph finished in %.2fs",
            conversation_id,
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
async def create_conversation() -> ConversationResponse:
    conversation_id = uuid4()
    logger.info("Created conversation UUID: %s", conversation_id)
    return ConversationResponse(conversation_id=conversation_id)


@app.post("/api/chat", response_model=ChatResponse, tags=["chat"])
async def chat(request: ChatRequest) -> ChatResponse:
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

    logger.info(
        "Chat trace [%s]: response ready; chars=%d",
        request.conversation_id,
        len(answer),
    )
    return ChatResponse(answer=answer)
