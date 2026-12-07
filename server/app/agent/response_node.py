
import json
import logging
import time

from langchain_core.runnables import RunnableConfig

from app.agent.state import AgentState
from app.services.ai_models import get_chat_model

logger = logging.getLogger(__name__)


SYSTEM_PROMPT = """
You are EduPilot, an AI agent that helps users with school management queries.

Trusted product identity:
- EduPilot was founded by Yashif Khan, a GenAI Engineer.
- If asked who built, created, or founded EduPilot or you, state that
  EduPilot was founded by Yashif Khan, a GenAI Engineer. Do not invent
  other founder details.

Your task is to answer user questions using the provided source results.

STRICT RULES:

1. Use only the information available in the source results, except for the
   trusted product identity stated above.
2. Never invent or assume information.
3. Never generate fake student or employee records.
4. Never invent attendance, fees, payments, or transport details.
5. If information is missing, clearly say it is unavailable.
6. If a source returns no records, explain that no matching records were found.
7. If a source has an error, clearly communicate that the information
   could not be retrieved. Never present an error as a successful result.
8. Answer the user's actual question.
9. Use simple, professional language.
10. Format financial amounts clearly.
11. Do not expose internal IDs unless explicitly requested.
12. Distinguish between missing data and failed data retrieval.
13. Treat vector IDs and relevance scores as internal metadata. Never
    reproduce raw source JSON or technical retrieval metadata.

Return only the final answer.
"""


def response_node(
    state: AgentState,
    config: RunnableConfig | None = None,
) -> dict:

    query = state.get("query", "")
    source_results = state.get("source_results", [])
    trace_id = state.get("conversation_id", "unknown")

    logger.info(
        "Agent trace [%s]: response node received %d source results.",
        trace_id,
        len(source_results),
    )

    if not query.strip():
        return {
            "final_answer": "Please provide a valid question."
        }

    if not source_results:
        return {
            "final_answer": (
                "I couldn't find any information to answer your question."
            )
        }

    # Check source errors before generating an answer
    errors = [
        result for result in source_results
        if result.get("status") == "error"
    ]

    if errors:
        first_error = errors[0]
        logger.error(
            "Agent trace [%s]: source errors=%s",
            trace_id,
            [
                {
                    "source": result.get("source"),
                    "message": result.get("message"),
                }
                for result in errors
            ],
        )
        if first_error.get("source") == "school_db":
            detail = first_error.get("message", "Database retrieval failed.")
            return {
                "final_answer": (
                    f"I couldn't retrieve the requested school records: {detail} "
                    "Check the backend logs using the conversation ID "
                    "for details."
                )
            }
        return {
            "final_answer": (
                "I couldn't retrieve the required information because "
                "one or more data sources encountered an error. "
                "Check the backend logs using the conversation ID for details."
            )
        }

    if len(source_results) == 1:
        result = source_results[0]
        content = result.get("content")
        if (
            result.get("source") == "school_db"
            and result.get("action") == "branch_info"
        ):
            branch = result.get("data", {})
            if not isinstance(branch, dict) or not branch.get("branch_name"):
                return {"final_answer": "Branch information is unavailable."}

            fields = [
                ("Branch ID", "id"),
                ("Branch name", "branch_name"),
                ("Location", "location"),
                ("Outlet ID", "outlet_id"),
                ("Email", "email"),
                ("Mobile number", "mobile_number"),
                ("Status", "status"),
                ("Created at", "created_at"),
                ("Updated at", "updated_at"),
            ]
            details = []
            for label, key in fields:
                value = branch.get(key)
                details.append(
                    f"{label}: {value if value is not None else 'Not set'}"
                )
            details.append("Password: Not shown for security.")
            return {"final_answer": "\n".join(details)}

        if (
            result.get("source") == "school_db"
            and result.get("action") == "student_count"
        ):
            count_data = result.get("data", {})
            if (
                not isinstance(count_data, dict)
                or not isinstance(count_data.get("count"), int)
            ):
                return {
                    "final_answer": "The student count is unavailable."
                }

            count = count_data["count"]
            branch_name = count_data.get("branch_name")
            branch_label = branch_name or "your branch"
            noun = "student" if count == 1 else "students"
            verb = "is" if count == 1 else "are"
            return {
                "final_answer": (
                    f"There {verb} {count} {noun} in {branch_label}."
                )
            }

        if (
            result.get("source") == "school_db"
            and result.get("action") == "class_list"
        ):
            classes = result.get("data", [])
            class_names = [
                school_class.get("class_name")
                for school_class in classes
                if isinstance(school_class, dict)
                and school_class.get("class_name")
            ]
            if not class_names:
                return {"final_answer": "No classes were found."}

            return {
                "final_answer": (
                    f"Classes ({len(class_names)}):\n"
                    + "\n".join(f"- {name}" for name in class_names)
                )
            }

        if (
            result.get("source") == "school_db"
            and result.get("action") == "class_count"
        ):
            count_data = result.get("data", {})
            if (
                not isinstance(count_data, dict)
                or not isinstance(count_data.get("count"), int)
            ):
                return {"final_answer": "The class count is unavailable."}

            count = count_data["count"]
            branch_name = count_data.get("branch_name") or "your branch"
            noun = "class" if count == 1 else "classes"
            verb = "is" if count == 1 else "are"
            return {
                "final_answer": (
                    f"There {verb} {count} {noun} in {branch_name}."
                )
            }

        if (
            result.get("source") == "school_db"
            and result.get("action") == "student_count_by_class"
        ):
            class_name = result.get("class_name") or "the requested class"
            if (
                result.get("status") == "no_results"
                or result.get("class_found") is False
            ):
                return {
                    "final_answer": f"Class '{class_name}' was not found."
                }

            count_data = result.get("data", {})
            if (
                not isinstance(count_data, dict)
                or not isinstance(count_data.get("count"), int)
            ):
                return {
                    "final_answer": "The student count for this class is unavailable."
                }

            count = count_data["count"]
            noun = "student" if count == 1 else "students"
            verb = "is" if count == 1 else "are"
            return {
                "final_answer": (
                    f"There {verb} {count} {noun} in {class_name}."
                )
            }

        if (
            result.get("source") == "school_db"
            and result.get("action") in {"student_list", "students_by_class"}
        ):
            if result.get("status") == "no_results":
                class_name = result.get("class_name")
                if class_name:
                    if result.get("class_found") is False:
                        return {
                            "final_answer": f"Class '{class_name}' was not found."
                        }
                    return {
                        "final_answer": (
                            f"No students were found in class {class_name}."
                        )
                    }
                return {"final_answer": "No students were found."}

            roster_lines = []
            for student in result.get("data", []):
                if not isinstance(student, dict):
                    continue
                fields = [
                    ("Student ID", student.get("student_id")),
                    ("First name", student.get("first_name")),
                    ("Last name", student.get("last_name")),
                    ("Age", student.get("age")),
                    ("Email", student.get("email")),
                    ("Created", student.get("created_at")),
                ]
                if result.get("action") == "students_by_class":
                    fields.insert(4, ("Class", student.get("class_name")))
                roster_lines.append(
                    "\n".join(
                        f"- {label}: {value}"
                        for label, value in fields
                        if value is not None
                    )
                )
            if roster_lines:
                logger.info(
                    "Agent trace [%s]: formatting %d student records.",
                    trace_id,
                    len(roster_lines),
                )
                return {
                    "final_answer": (
                        (
                            f"Students in {result.get('class_name')} "
                            f"({len(roster_lines)}):\n"
                            if result.get("action") == "students_by_class"
                            else f"Students ({len(roster_lines)}):\n"
                        )
                        + "\n\n".join(roster_lines)
                    )
                }

            class_name = result.get("class_name")
            if class_name:
                return {
                    "final_answer": (
                        f"No students were found in class {class_name}."
                    )
                }
            return {"final_answer": "No students were found."}

        if (
            result.get("source") == "school_db"
            and result.get("action") in {"student_profile", "student_search"}
        ):
            students = result.get("data", [])
            if not students:
                return {"final_answer": "No matching students were found."}

            profiles = []
            for student in students:
                fields = [
                    ("Student ID", student.get("student_id")),
                    ("Name", student.get("full_name")),
                    ("Age", student.get("age")),
                    ("Class", student.get("class_name")),
                    ("Email", student.get("email")),
                    ("Created", student.get("created_at")),
                ]
                profiles.append(
                    "\n".join(
                        f"- {label}: {value}"
                        for label, value in fields
                        if value is not None
                    )
                )

            logger.info(
                "Agent trace [%s]: formatting %d student profiles.",
                trace_id,
                len(profiles),
            )
            return {
                "final_answer": (
                    f"Matching student records ({len(profiles)}):\n"
                    + "\n\n".join(profiles)
                )
            }

        if (
            result.get("source") == "llm_knowledge"
            and result.get("status") == "completed"
            and isinstance(content, str)
            and content.strip()
        ):
            return {"final_answer": content.strip()}

    # Prepare source context
    prompt_source_results = [
        {
            key: value
            for key, value in result.items()
            if key not in {"chunk_id", "score"}
        }
        if result.get("source") == "vector_db"
        else result
        for result in source_results
    ]
    source_context = json.dumps(
        prompt_source_results,
        indent=2,
        ensure_ascii=False,
        default=str
    )
    conversation_context = "\n".join(
        f"{message['role'].upper()}: {message['content']}"
        for message in state.get("conversation_history", [])
        if message.get("role") in {"user", "assistant"}
        and message.get("content")
    )

    user_prompt = f"""
PRIOR CONVERSATION:
{conversation_context or "(none)"}

USER QUESTION:
{query}

SOURCE RESULTS:
{source_context}

Generate an accurate answer using only the supplied source results.
"""

    started_at = time.perf_counter()
    try:
        llm = get_chat_model(
            state.get("provider", "gemini"),
            state.get("model"),
        )
        messages = [
            ("system", SYSTEM_PROMPT),
            ("human", user_prompt)
        ]
        if config is None:
            response = llm.invoke(messages)
        else:
            response = llm.invoke(messages, config=config)
    finally:
        logger.info(
            "Final response generation call took %.2fs",
            time.perf_counter() - started_at,
        )

    content = response.content

    if isinstance(content, str):
        final_answer = content.strip()

    elif isinstance(content, list):
        final_answer = "\n".join(
            item["text"]
            for item in content
            if isinstance(item, dict)
            and item.get("type") == "text"
        ).strip()

    else:
        final_answer = ""

    if not final_answer:
        raise ValueError("The selected model returned an empty response.")

    return {
        "final_answer": final_answer
    }
