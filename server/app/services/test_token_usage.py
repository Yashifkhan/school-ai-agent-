import unittest

from langchain_core.messages import AIMessage
from langchain_core.outputs import ChatGeneration, LLMResult

from app.services.ai_models import get_model_context_window_tokens
from app.services.token_usage import TokenUsageCollector


class TokenUsageTests(unittest.TestCase):
    def test_collector_sums_usage_and_tracks_peak_context_per_call(self):
        collector = TokenUsageCollector()
        collector.on_llm_end(LLMResult(generations=[[
            ChatGeneration(message=AIMessage(
                content="answer",
                usage_metadata={
                    "input_tokens": 120,
                    "output_tokens": 30,
                    "total_tokens": 150,
                },
            )),
        ]]))
        collector.on_llm_end(LLMResult(generations=[[
            ChatGeneration(message=AIMessage(
                content="answer",
                usage_metadata={
                    "input_tokens": 250,
                    "output_tokens": 40,
                    "total_tokens": 290,
                },
            )),
        ]]))

        self.assertEqual(
            collector.summary(),
            {
                "input_tokens": 370,
                "output_tokens": 70,
                "context_tokens": 290,
            },
        )

    def test_context_limit_matches_provider_model(self):
        self.assertEqual(
            get_model_context_window_tokens("gemini", "gemini-3.8-flash"),
            1_048_576,
        )
        self.assertEqual(
            get_model_context_window_tokens("groq", "allam-2-7b"),
            4_096,
        )


if __name__ == "__main__":
    unittest.main()
