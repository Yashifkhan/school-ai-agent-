


import logging
import re
import time

from app.schemas.routing import QueryClassification
from app.agent.state import AgentState
from app.services.ai_models import get_chat_model

logger = logging.getLogger(__name__)


# 3. Classifier prompt
CLASSIFIER_PROMPT = """
You are a query classifier for a School SaaS AI Agent.

Available sources:

1. llm_knowledge: General knowledge and explanations.
2. vector_db: Internal school software documentation.
3. web_search: Latest external information.
4. school_db: Real-time school records.

Select one or multiple sources when necessary. Always select at least one
source unless clarification is genuinely required. Route greetings, thanks,
and general conversational messages to llm_knowledge. Ask for clarification
when required information is missing. Do not answer the user's question.
Requests to list or show students must use school_db.

Return one JSON object with these fields: intent (string), sources (array of
"llm_knowledge", "vector_db", "web_search", or "school_db"),
needs_clarification (boolean), clarification_question (string or null), and
reason (string). Return structured classification only.
"""


def is_student_roster_query(query: str) -> bool:
    normalized_query = " ".join(query.lower().split())

    if re.match(r"^(how|where|why|what)\b", normalized_query):
        return False

    return bool(
        re.search(
            r"\b(?:all|every)\s+(?:the\s+)?(?:students?|pupils?)\b",
            normalized_query,
        )
        or re.search(
            r"\b(?:list|show|display|get|fetch)\s+(?:me\s+)?"
            r"(?:all\s+)?(?:the\s+)?(?:students?|pupils?)\b",
            normalized_query,
        )
    )


def extract_student_search_name(query: str) -> str | None:
    if not re.search(
        r"\b(?:info(?:rmation)?|details?|record|profile|data)\b",
        query,
        re.IGNORECASE,
    ):
        return None

    match = re.search(
        r"\b(?:of|for|about|named)\s+(.+)$",
        query,
        re.IGNORECASE,
    )
    candidate = match.group(1) if match else query
    candidate = re.sub(
        r"^(?:please\s+)?(?:can you\s+)?"
        r"(?:get|show|find|search(?:\s+for)?|fetch|retrieve|give|tell me)\s+",
        "",
        candidate,
        flags=re.IGNORECASE,
    )
    candidate = re.sub(
        r"^(?:the\s+)?(?:student\s+)?(?:all\s+)?"
        r"(?:info(?:rmation)?|details?|record|profile|data)\s+"
        r"(?:of|for|about)\s+",
        "",
        candidate,
        flags=re.IGNORECASE,
    )
    candidate = re.sub(
        r"\s+(?:all\s+)?(?:info(?:rmation)?|details?|record|profile|data)\s*$",
        "",
        candidate,
        flags=re.IGNORECASE,
    )
    candidate = re.sub(r"(\w+)'s\b", r"\1", candidate)
    candidate = re.sub(
        r"^(?:the\s+)?(?:student\s+)?",
        "",
        candidate,
        flags=re.IGNORECASE,
    )
    candidate = candidate.strip(" \t\r\n.,?!'\"")

    if candidate.lower() in {"student", "students", "pupil", "pupils", "school"}:
        return None

    if not re.fullmatch(r"[A-Za-z][A-Za-z' -]{0,99}", candidate):
        return None

    return candidate


# 1. Classifier
def classify_query(
    query: str,
    provider: str = "gemini",
    model: str | None = None,
    conversation_history: list[dict[str, str]] | None = None,
) -> QueryClassification:

    messages = [("system", CLASSIFIER_PROMPT)]
    messages.extend(
        (message["role"], message["content"])
        for message in conversation_history or []
        if message.get("role") in {"user", "assistant"}
        and message.get("content")
    )
    messages.append(("human", f"Classify this user query:\n{query}"))

    llm = get_chat_model(provider, model)
    method = "json_schema" if provider == "gemini" else "json_mode"
    structured_llm = llm.with_structured_output(
        QueryClassification,
        method=method,
    )

    started_at = time.perf_counter()
    try:
        result = structured_llm.invoke(messages)
    finally:
        logger.info(
            "Query classification call took %.2fs",
            time.perf_counter() - started_at,
        )

    return result


# 2. LangGraph classifier node
def classify_query_node(state: AgentState):

    query = state["query"]

    if is_student_roster_query(query):
        logger.info(
            "Agent trace [%s]: classified intent=list_students sources=school_db "
            "without an LLM classifier call.",
            state.get("conversation_id", "unknown"),
        )
        return {
            "classification": QueryClassification(
                intent="list_students",
                sources=["school_db"],
                needs_clarification=False,
                clarification_question=None,
                reason="The user requested a student roster.",
            )
        }

    student_name = extract_student_search_name(query)
    if student_name:
        logger.info(
            "Agent trace [%s]: classified intent=student_profile "
            "sources=school_db without an LLM classifier call.",
            state.get("conversation_id", "unknown"),
        )
        return {
            "classification": QueryClassification(
                intent="student_profile",
                sources=["school_db"],
                needs_clarification=False,
                clarification_question=None,
                reason="The user requested information for a named student.",
            ),
            "student_search_name": student_name,
        }

    classification = classify_query(
        query,
        state.get("provider", "gemini"),
        state.get("model"),
        state.get("conversation_history", []),
    )

    return {
        "classification": classification
    }