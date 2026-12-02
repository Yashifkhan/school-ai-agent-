
# from typing import Annotated, TypedDict,Any
# import operator

# from app.schemas.routing import QueryClassification


# class AgentState(TypedDict):

#     query: str

#     classification: QueryClassification | None

#     source_results: Annotated[
#         list[dict[str, Any]],
#         operator.add
#     ]







from typing import Annotated, TypedDict, Any, NotRequired
import operator

from app.schemas.routing import QueryClassification


class AgentState(TypedDict):

    query: str

    classification: NotRequired[QueryClassification | None]

    source_results: Annotated[
        list[dict[str, Any]],
        operator.add
    ]

    provider: NotRequired[str]
    model: NotRequired[str]
    conversation_id: NotRequired[str]
    branch_id: NotRequired[int]
    student_search_filters: NotRequired[dict[str, str | int]]
    final_answer: NotRequired[str]
    conversation_history: NotRequired[list[dict[str, str]]]
