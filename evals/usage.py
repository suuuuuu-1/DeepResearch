from typing import Any

from langchain_core.callbacks import BaseCallbackHandler

from .models import UsageMetrics


def _token_value(usage: dict[str, Any], *names: str) -> int:
    for name in names:
        value = usage.get(name)
        if isinstance(value, (int, float)):
            return int(value)
    return 0


class UsageTracker(BaseCallbackHandler):
    """收集LangChain模型调用次数和Token；不依赖特定模型供应商。"""

    def __init__(self) -> None:
        self.llm_calls = 0
        self.input_tokens = 0
        self.output_tokens = 0
        self.total_tokens = 0

    def on_llm_end(self, response, **kwargs: Any) -> None:  # noqa: ANN001
        self.llm_calls += 1
        usages: list[dict[str, Any]] = []
        for generation_list in getattr(response, "generations", []) or []:
            for generation in generation_list:
                message = getattr(generation, "message", None)
                usage = getattr(message, "usage_metadata", None)
                if isinstance(usage, dict) and usage:
                    usages.append(usage)

        if not usages:
            llm_output = getattr(response, "llm_output", None) or {}
            usage = llm_output.get("token_usage") or llm_output.get("usage")
            if isinstance(usage, dict):
                usages.append(usage)

        for usage in usages:
            input_tokens = _token_value(
                usage, "input_tokens", "prompt_tokens", "input_token_count"
            )
            output_tokens = _token_value(
                usage, "output_tokens", "completion_tokens", "output_token_count"
            )
            total_tokens = _token_value(usage, "total_tokens", "total_token_count")
            self.input_tokens += input_tokens
            self.output_tokens += output_tokens
            self.total_tokens += total_tokens or input_tokens + output_tokens

    def snapshot(
        self,
        search_queries: int,
        input_cost_per_million: float | None,
        output_cost_per_million: float | None,
    ) -> UsageMetrics:
        estimated_cost = None
        if input_cost_per_million is not None and output_cost_per_million is not None:
            estimated_cost = round(
                self.input_tokens / 1_000_000 * input_cost_per_million
                + self.output_tokens / 1_000_000 * output_cost_per_million,
                6,
            )
        return UsageMetrics(
            llm_calls=self.llm_calls,
            search_queries=search_queries,
            input_tokens=self.input_tokens,
            output_tokens=self.output_tokens,
            total_tokens=self.total_tokens,
            estimated_cost_usd=estimated_cost,
        )
