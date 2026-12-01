import asyncio
import unittest
from unittest.mock import Mock, patch
from uuid import uuid4

from langgraph.types import Overwrite

from app.agent.graph import agent_graph
from app.agent.routing import route_after_classification
from app.main import ChatRequest, chat
from app.schemas.routing import QueryClassification


def make_classification(
    sources: list[str],
    needs_clarification: bool = False,
    clarification_question: str | None = None,
) -> QueryClassification:
    return QueryClassification(
        intent="test",
        sources=sources,
        needs_clarification=needs_clarification,
        clarification_question=clarification_question,
        reason="test classification",
    )


class RoutingTests(unittest.TestCase):
    def test_graph_checkpoints_are_isolated_and_source_results_reset(self):
        async def run_conversations():
            classification = make_classification([])
            first_id = str(uuid4())
            second_id = str(uuid4())
            first_config = {"configurable": {"thread_id": first_id}}
            second_config = {"configurable": {"thread_id": second_id}}

            with patch(
                "app.agent.nodes.classify_query",
                return_value=classification,
            ):
                await agent_graph.ainvoke({
                    "query": "First conversation",
                    "source_results": Overwrite([]),
                }, config=first_config)
                await agent_graph.ainvoke({
                    "query": "Second conversation",
                    "source_results": Overwrite([]),
                }, config=second_config)
                await agent_graph.ainvoke({
                    "query": "First conversation follow-up",
                    "source_results": Overwrite([]),
                }, config=first_config)

            first_state = await agent_graph.aget_state(first_config)
            second_state = await agent_graph.aget_state(second_config)
            self.assertEqual(
                first_state.values["query"],
                "First conversation follow-up",
            )
            self.assertEqual(
                second_state.values["query"],
                "Second conversation",
            )
            self.assertEqual(len(first_state.values["source_results"]), 1)

        asyncio.run(run_conversations())

    def test_empty_sources_without_clarification_routes_safely(self):
        state = {
            "classification": make_classification([]),
        }

        with self.assertLogs("app.agent.routing", level="WARNING"):
            route = route_after_classification(state)

        self.assertEqual(route, ["clarification"])

    def test_requested_clarification_routes_to_clarification_node(self):
        state = {
            "classification": make_classification(
                [],
                needs_clarification=True,
                clarification_question="Which student?",
            ),
        }

        self.assertEqual(route_after_classification(state), ["clarification"])

    def test_duplicate_sources_are_deduplicated(self):
        state = {
            "classification": make_classification([
                "llm_knowledge",
                "llm_knowledge",
                "web_search",
            ]),
        }

        self.assertEqual(
            route_after_classification(state),
            ["llm_knowledge", "web_search"],
        )

    def test_graph_returns_clarification_instead_of_failing_for_empty_sources(self):
        classification = make_classification([])
        classify = Mock(return_value=classification)

        with patch("app.agent.nodes.classify_query", classify):
            result = asyncio.run(agent_graph.ainvoke({
                "query": "Hi",
                "source_results": [],
                "conversation_history": [
                    {"role": "user", "content": "Hello"},
                    {"role": "assistant", "content": "Hi there"},
                ],
                "provider": "groq",
                "model": "openai/gpt-oss-20b",
            }, config={"configurable": {"thread_id": str(uuid4())}}))

        classify.assert_called_once_with(
            "Hi",
            "groq",
            "openai/gpt-oss-20b",
            [
                {"role": "user", "content": "Hello"},
                {"role": "assistant", "content": "Hi there"},
            ],
        )
        self.assertEqual(
            result["final_answer"],
            "I couldn't determine which information source is needed. "
            "Could you rephrase your question or add a little more context?",
        )
        self.assertEqual(
            result["source_results"][0]["source"],
            "clarification",
        )

    def test_chat_endpoint_returns_answer_instead_of_503(self):
        classification = make_classification([])
        history = [
            {"role": "user", "content": "Earlier question"},
            {"role": "assistant", "content": "Earlier answer"},
        ]

        with self.assertLogs("app.main", level="INFO") as logs:
            with (
                patch(
                    "app.main.resolve_ai_selection",
                    return_value=("groq", "openai/gpt-oss-20b"),
                ),
                patch("app.agent.nodes.classify_query", return_value=classification),
            ):
                response = asyncio.run(chat(ChatRequest(
                    conversation_id=uuid4(),
                    conversation_history=[
                        *history,
                        {"role": "user", "content": "Hi"},
                    ],
                    provider="groq",
                    model="openai/gpt-oss-20b",
                )))

        self.assertIn("rephrase your question", response.answer)
        self.assertIn("request received", logs.output[0])
        self.assertIn("messages=3", logs.output[0])
        self.assertNotIn("Earlier question", "\n".join(logs.output))


if __name__ == "__main__":
    unittest.main()
