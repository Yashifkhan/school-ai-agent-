from collections.abc import Mapping

from langchain_core.callbacks import BaseCallbackHandler
from langchain_core.outputs import LLMResult


def _token_counts(usage: Mapping) -> tuple[int, int] | None:
    input_tokens = usage.get(
        "input_tokens",
        usage.get("prompt_tokens", usage.get("prompt_token_count")),
    )
    output_tokens = usage.get(
        "output_tokens",
        usage.get("completion_tokens", usage.get("candidates_token_count")),
    )
    if (
        isinstance(input_tokens, int)
        and not isinstance(input_tokens, bool)
        and isinstance(output_tokens, int)
        and not isinstance(output_tokens, bool)
        and input_tokens >= 0
        and output_tokens >= 0
    ):
        return input_tokens, output_tokens
    return None


class TokenUsageCollector(BaseCallbackHandler):
    def __init__(self) -> None:
        self.input_tokens = 0
        self.output_tokens = 0
        self.peak_context_tokens = 0
        self.calls_with_usage = 0

    def on_llm_end(self, response: LLMResult, **kwargs) -> None:
        usages: list[Mapping] = []
        for generation_group in response.generations:
            for generation in generation_group:
                message = getattr(generation, "message", None)
                usage_metadata = getattr(message, "usage_metadata", None)
                if isinstance(usage_metadata, Mapping):
                    usages.append(usage_metadata)
                response_metadata = getattr(message, "response_metadata", None)
                if isinstance(response_metadata, Mapping):
                    for key in ("usage_metadata", "token_usage", "usage"):
                        candidate = response_metadata.get(key)
                        if isinstance(candidate, Mapping):
                            usages.append(candidate)

        if isinstance(response.llm_output, Mapping):
            for key in ("usage_metadata", "token_usage", "usage"):
                candidate = response.llm_output.get(key)
                if isinstance(candidate, Mapping):
                    usages.append(candidate)

        counts = next(
            (parsed for usage in usages if (parsed := _token_counts(usage))),
            None,
        )
        if counts is None:
            return

        input_tokens, output_tokens = counts
        self.input_tokens += input_tokens
        self.output_tokens += output_tokens
        self.peak_context_tokens = max(
            self.peak_context_tokens,
            input_tokens + output_tokens,
        )
        self.calls_with_usage += 1

    def summary(self) -> dict[str, int] | None:
        if not self.calls_with_usage:
            return None
        return {
            "input_tokens": self.input_tokens,
            "output_tokens": self.output_tokens,
            "context_tokens": self.peak_context_tokens,
        }
