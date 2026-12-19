import asyncio
import os
import sys
from types import ModuleType
import unittest
from unittest.mock import AsyncMock, Mock, patch

from app.agent.response_node import response_node
from app.agent.nodes import classify_query
from app.main import (
    MAX_AGENT_HISTORY_MESSAGES,
    ChatRequest,
    chat,
    run_agent,
)
from app.services.ai_models import (
    AIProviderNotConfigured,
    CHAT_API_MAX_RETRIES,
    CHAT_API_TIMEOUT_SECONDS,
    InvalidAISelection,
    MAX_OUTPUT_TOKENS,
    _get_chat_model,
    get_model_catalog,
    get_model_context_window_tokens,
    resolve_ai_selection,
)


class AIModelSelectionTests(unittest.TestCase):
    def test_catalog_reports_configured_providers_and_defaults(self):
        with patch.dict(os.environ, {
            "GEMINI_API_KEY": "",
            "GROQ_API_KEY": "configured",
            "GROQ_MODEL": "openai/gpt-oss-120b",
        }):
            catalog = get_model_catalog()

        self.assertEqual(catalog["default_provider"], "groq")
        self.assertEqual(catalog["default_model"], "openai/gpt-oss-120b")
        providers = {provider["id"]: provider for provider in catalog["providers"]}
        self.assertFalse(providers["gemini"]["configured"])
        self.assertTrue(providers["groq"]["configured"])
        self.assertFalse(catalog["voice_model"]["configured"])

    def test_resolve_rejects_models_outside_provider_allowlist(self):
        with patch.dict(os.environ, {"GROQ_API_KEY": "configured"}):
            with self.assertRaises(InvalidAISelection):
                resolve_ai_selection("groq", "unlisted-model")

    def test_catalog_lists_requested_groq_models(self):
        requested_models = {
            "openai/gpt-oss-20b",
            "openai/gpt-oss-120b",
            "openai/gpt-oss-safeguard-20b",
            "meta-llama/llama-prompt-guard-2-86m",
            "whisper-large-v3-turbo",
        }

        with patch.dict(os.environ, {"GROQ_API_KEY": "configured"}):
            catalog = get_model_catalog()

        groq = next(item for item in catalog["providers"] if item["id"] == "groq")
        model_options = {item["id"]: item for item in groq["models"]}
        self.assertTrue(requested_models.issubset(model_options))
        self.assertFalse(
            model_options["meta-llama/llama-prompt-guard-2-86m"]["selectable"]
        )
        self.assertFalse(model_options["whisper-large-v3-turbo"]["selectable"])
        self.assertEqual(
            resolve_ai_selection("groq", "openai/gpt-oss-20b"),
            ("groq", "openai/gpt-oss-20b"),
        )

    def test_catalog_lists_requested_gemini_models(self):
        requested_models = {
            "gemini-3.8-flash",
            "gemini-3.7-flash",
            "gemini-3.1-flash-lite",
            "gemini-3.6-flash",
            "gemini-3.5-flash-lite",
        }

        with patch.dict(os.environ, {
            "GEMINI_API_KEY": "configured",
            "GEMINI_TRANSCRIBE_MODEL": "gemini-3.5-transcribe",
            "GEMINI_TTS_MODEL": "gemini-3.8-flash-tts",
        }):
            catalog = get_model_catalog()

        gemini = next(
            item for item in catalog["providers"] if item["id"] == "gemini"
        )
        model_ids = {item["id"] for item in gemini["models"]}
        self.assertEqual(model_ids, requested_models)
        self.assertEqual(
            catalog["voice_model"],
            {
                "id": "gemini-3.5-transcribe",
                "name": "Gemini 3.5 Transcribe + Gemini 3.8 Flash TTS",
                "transcription_model": "gemini-3.5-transcribe",
                "tts_model": "gemini-3.8-flash-tts",
                "live_model": "gemini-3.8-live",
                "configured": True,
            },
        )
        self.assertEqual(
            resolve_ai_selection("gemini", "gemini-3.7-flash"),
            ("gemini", "gemini-3.7-flash"),
        )

    def test_chat_selection_rejects_specialized_groq_models(self):
        with patch.dict(os.environ, {"GROQ_API_KEY": "configured"}):
            with self.assertRaises(InvalidAISelection):
                resolve_ai_selection(
                    "groq",
                    "meta-llama/llama-prompt-guard-2-86m",
                )
            with self.assertRaises(InvalidAISelection):
                resolve_ai_selection("groq", "whisper-large-v3-turbo")

    def test_resolve_rejects_unconfigured_provider(self):
        with patch.dict(os.environ, {"GEMINI_API_KEY": ""}):
            with self.assertRaises(AIProviderNotConfigured):
                resolve_ai_selection("gemini", "gemini-3.5-flash-lite")

    def test_selected_model_context_limits_are_available(self):
        self.assertEqual(
            get_model_context_window_tokens("gemini", "gemini-3.8-flash"),
            1_048_576,
        )
        self.assertEqual(
            get_model_context_window_tokens("groq", "openai/gpt-oss-20b"),
            131_072,
        )

    def test_model_factory_applies_output_cap_for_each_provider(self):
        google_module = ModuleType("langchain_google_genai")
        google_model = Mock()
        google_module.ChatGoogleGenerativeAI = google_model
        groq_module = ModuleType("langchain_groq")
        groq_model = Mock()
        groq_module.ChatGroq = groq_model
        _get_chat_model.cache_clear()
        self.addCleanup(_get_chat_model.cache_clear)

        with (
            patch.dict(sys.modules, {"langchain_google_genai": google_module}),
            patch.dict(os.environ, {"GEMINI_API_KEY": "gemini-key"}),
        ):
            _get_chat_model("gemini", "gemini-3.8-flash")
        google_model.assert_called_once_with(
            model="gemini-3.8-flash",
            google_api_key="gemini-key",
            max_output_tokens=MAX_OUTPUT_TOKENS,
            timeout=CHAT_API_TIMEOUT_SECONDS,
            max_retries=CHAT_API_MAX_RETRIES,
        )

        with (
            patch.dict(sys.modules, {"langchain_groq": groq_module}),
            patch.dict(os.environ, {"GROQ_API_KEY": "groq-key"}),
        ):
            _get_chat_model("groq", "openai/gpt-oss-20b")
        groq_model.assert_called_once_with(
            model="openai/gpt-oss-20b",
            api_key="groq-key",
            max_tokens=MAX_OUTPUT_TOKENS,
            timeout=CHAT_API_TIMEOUT_SECONDS,
            max_retries=CHAT_API_MAX_RETRIES,
        )

    def test_agent_limits_history_sent_to_model_calls(self):
        history = [
            {"role": "user", "content": f"Question {index}"}
            for index in range(MAX_AGENT_HISTORY_MESSAGES + 3)
        ]

        async def run():
            graph = Mock()
            graph.ainvoke = AsyncMock(return_value={"final_answer": "Answer"})
            with patch("app.agent.graph.agent_graph", graph):
                await run_agent(
                    "Current question",
                    "123",
                    "gemini",
                    "gemini-3.8-flash",
                    history,
                    1,
                )

            submitted_state = graph.ainvoke.await_args.args[0]
            self.assertEqual(
                submitted_state["conversation_history"],
                history[-MAX_AGENT_HISTORY_MESSAGES:],
            )

        asyncio.run(run())

    def test_classifier_passes_runtime_callbacks_to_model(self):
        config = {"callbacks": [Mock()]}
        model = Mock()
        structured_model = Mock()
        structured_model.invoke.return_value = Mock()
        model.with_structured_output.return_value = structured_model

        with patch("app.agent.nodes.get_chat_model", return_value=model):
            classify_query("What is EduPilot?", config=config)

        self.assertIs(
            structured_model.invoke.call_args.kwargs["config"],
            config,
        )

    def test_response_node_passes_runtime_callbacks_to_model(self):
        config = {"callbacks": [Mock()]}
        model = Mock()
        model.invoke.return_value = Mock(content="Answer.")
        state = {
            "query": "What do these records mean?",
            "source_results": [{
                "source": "vector_db",
                "status": "success",
                "content": "Relevant context.",
            }],
        }

        with patch("app.agent.response_node.get_chat_model", return_value=model):
            response_node(state, config=config)

        self.assertIs(model.invoke.call_args.kwargs["config"], config)

    def test_chat_passes_validated_selection_to_agent(self):
        run_agent = AsyncMock(return_value=("Hello!", None))
        request = ChatRequest(
            conversation_id=12,
            branch_id=2,
            conversation_history=[{"role": "user", "content": "Hi"}],
            provider="groq",
            model="openai/gpt-oss-120b",
        )
        chat_record = Mock(id=12)

        with (
            patch("app.main.resolve_ai_selection", return_value=(
                "groq",
                "openai/gpt-oss-120b",
            )),
            patch(
                "app.main.get_chat_with_messages",
                return_value=(chat_record, []),
            ),
            patch("app.main.save_user_message"),
            patch("app.main.save_assistant_message"),
            patch("app.main.run_agent", run_agent),
        ):
            response = asyncio.run(chat(request, Mock()))

        self.assertEqual(response.answer, "Hello!")
        run_agent.assert_awaited_once_with(
            "Hi",
            "12",
            "groq",
            "openai/gpt-oss-120b",
            [],
            2,
        )

    def test_response_generation_errors_are_not_returned_as_success(self):
        model = Mock()
        model.invoke.side_effect = RuntimeError("provider call failed")
        state = {
            "query": "How do I add a student?",
            "provider": "groq",
            "model": "openai/gpt-oss-120b",
            "source_results": [{
                "source": "vector_db",
                "status": "success",
                "content": "Student registration instructions.",
            }],
        }

        with patch("app.agent.response_node.get_chat_model", return_value=model):
            with self.assertRaisesRegex(RuntimeError, "provider call failed"):
                response_node(state)


if __name__ == "__main__":
    unittest.main()
