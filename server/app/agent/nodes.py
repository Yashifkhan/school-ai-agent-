


import logging
import re
import time

from langchain_core.runnables import RunnableConfig

from app.schemas.routing import QueryClassification
from app.agent.state import AgentState
from app.agent.class_names import CLASS_NUMBER_PATTERN
from app.services.ai_models import get_chat_model

logger = logging.getLogger(__name__)

_NON_NAME_CLASS_SCOPE_WORDS = {
    "all",
    "are",
    "every",
    "from",
    "has",
    "have",
    "in",
    "is",
    "pupil",
    "pupils",
    "student",
    "students",
    "the",
    "there",
    "these",
    "they",
    "this",
    "we",
    "you",
}


# 3. Classifier prompt
CLASSIFIER_PROMPT = """
You are the query classifier for EduPilot, an AI agent that helps users with
school management queries.

Available sources:

1. llm_knowledge: General knowledge and explanations.
2. vector_db: Internal school software documentation.
3. web_search: Latest external information.
4. school_db: Real-time school records.

Select one or multiple sources when necessary. Always select at least one
source unless clarification is genuinely required. Route greetings, thanks,
and general conversational messages to llm_knowledge. Ask for clarification
when required information is missing. Do not answer the user's question.
Route questions asking who built, created, or founded EduPilot or you to
llm_knowledge.
Requests to list students or search student records by name, age, class, or
email must use school_db. Requests to list students in a class or count
students in a class must use school_db. Requests to list or count classes for
the active branch must also use school_db.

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
            r"\b(?:list|show|display|get|fetch|find|search)\s+(?:me\s+)?"
            r"(?:all\s+)?(?:the\s+)?(?:all\s+)?(?:students?|pupils?)\b",
            normalized_query,
        )
    )


def is_branch_info_query(query: str) -> bool:
    normalized_query = " ".join(query.lower().split())
    return bool(
        re.search(r"\bbranch\b", normalized_query)
        and re.search(
            r"\b(?:info(?:rmation)?|details?|name|location|about|email|"
            r"phone|mobile|contact|number)\b",
            normalized_query,
        )
    )


def is_branch_classes_query(query: str) -> bool:
    normalized_query = " ".join(query.lower().split())
    return bool(
        re.search(r"\bclasses\b", normalized_query)
        and re.search(
            r"\b(?:all|every|list|show|display|get|fetch)\b",
            normalized_query,
        )
    )


def is_branch_class_count_query(query: str) -> bool:
    normalized_query = " ".join(query.lower().split())
    return bool(
        re.search(
            r"\bhow\s+(?:to\s+)?many\s+classes?\b|"
            r"\b(?:count|number)\s+of\s+classes?\b|"
            r"\bclasses?\s+(?:count|number)\b|"
            r"\btotal\s+(?:number\s+of\s+)?classes?\b",
            normalized_query,
        )
    )


def is_student_count_query(query: str) -> bool:
    normalized_query = " ".join(query.lower().split())
    mentions_students = re.search(
        r"\b(?:students?|pupils?)\b",
        normalized_query,
    )
    asks_count = re.search(
        r"\bhow\s+(?:to\s+)?many\b|\b(?:count|number)\s+of\b|"
        r"\b(?:student|pupil)\s+(?:count|number)\b",
        normalized_query,
    )
    return bool(mentions_students and asks_count)


def extract_student_search_name(query: str) -> str | None:
    if not re.search(
        r"\b(?:info(?:rmation)?|details?|record|profile|data|named)\b",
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

    if re.fullmatch(
        r"(?:the\s+)?all\s+(?:students?|pupils?)",
        candidate,
        re.IGNORECASE,
    ):
        return None

    if not re.fullmatch(r"[A-Za-z][A-Za-z' -]{0,99}", candidate):
        return None

    return candidate


def extract_class_scoped_student_name(query: str) -> str | None:
    has_all_students_phrase = re.search(
        r"\b(?:all|every)\s+(?:the\s+)?(?:students?|pupils?)\b",
        query,
        re.IGNORECASE,
    )
    has_explicit_name = re.search(
        r"\b(?:named|called)\b",
        query,
        re.IGNORECASE,
    )
    if has_all_students_phrase and not has_explicit_name:
        return None

    patterns = (
        r"\b(?:students?|pupils?)\s+(?:named|called)\s+(.+?)\s+"
        r"(?:in|from)\s+(?:the\s+)?(?:class|grade|standard)\b",
        r"\b(?:find|search(?:\s+for)?|show|get|fetch)\s+(?:me\s+)?"
        r"(?:(?:all|the)\s+)?(?:(?:students?|pupils?)\s+)?(.+?)\s+"
        r"(?:in|from)\s+(?:the\s+)?(?:class|grade|standard)\b",
    )
    for pattern in patterns:
        match = re.search(pattern, query, re.IGNORECASE)
        if not match:
            continue

        candidate = match.group(1).strip(" \t\r\n.,?!'\"")
        if candidate.lower() in {
            "student",
            "students",
            "pupil",
            "pupils",
            "all students",
            "all pupils",
        }:
            continue
        if set(candidate.casefold().split()) & _NON_NAME_CLASS_SCOPE_WORDS:
            continue
        if re.fullmatch(r"[A-Za-z][A-Za-z' -]{0,99}", candidate):
            return candidate

    return None


def extract_student_search_filters(
    query: str,
) -> dict[str, str | int] | None:
    filters: dict[str, str | int] = {}
    student_name = extract_student_search_name(query)
    if student_name:
        name_parts = student_name.split()
        filters["first_name"] = name_parts[0]
        if len(name_parts) > 1:
            filters["last_name"] = " ".join(name_parts[1:])

    class_student_name = extract_class_scoped_student_name(query)
    has_student_reference = bool(
        re.search(r"\b(?:students?|pupils?)\b", query, re.IGNORECASE)
        or class_student_name
    )
    if has_student_reference:
        first_name_match = re.search(
            r"\bfirst\s+name\s*(?:(?:is|of)\s*)?[:=]?\s*"
            r"([A-Za-z][A-Za-z'-]*)",
            query,
            re.IGNORECASE,
        )
        if first_name_match:
            filters["first_name"] = first_name_match.group(1)

        last_name_match = re.search(
            r"\blast\s+name\s*(?:(?:is|of)\s*)?[:=]?\s*"
            r"([A-Za-z][A-Za-z'-]*)",
            query,
            re.IGNORECASE,
        )
        if last_name_match:
            filters["last_name"] = last_name_match.group(1)

        class_match = re.search(
            r"\b(?:class|grade|standard)\s*"
            r"(?:(?:number|no\.?|is)\s*)?"
            rf"[:=]?\s*({CLASS_NUMBER_PATTERN}(?:\s+[A-Za-z])?)\b",
            query,
            re.IGNORECASE,
        )
        if not class_match:
            class_match = re.search(
                rf"\b({CLASS_NUMBER_PATTERN}(?:\s+[A-Za-z])?)\s+"
                r"(?:class|grade|standard)\b",
                query,
                re.IGNORECASE,
            )
        if class_match:
            filters["class_name"] = class_match.group(1).strip()
            if class_student_name and not is_student_count_query(query):
                filters["student_name"] = class_student_name

        age_match = re.search(
            r"\bage\s*(?:(?:is|of)\s*)?[:=]?\s*(\d{1,3})\b",
            query,
            re.IGNORECASE,
        )
        if age_match:
            filters["age"] = int(age_match.group(1))

        email_match = re.search(
            r"\bemail(?:\s+address)?\s*(?:(?:is|of)\s*)?[:=]?\s*"
            r"([A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}|"
            r"[A-Za-z0-9.-]+\.[A-Za-z]{2,})",
            query,
            re.IGNORECASE,
        )
        if email_match:
            filters["email"] = email_match.group(1).rstrip(".,;")

    return filters or None


# 1. Classifier
def classify_query(
    query: str,
    provider: str = "gemini",
    model: str | None = None,
    conversation_history: list[dict[str, str]] | None = None,
    config: RunnableConfig | None = None,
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
        if config is None:
            result = structured_llm.invoke(messages)
        else:
            result = structured_llm.invoke(messages, config=config)
    finally:
        logger.info(
            "Query classification call took %.2fs",
            time.perf_counter() - started_at,
        )

    return result


# 2. LangGraph classifier node
def classify_query_node(
    state: AgentState,
    config: RunnableConfig | None = None,
):

    query = state["query"]
    search_filters = extract_student_search_filters(query)

    if is_branch_class_count_query(query):
        intent = "class_count"
        reason = "The user requested the class count for the active branch."
    elif is_branch_classes_query(query):
        intent = "list_classes"
        reason = "The user requested the classes in the active branch."
    elif (
        search_filters
        and set(search_filters) == {"class_name"}
        and is_student_count_query(query)
    ):
        intent = "student_count_by_class"
        reason = "The user requested a student count for a specific class."
    elif is_branch_info_query(query):
        intent = "branch_info"
        reason = "The user requested information about the active branch."
    elif is_student_count_query(query):
        intent = "student_count"
        reason = "The user requested a student count for the active branch."
    else:
        intent = None

    if intent:
        logger.info(
            "Agent trace [%s]: classified intent=%s sources=school_db "
            "without an LLM classifier call.",
            state.get("conversation_id", "unknown"),
            intent,
        )
        return {
            "classification": QueryClassification(
                intent=intent,
                sources=["school_db"],
                needs_clarification=False,
                clarification_question=None,
                reason=reason,
            ),
            **(
                {"student_search_filters": search_filters}
                if intent == "student_count_by_class"
                else {}
            ),
        }

    if search_filters:
        if set(search_filters).issubset({"class_name", "student_name"}):
            logger.info(
                "Agent trace [%s]: classified intent=students_by_class "
                "sources=school_db without an LLM classifier call.",
                state.get("conversation_id", "unknown"),
            )
            return {
                "classification": QueryClassification(
                    intent="students_by_class",
                    sources=["school_db"],
                    needs_clarification=False,
                    clarification_question=None,
                    reason="The user requested students belonging to a class.",
                ),
                "student_search_filters": search_filters,
            }

        is_profile_query = (
            set(search_filters).issubset({"first_name", "last_name"})
            and bool(
                re.search(
                    r"\b(?:info(?:rmation)?|details?|record|profile|data)\b",
                    query,
                    re.IGNORECASE,
                )
            )
        )
        intent = "student_profile" if is_profile_query else "student_search"
        logger.info(
            "Agent trace [%s]: classified intent=%s sources=school_db "
            "without an LLM classifier call.",
            state.get("conversation_id", "unknown"),
            intent,
        )
        return {
            "classification": QueryClassification(
                intent=intent,
                sources=["school_db"],
                needs_clarification=False,
                clarification_question=None,
                reason="The user requested student records matching filters.",
            ),
            "student_search_filters": search_filters,
        }

    if not search_filters and is_student_roster_query(query):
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

    classification = classify_query(
        query,
        state.get("provider", "gemini"),
        state.get("model"),
        state.get("conversation_history", []),
        config,
    )

    return {
        "classification": classification
    }