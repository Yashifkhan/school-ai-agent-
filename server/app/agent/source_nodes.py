
from app.agent.state import AgentState
from app.tools.llm_knowledge import answer_general_question
from app.tools.web_search import search_web
import asyncio
import logging
import time

from app.tools.vector_search import search_school_documents

from app.database import connection as database_connection
from app.services.db_function import get_branch_by_id
from app.services.student_service import get_all_students
from app.services.student_service import search_students as search_student_records

logger = logging.getLogger(__name__)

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
        "list_students",
        "student_count",
        "student_profile",
        "student_search",
    }:
        logger.warning(
            "Agent trace [%s]: this query is not supported by the "
            "single-table student database.",
            trace_id,
        )
        return {
            "source_results": [{
                "source": "school_db",
                "status": "error",
                "message": (
                    "This query is not supported by the current student "
                    "database integration."
                ),
            }]
        }

    action_by_intent = {
        "branch_info": "branch_info",
        "list_students": "student_list",
        "student_count": "student_count",
        "student_profile": "student_profile",
        "student_search": "student_search",
    }
    action = action_by_intent[classification.intent]
    branch_id = state.get("branch_id")
    branch_actions = {"branch_info", "student_list", "student_count"}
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

            students = get_all_students(
                db,
                branch_id=branch_id,
                trace_id=trace_id,
            )
            if action == "student_count":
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
