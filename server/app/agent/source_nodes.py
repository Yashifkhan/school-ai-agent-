
from app.agent.state import AgentState
from app.tools.llm_knowledge import answer_general_question
from app.tools.web_search import search_web
import asyncio
import logging
import re
import time

from app.tools.vector_search import search_school_documents

from app.database import connection as database_connection
from app.services.db_function import (
    get_all_classes_by_branch,
    get_branch_by_id,
    get_student_count_by_class,
    get_students_by_class,
)
from app.services.student_service import get_all_students
from app.services.student_service import search_students as search_student_records

logger = logging.getLogger(__name__)


def normalize_class_name(class_name: str) -> str:
    normalized = re.sub(
        r"\b(?:class|grade|standard)\b",
        "",
        " ".join(class_name.casefold().split()),
    )
    normalized = " ".join(normalized.split())
    numeric_name = re.fullmatch(
        r"0*(\d+)(?:st|nd|rd|th)?",
        normalized,
    )
    if numeric_name:
        return str(int(numeric_name.group(1)))
    return normalized


def llm_knowledge_node(state: AgentState):

    # 1. Get original user query
    query = state["query"]

    # 2. Generate general knowledge answer
    answer = answer_general_question(
        query,
        state.get("provider", "gemini"),
        state.get("model"),
        state.get("conversation_history", []),
    )

    # 3. Return result to LangGraph state
    return {
        "source_results": [
            {
                "source": "llm_knowledge",
                "status": "completed",
                "content": answer
            }
        ]
    }

async def vector_db_node(state: AgentState):

    query = state["query"]

    try:

        # Run synchronous Pinecone search without
        # blocking the asynchronous LangGraph node.
        started_at = time.perf_counter()
        try:
            results = await asyncio.to_thread(
                search_school_documents,
                query,
                4
            )
        finally:
            logger.info(
                "Vector database retrieval took %.2fs",
                time.perf_counter() - started_at,
            )

        if not results:

            return {
                "source_results": [
                    {
                        "source": "vector_db",
                        "status": "no_results",
                        "query": query,
                        "message": "No relevant documents found."
                    }
                ]
            }

        # Store each retrieved document chunk
        # in the existing AgentState structure.
        formatted_results = []

        for result in results:

            formatted_results.append({
                "source": "vector_db",
                "status": "success",
                "content": result["content"],
                "source_document": result["source_document"],
                "page": result["page"],
            })

        return {
            "source_results": formatted_results
        }

    except Exception:

        logging.exception("Vector database search failed.")

        return {
            "source_results": [
                {
                    "source": "vector_db",
                    "status": "error",
                    "message": "Vector search failed. Check server logs."
                }
            ]
        }



async def web_search_node(state: AgentState):

    # 1. Get user query
    query = state["query"]

    # 2. Call actual Tavily search function
    started_at = time.perf_counter()
    try:
        response = await search_web(
            query=query,
            max_results=5,
            search_depth="fast",
            topic="general",
        )
    finally:
        logger.info(
            "Web search took %.2fs",
            time.perf_counter() - started_at,
        )

    # 3. Return structured results to AgentState
    return {
        "source_results": [
            {
                "source": "web_search",
                "status": "completed",
                "content": response.model_dump(),
            }
        ]
    }



def school_db_node(state: AgentState):
    trace_id = state.get("conversation_id", "unknown")
    classification = state.get("classification")

    if not classification or classification.intent not in {
        "branch_info",
        "class_count",
        "get_class_count",
        "list_classes",
        "list_students",
        "student_count",
        "student_count_by_class",
        "student_profile",
        "student_search",
        "students_by_class",
        "get_student_count_by_class",
        "get_students_by_class",
    }:
        logger.warning(
            "Agent trace [%s]: this query is not supported by the "
            "current school database integration.",
            trace_id,
        )
        return {
            "source_results": [{
                "source": "school_db",
                "status": "error",
                "message": (
                    "This query is not supported by the current school "
                    "database integration."
                ),
            }]
        }

    action_by_intent = {
        "branch_info": "branch_info",
        "class_count": "class_count",
        "get_class_count": "class_count",
        "list_classes": "class_list",
        "list_students": "student_list",
        "student_count": "student_count",
        "student_count_by_class": "student_count_by_class",
        "get_student_count_by_class": "student_count_by_class",
        "student_profile": "student_profile",
        "student_search": "student_search",
        "students_by_class": "students_by_class",
        "get_students_by_class": "students_by_class",
    }
    action = action_by_intent[classification.intent]
    branch_id = state.get("branch_id")
    branch_actions = {
        "branch_info",
        "class_count",
        "class_list",
        "student_list",
        "student_count",
        "student_count_by_class",
        "students_by_class",
    }
    if action in branch_actions and branch_id is None:
        return {
            "source_results": [{
                "source": "school_db",
                "status": "error",
                "message": "A branch ID is required for this request.",
            }]
        }

    search_filters = state.get("student_search_filters")
    if action in {"student_profile", "student_search"} and not search_filters:
        return {
            "source_results": [{
                "source": "school_db",
                "status": "error",
                "message": "At least one student search filter is required.",
            }]
        }
    class_name = (
        search_filters.get("class_name")
        if search_filters
        else None
    )
    if (
        action in {"student_count_by_class", "students_by_class"}
        and not class_name
    ):
        return {
            "source_results": [{
                "source": "school_db",
                "status": "error",
                "message": "A class name is required for this request.",
            }]
        }

    session_factory = database_connection.SessionLocal
    if session_factory is None:
        logger.error(
            "Agent trace [%s]: student database session unavailable; "
            "check IS_DB_CONNECT and PostgreSQL connection settings.",
            trace_id,
        )
        return {
            "source_results": [{
                "source": "school_db",
                "status": "error",
                "message": "Student database is not connected.",
            }]
        }

    db = None
    try:
        logger.info(
            "Agent trace [%s]: opening SQL session for action=%s.",
            trace_id,
            action,
        )
        db = session_factory()
        if action in branch_actions:
            branch = get_branch_by_id(
                db,
                branch_id=branch_id,
                trace_id=trace_id,
            )
            if branch is None:
                logger.warning(
                    "Agent trace [%s]: branch ID [%s] was not found.",
                    trace_id,
                    branch_id,
                )
                return {
                    "source_results": [{
                        "source": "school_db",
                        "status": "error",
                        "message": f"Branch ID {branch_id} was not found.",
                    }]
                }

            if action == "branch_info":
                return {
                    "source_results": [{
                        "source": "school_db",
                        "status": "success",
                        "action": action,
                        "data": {
                            "id": branch.id,
                            "branch_name": branch.branch_name,
                            "location": branch.location,
                            "outlet_id": branch.outlet_id,
                            "email": branch.email,
                            "mobile_number": branch.mobile_number,
                            "status": branch.status,
                            "created_at": (
                                branch.created_at.isoformat()
                                if branch.created_at
                                else None
                            ),
                            "updated_at": (
                                branch.updated_at.isoformat()
                                if branch.updated_at
                                else None
                            ),
                        },
                    }]
                }

            if action in {"class_count", "class_list"}:
                classes = get_all_classes_by_branch(
                    db,
                    branch_id=branch_id,
                    trace_id=trace_id,
                )
                if action == "class_count":
                    logger.info(
                        "Agent trace [%s]: SQL action=%s returned %d classes.",
                        trace_id,
                        action,
                        len(classes),
                    )
                    return {
                        "source_results": [{
                            "source": "school_db",
                            "status": "success",
                            "action": action,
                            "data": {
                                "count": len(classes),
                                "branch_name": branch.branch_name,
                            },
                        }]
                    }

                class_data = [
                    {"class_name": school_class.class_name}
                    for school_class in classes
                ]
                logger.info(
                    "Agent trace [%s]: SQL action=%s returned %d classes.",
                    trace_id,
                    action,
                    len(class_data),
                )
                return {
                    "source_results": [{
                        "source": "school_db",
                        "status": "success" if class_data else "no_results",
                        "action": action,
                        "data": class_data,
                    }]
                }

            if action in {"student_count_by_class", "students_by_class"}:
                classes = get_all_classes_by_branch(
                    db,
                    branch_id=branch_id,
                    trace_id=trace_id,
                )
                normalized_class_name = normalize_class_name(class_name)
                matching_classes = [
                    school_class
                    for school_class in classes
                    if normalize_class_name(school_class.class_name)
                    == normalized_class_name
                ]
                if not matching_classes:
                    return {
                        "source_results": [{
                            "source": "school_db",
                            "status": "no_results",
                            "action": action,
                            "class_name": class_name,
                            "class_found": False,
                            "data": [],
                        }]
                    }
                if len(matching_classes) > 1:
                    logger.error(
                        "Agent trace [%s]: class name [%s] is ambiguous "
                        "within branch [%s].",
                        trace_id,
                        class_name,
                        branch_id,
                    )
                    return {
                        "source_results": [{
                            "source": "school_db",
                            "status": "error",
                            "message": (
                                f"More than one class named '{class_name}' "
                                "exists in this branch."
                            ),
                        }]
                    }

                resolved_class_name = matching_classes[0].class_name
                if action == "student_count_by_class":
                    count = get_student_count_by_class(
                        db=db,
                        class_name=resolved_class_name,
                        branch_id=branch_id,
                        trace_id=trace_id,
                    )
                    return {
                        "source_results": [{
                            "source": "school_db",
                            "status": "success",
                            "action": action,
                            "class_name": resolved_class_name,
                            "data": {"count": count},
                        }]
                    }

                student_name = (
                    search_filters.get("student_name")
                    if search_filters
                    else None
                )
                student_query = {
                    "student_name": student_name
                } if isinstance(student_name, str) and student_name.strip() else {}
                students = get_students_by_class(
                    db=db,
                    class_name=resolved_class_name,
                    branch_id=branch_id,
                    trace_id=trace_id,
                    **student_query,
                )
                class_name = resolved_class_name
                action = "students_by_class"
            elif action == "student_count":
                students = get_all_students(
                    db,
                    branch_id=branch_id,
                    trace_id=trace_id,
                )
                return {
                    "source_results": [{
                        "source": "school_db",
                        "status": "success",
                        "action": action,
                        "data": {
                            "count": len(students),
                            "branch_name": branch.branch_name,
                        },
                    }]
                }
            else:
                students = get_all_students(
                    db,
                    branch_id=branch_id,
                    trace_id=trace_id,
                )
        else:
            students = search_student_records(
                db,
                **search_filters,
                trace_id=trace_id,
            )
        data = [
            {
                "student_id": student.student_id,
                "first_name": student.first_name,
                "last_name": student.last_name,
                "full_name": " ".join(
                    part
                    for part in (student.first_name, student.last_name)
                    if part
                ),
                "age": student.age,
                "class_name": student.class_name,
                "email": student.email,
                "created_at": (
                    student.created_at.isoformat()
                    if student.created_at
                    else None
                ),
            }
            for student in students
        ]
        logger.info(
            "Agent trace [%s]: SQL action=%s returned %d student records.",
            trace_id,
            action,
            len(data),
        )
        return {
            "source_results": [{
                "source": "school_db",
                "status": "success" if data else "no_results",
                "action": action,
                **(
                    {"class_name": class_name}
                    if action == "students_by_class"
                    else {}
                ),
                "data": data,
            }]
        }
    except Exception:
        logger.exception(
            "Agent trace [%s]: student database retrieval failed.",
            trace_id,
        )
        return {
            "source_results": [{
                "source": "school_db",
                "status": "error",
                "message": "Student database operation failed.",
            }]
        }
    finally:
        if db is not None:
            db.close()
            logger.info(
                "Agent trace [%s]: SQL session closed.",
                trace_id,
            )


def clarification_node(state: AgentState):

    classification = state.get("classification")

    question = (
        classification.clarification_question
        if classification and classification.needs_clarification
        else None
    )
    question = question or (
        "I couldn't determine which information source is needed. "
        "Could you rephrase your question or add a little more context?"
    )

    return {
        "source_results": [
            {
                "source": "clarification",
                "status": "required",
                "question": question
            }
        ],
        "final_answer": question
    }
